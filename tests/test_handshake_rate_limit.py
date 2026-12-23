"""HIVEMIND-CRYPTO-1 §3.4 — failed handshakes are rate-limited.

These cells drive ``HiveMindListenerProtocol`` with real Noise XXpsk2
initiators. The transport and database are small fakes, but the handshake,
PSK checks, failure accounting and refusal path are the server's own code.
A server without the limit accepts the correct PSK after repeated failures,
so these tests fail there instead of skipping.

This is a server-handler cell, not transport or wire-crypto coverage: it
loads no socket or TLS transport. The hivescope loopback remains routing
conformance, and wire-level crypto stays with the protocol repositories.
"""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from hivemind_bus_client import HiveMessage, HiveMessageType
from hivemind_bus_client.noise import (
    NOISE_PATTERN_XX,
    NOISE_SUITES,
    build_prologue,
    noise_protocol_name,
    start_noise_handshake,
)

from hivemind_plugin_manager.database import Client

import hivemind_core.protocol as protocol_module
from hivemind_core.protocol import HiveMindClientConnection, HiveMindListenerProtocol

pytestmark = pytest.mark.timeout(120)

NODE_ID = "node-A"
SUITE = NOISE_SUITES[0]
PSK = bytes(range(32))
WRONG_PSK = bytes(32)
PASSWORD = "site-password"


class _Db:
    """One row for each access key, each with the same metadata."""

    def __init__(self):
        self.metadata = {}
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_client_by_api_key(self, key):
        for row in self.rows:
            if row.api_key == key:
                return row
        self.rows.append(Client(len(self.rows), key, metadata=dict(self.metadata)))
        return self.rows[-1]

    def refresh(self, client_id):
        return self.rows[client_id]

    def update_item(self, user):
        self.rows[user.client_id] = user


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class _Cell:
    def __init__(self, proto, clock):
        self.proto = proto
        self.clock = clock

    def _client(self, key, ip):
        client = HiveMindClientConnection(
            key=key,
            send_msg=MagicMock(),
            disconnect=MagicMock(),
            hm_protocol=self.proto,
            pswd_handshake=SimpleNamespace(password=PASSWORD),
        )
        client.ip = ip
        client.send = MagicMock()
        client._hello_payload = {"node_id": NODE_ID}
        client._handshake_payload = {
            "max_protocol_version": 3,
            "noise": {"patterns": [NOISE_PATTERN_XX], "suites": [SUITE]},
        }
        return client

    def attempt(self, key, ip, psk):
        """Run one handshake as a real initiator; return (client, completed)."""
        client = self._client(key, ip)
        prologue = build_prologue(
            client._hello_payload,
            client._handshake_payload,
            noise_protocol_name(NOISE_PATTERN_XX, SUITE),
        )
        initiator = start_noise_handshake(
            initiator=True,
            pattern=NOISE_PATTERN_XX,
            suite=SUITE,
            password=None,
            psk=psk,
            node_id=NODE_ID,
            prologue=prologue,
        )
        msg1 = initiator.write_message(json.dumps({"binarize": False}).encode())
        self.proto.handle_noise_handshake_message(
            HiveMessage(
                HiveMessageType.HANDSHAKE,
                {"noise": {"pattern": NOISE_PATTERN_XX, "suite": SUITE, "msg": msg1.hex()}},
            ),
            client,
        )
        if not client.send.called:
            return client, False
        (msg2,), _ = client.send.call_args
        try:
            initiator.read_message(bytes.fromhex(msg2.payload["noise"]["msg"]))
        except Exception:
            # A wrong PSK fails on the initiator, which then gives up.
            self.proto.handle_client_disconnected(client)
            return client, False
        self.proto.handle_noise_handshake_message(
            HiveMessage(
                HiveMessageType.HANDSHAKE,
                {"noise": {"msg": initiator.write_message(b"").hex()}},
            ),
            client,
        )
        return client, client.noise_transport is not None


@pytest.fixture
def cell(monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(protocol_module.time, "monotonic", clock)
    monkeypatch.setattr(protocol_module, "get_server_config", lambda: {})
    monkeypatch.setattr(
        HiveMindListenerProtocol, "_node_id", property(lambda self: NODE_ID)
    )
    # Each initiator has a fresh static key; TOFU pinning is not under test.
    monkeypatch.setattr(
        HiveMindListenerProtocol, "_get_pinned_client_noise_key", lambda self, client: None
    )
    monkeypatch.setattr(
        HiveMindListenerProtocol, "_pin_client_noise_key", lambda self, client, pubkey: None
    )
    db = _Db()
    proto = HiveMindListenerProtocol(agent_protocol=MagicMock(), db=db)
    db.metadata = {
        proto.NOISE_PSK_METADATA_KEY: PSK.hex(),
        proto.NOISE_PSK_BINDING_METADATA_KEY: proto._noise_psk_binding(
            PASSWORD.encode("utf-8")
        ),
    }
    return _Cell(proto, clock)


@pytest.mark.clause("CRYPTO-1/3.4/7188", "CRYPTO-1/3.4/c5e7")
def test_key_is_refused_after_five_failures_until_the_window_passes(cell):
    for _ in range(5):
        client, completed = cell.attempt("key-a", "10.0.0.1", WRONG_PSK)
        assert not completed
        assert client.send.call_count == 1  # each failure reached Noise message 2

    client, completed = cell.attempt("key-a", "10.0.0.2", PSK)
    assert not completed, "the server accepted a key after five failed handshakes"
    client.send.assert_not_called()  # refused before Noise message 2
    assert client.disconnect.call_args.args[0] == 1008
    assert cell.proto.get_recent_rejections()[0]["reason"] == "handshake_rate_limited"

    # The limit is per key, not a global handshake ban.
    assert cell.attempt("key-b", "10.0.0.3", PSK)[1]

    cell.clock.now += 59
    client, completed = cell.attempt("key-a", "10.0.0.2", PSK)
    assert not completed, "the key window expired before 60 seconds"
    client.send.assert_not_called()  # still refused before Noise message 2

    cell.clock.now += 1
    assert cell.attempt("key-a", "10.0.0.2", PSK)[1]


@pytest.mark.clause("CRYPTO-1/3.4/7188", "CRYPTO-1/3.4/c5e7")
def test_ip_is_refused_after_twenty_failures(cell):
    for i in range(20):
        client, completed = cell.attempt(f"key-{i}", "10.0.0.9", WRONG_PSK)
        assert not completed
        assert client.send.call_count == 1  # each failure reached Noise message 2

    client, completed = cell.attempt("key-20", "10.0.0.9", PSK)
    assert not completed, "the server accepted an IP after twenty failed handshakes"
    client.send.assert_not_called()  # refused before Noise message 2

    # Another source IP is not affected by the first IP's failures.
    assert cell.attempt("key-21", "10.0.0.10", PSK)[1]

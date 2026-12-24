"""
Protocol v3 (Noise XXpsk2) end-to-end tests against a real hivemind-core server.

hivescope runs the same Noise handshake in process. This module covers what
needs a real process and a real socket: the console scripts, the configuration
and identity files on disk, the stored key pins, and the close reason. It boots
a ``hivemind-core listen`` subprocess (plus an ``ovos-messagebus`` for its agent
backend), connects a ``HiveMessageBusClient`` over a TCP websocket, and asserts
that:

  * the Noise ``XXpsk2`` session is negotiated (``client.noise_transport`` set),
    not a legacy-v2 fallback;
  * a bus message round-trips through the encrypted channel;
  * a wrong password fails the Noise authentication (no session);
  * a low-entropy password is refused at ``add-client`` ingestion and accepted
    only with ``--allow-weak-password``;
  * the runtime password-strength backstop refuses a weak DB password by
    default;
  * the server advertises protocol v3, and only ``XXpsk2`` to a client whose
    static key it has not pinned;
  * a reconnection between peers that pinned each other negotiates ``KKpsk0``;
  * a server static key that contradicts the pinned one is refused;
  * ``derive-psk`` reproduces ``poorman_handshake.noise.derive_psk`` for the
    constrained-device provisioning path.

The tests need the ``hivemind-core`` and ``ovos-messagebus`` console scripts (the
``ovos`` extra) on ``PATH``. Without them the tests skip on a developer machine
and fail in CI, where a skip would hide that the module never runs.
"""
import json
import os
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

import pytest

from hivemind_bus_client.client import HiveMessageBusClient
from hivemind_bus_client.identity import NodeIdentity
from hivemind_bus_client.message import HiveMessage, HiveMessageType

from tests.conftest import free_port
from ovos_bus_client.message import Message
from ovos_utils.log import LOG

# ---------------------------------------------------------------------------
# console scripts
# ---------------------------------------------------------------------------
_CORE_BIN = shutil.which("hivemind-core")
_MB_BIN = shutil.which("ovos-messagebus")

# Booting a real server subprocess + completing the Noise handshake takes well
# over the harness-wide 30s default. The limit leaves room for two full
# PORT_TIMEOUT waits, so a slow boot fails with the process log and not here.
PORT_TIMEOUT = 120
pytestmark = pytest.mark.timeout(400)

STRONG_KEY = "Rur7lZma4H4uraQ6qHgWH3lg"
STRONG_PW = "Corr3ct-Horse!Batt3ry_v3xx"
WEAK_KEY = "weakweakweakweakweakweak"
WEAK_PW = "1234"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _wait_port(port: int, proc: subprocess.Popen, host: str = "127.0.0.1",
               timeout: float = PORT_TIMEOUT) -> bool:
    """Wait until ``proc`` listens on ``port``; False if it exits or times out."""
    end = time.time() + timeout
    while time.time() < end and proc.poll() is None:
        s = socket.socket()
        s.settimeout(0.3)
        try:
            s.connect((host, port))
            return True
        except OSError:
            time.sleep(0.25)
        finally:
            s.close()
    return False


class Hub:
    """Boots ovos-messagebus + hivemind-core in an isolated XDG sandbox."""

    def __init__(self, tmp_path: Path):
        self.root = tmp_path
        # Per-hub dynamic ports, allocated through the shared free_port() helper so
        # two hubs booted in parallel (pytest -n auto) never collide on a fixed
        # constant. The websocket listener and the ovos-messagebus backend each
        # get their own port; both the hub subprocesses and the in-test clients
        # read them off this instance, never a module-level constant.
        self.ws_port = free_port()
        self.mb_port = free_port()
        self.env = dict(os.environ)
        self.env.update(
            XDG_CONFIG_HOME=str(tmp_path / "config"),
            XDG_DATA_HOME=str(tmp_path / "data"),
            XDG_CACHE_HOME=str(tmp_path / "cache"),
        )
        (tmp_path / "config").mkdir(parents=True, exist_ok=True)
        (tmp_path / "data").mkdir(parents=True, exist_ok=True)
        self.server_json = tmp_path / "config" / "hivemind-core" / "server.json"
        # ovos-messagebus reads its bind port from mycroft.conf's websocket
        # section; write it into the hub's isolated XDG_CONFIG_HOME so the bus
        # binds mb_port instead of the 8181 default. hivemind-core's own agent
        # connection is pointed at the same port via server.json (see
        # _apply_dynamic_ports).
        mycroft_conf = tmp_path / "config" / "mycroft" / "mycroft.conf"
        mycroft_conf.parent.mkdir(parents=True, exist_ok=True)
        mycroft_conf.write_text(json.dumps(
            {"websocket": {"host": "127.0.0.1", "port": self.mb_port}}))
        self.mb = None
        self.core = None

    # -- cli --
    def cli(self, *args, check=True):
        """Run a hivemind-core subcommand.

        With ``check`` (the default) a nonzero exit raises, so a broken CLI
        call fails where it happens instead of surfacing later as a confusing
        connection error. Pass ``check=False`` where nonzero IS the expectation.
        """
        r = subprocess.run([_CORE_BIN, *args], env=self.env,
                           capture_output=True, text=True)
        if check and r.returncode != 0:
            raise AssertionError(
                f"hivemind-core {' '.join(args)} exited {r.returncode}\n"
                f"stdout: {r.stdout}\nstderr: {r.stderr}")
        return r

    def add_client(self, name, key, password, allow_weak=False, check=True):
        args = ["add-client", "--name", name, "--access-key", key,
                "--password", password]
        if allow_weak:
            args.append("--allow-weak-password")
        r = self.cli(*args, check=check)
        for line in r.stdout.splitlines():
            if "Encryption Key:" in line:
                self.last_crypto_key = line.split("Encryption Key:")[-1].strip()
        return r

    def allow_msg(self, msg_type, node_id):
        return self.cli("allow-msg", msg_type, str(node_id))

    def _apply_dynamic_ports(self):
        """Point server.json at this instance's dynamic ports.

        Sets the websocket listener to ``ws_port`` and the ovos-agent backend
        connection to ``mb_port``, and drops the default hivemind-http listener
        (its fixed 5679 would be a second hardcoded-port collision under
        ``-n auto`` and no test exercises it).
        """
        if not self.server_json.exists():
            self.cli("print-config")
        cfg = json.loads(self.server_json.read_text())
        net = cfg.get("network_protocol", {})
        ws = dict(net.get("hivemind-websocket-plugin",
                          {"host": "0.0.0.0", "ssl": False}))
        ws["port"] = self.ws_port
        cfg["network_protocol"] = {"hivemind-websocket-plugin": ws}
        agent = cfg.get("agent_protocol", {})
        agent.setdefault("module", "hivemind-ovos-agent-plugin")
        plug = dict(agent.get("hivemind-ovos-agent-plugin", {"host": "127.0.0.1"}))
        plug["port"] = self.mb_port
        agent["hivemind-ovos-agent-plugin"] = plug
        cfg["agent_protocol"] = agent
        self.server_json.write_text(json.dumps(cfg, indent=2))

    # -- processes --
    def start_messagebus(self):
        # The log handle is kept so stop() can close it; an unclosed handle
        # leaks a file descriptor per hub.
        self._mb_log_fh = open(self.root / "mb.log", "w")
        self.mb = subprocess.Popen(
            [_MB_BIN], env=self.env,
            stdout=self._mb_log_fh, stderr=subprocess.STDOUT)
        # The caller (the fixture) owns stopping the process, so a failure to bind
        # must NOT leave the process behind — see the fixture's try/finally.
        assert _wait_port(self.mb_port, self.mb), (
            f"ovos-messagebus never bound {self.mb_port} "
            f"(exit code {self.mb.poll()}):\n"
            + (self.root / "mb.log").read_text())

    def start_core(self, extra_env=None, logname="core.log"):
        self._apply_dynamic_ports()
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        self._core_log = self.root / logname
        self._core_log_fh = open(self._core_log, "w")
        self.core = subprocess.Popen(
            [_CORE_BIN, "listen"], env=env,
            stdout=self._core_log_fh, stderr=subprocess.STDOUT)
        assert _wait_port(self.ws_port, self.core), (
            f"hivemind-core never bound {self.ws_port} "
            f"(exit code {self.core.poll()}):\n" + self.core_log())
        time.sleep(1)

    def core_log(self) -> str:
        try:
            return self._core_log.read_text()
        except OSError:
            return ""

    def stop(self):
        for p in (self.core, self.mb):
            if p is None:
                continue
            try:
                p.send_signal(signal.SIGINT)
                p.wait(timeout=8)
            except Exception:
                try:
                    p.kill()
                    # Reap it — without this the child stays a zombie and its
                    # port can still be held when the next test starts.
                    p.wait(timeout=5)
                except Exception:
                    pass
        self.core = self.mb = None
        for attr in ("_core_log_fh", "_mb_log_fh"):
            fh = self.__dict__.pop(attr, None)
            if fh is not None:
                fh.close()


@pytest.fixture
def hub(tmp_path, monkeypatch):
    # Ports are allocated dynamically (see Hub.__init__), so there is no
    # fixed-port contention to skip on: a missing console script is the only gate.
    if not (_CORE_BIN and _MB_BIN):
        reason = ("needs the hivemind-core + ovos-messagebus console scripts "
                  "(the harness 'ovos' extra) on PATH")
        if os.environ.get("CI"):
            pytest.fail(reason)
        pytest.skip(reason)

    # Isolate the CLIENT's identity + Noise pin store per test. hivemind-core
    # pins the server's Noise static key under its node_id (``master:0.0.0.0``);
    # a stale pin from a prior run against a differently-keyed local hub would
    # abort the handshake as a "possible MITM". A fresh XDG_CONFIG_HOME gives
    # the client an empty pin store so TOFU pins THIS hub's key cleanly.
    #
    # monkeypatch restores XDG_CONFIG_HOME even when setup below raises. The
    # hand-rolled save/restore used to be skipped on any failure after the
    # Popen, so the rest of the session ran against the temp config dir.
    client_cfg = tmp_path / "client_config"
    client_cfg.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(client_cfg))

    h = Hub(tmp_path)
    h.last_crypto_key = None
    try:
        # start_messagebus() asserts on the bind; the Popen has already
        # happened by then, so the teardown must run even on that failure.
        h.start_messagebus()
        # provision the standard strong client used by most tests
        h.add_client("sat1", STRONG_KEY, STRONG_PW)
        h.allow_msg("recognizer_loop:utterance", 1)
        yield h
    finally:
        h.stop()


def _clear_noise_pins(client):
    """Drop any TOFU-pinned server Noise keys so a fresh hub (new static key on
    the same host:port) is pinned cleanly instead of aborting as a "possible
    MITM". Each test boots a hub with its own key, so stale pins from a previous
    run/test would otherwise fail the handshake."""
    try:
        client.identity.IDENTITY_FILE["pinned_noise_keys"] = {}
        client.identity.save()
    except Exception:
        pass


def _client(hub, key, password, **kw):
    return HiveMessageBusClient(identity=NodeIdentity(app_name="v3-noise-e2e"),
                                key=key, password=password,
                                host="127.0.0.1", port=hub.ws_port, **kw)


def _connect(hub, key, password, retries=4, **kw):
    c = _client(hub, key, password, **kw)
    _clear_noise_pins(c)
    try:
        c.connect(site_id="e2e", handshake_max_retries=retries)
    except Exception:
        # the reconnect worker outlives a failed connect() and would keep
        # dialling this port, and logging, during the tests that follow
        c.close()
        raise
    return c


# ---------------------------------------------------------------------------
# 1. happy path — XXpsk2 handshake + encrypted bus round-trip
# ---------------------------------------------------------------------------
@pytest.mark.xfail(strict=True, raises=FileNotFoundError,
                   reason="hivemind-test-harness#110")
def test_a_hub_sets_its_ports_when_there_is_no_config_file(tmp_path):
    hub = Hub(tmp_path)
    hub._apply_dynamic_ports()
    cfg = json.loads(hub.server_json.read_text())
    assert cfg["network_protocol"]["hivemind-websocket-plugin"]["port"] == hub.ws_port
    assert cfg["agent_protocol"]["hivemind-ovos-agent-plugin"]["port"] == hub.mb_port


def test_v3_noise_handshake_and_encrypted_roundtrip(hub):
    hub.start_core()

    from ovos_bus_client import MessageBusClient as OVOSBus
    ob = None
    c = _connect(hub, STRONG_KEY, STRONG_PW, retries=5)
    try:
        # v3 negotiated (a legacy v2 fallback would leave this None)
        assert c.noise_transport is not None, "expected a protocol v3 Noise session"

        # agent-side responder echoes utterances back as speak
        ob = OVOSBus(host="127.0.0.1", port=hub.mb_port)
        ob.run_in_thread()
        time.sleep(1)
        ob.on("recognizer_loop:utterance",
              lambda m: ob.emit(m.reply("speak",
                                        {"utterance": "echo:" + m.data["utterances"][0]})))
        got = {}
        c.on_mycroft("speak", lambda m: got.setdefault("r", m.data.get("utterance")))
        c.emit(HiveMessage(HiveMessageType.BUS, payload=Message(
            "recognizer_loop:utterance", {"utterances": ["hello world"]},
            {"session": {"session_id": c.session_id}})))

        end = time.time() + 6
        while time.time() < end and "r" not in got:
            time.sleep(0.2)
        assert got.get("r") == "echo:hello world", f"no encrypted round-trip: {got}"
    finally:
        # Separate try blocks: a failing c.close() used to skip ob.close()
        # entirely, and ob is undefined when the assert above it fired.
        try:
            c.close()
        except Exception:
            pass
        if ob is not None:
            try:
                ob.close()
            except Exception:
                pass

    assert "Noise session established" in hub.core_log()


# ---------------------------------------------------------------------------
# 2. wrong password — the Noise authentication fails, no session
# ---------------------------------------------------------------------------
def test_wrong_password_fails_fast(hub, monkeypatch):
    """The client is the side that detects the wrong password: the server's
    Noise message 2 is authenticated with the PSK, so the client cannot read it
    and aborts. ``connect()`` then raises one of three errors: the retries ran
    out, the server refused the access key after too many failed handshakes, or
    the client named the wrong password."""
    hub.start_core()
    # LOG's loggers do not propagate, so caplog misses their records
    errors = []
    monkeypatch.setattr(LOG, "error", lambda msg, *a, **kw: errors.append(msg))

    with pytest.raises((RuntimeError, ConnectionRefusedError),
                       match="timed out waiting for handshake|"
                             "too many failed handshakes|password is wrong"):
        _connect(hub, STRONG_KEY, "WRONG-passw0rd-Zzz!!", retries=2)
    # the timeout alone would also pass on a server that never answered
    assert ("aborting protocol v3 connection: Noise handshake authentication "
            "failure") in errors
    assert "Noise session established" not in hub.core_log()


def test_wrong_password_with_the_shortest_reconnect_delay(hub, monkeypatch):
    """The client multiplies its reconnect delay by 0.5 to 1.5. With the
    shortest delay the server refuses the access key before the retries end."""
    monkeypatch.setattr("hivemind_bus_client.client.random.uniform",
                        lambda low, high: low)
    test_wrong_password_fails_fast(hub, monkeypatch)


# ---------------------------------------------------------------------------
# 3. weak password refused at ingestion, accepted with the override flag
# ---------------------------------------------------------------------------
@pytest.mark.clause("CRYPTO-1/3.4/b8ca")
def test_weak_password_refused_at_ingestion(hub):
    r = hub.add_client("weak_reject", WEAK_KEY, WEAK_PW, check=False)
    assert r.returncode != 0, "weak password should be refused at add-client"
    assert "guessable" in (r.stdout + r.stderr).lower()


def test_weak_password_accepted_with_flag(hub):
    r = hub.add_client("weak_ok", WEAK_KEY, WEAK_PW, allow_weak=True)
    assert r.returncode == 0, f"--allow-weak-password should accept: {r.stderr}"


# ---------------------------------------------------------------------------
# 4. runtime backstop — a weak DB password is refused at handshake by default
# ---------------------------------------------------------------------------
def test_runtime_backstop_refuses_weak_db_password(hub, monkeypatch):
    hub.add_client("weak_rt", WEAK_KEY, WEAK_PW, allow_weak=True)
    hub.allow_msg("recognizer_loop:utterance", 2)
    hub.start_core()

    # only the client, started after the server, may use a weak password: the
    # refusal must be the close reason that the server sends
    monkeypatch.setenv("HIVEMIND_DISABLE_PASSWORD_STRENGTH_CHECK", "1")
    with pytest.raises(ConnectionRefusedError,
                       match="password below strength policy"):
        _connect(hub, WEAK_KEY, WEAK_PW, retries=4)
    assert "Noise session established" not in hub.core_log()


# ---------------------------------------------------------------------------
# 5. the handshake parameters that the server advertises
# ---------------------------------------------------------------------------
def _read_advertised_handshake(hub, timeout=30):
    """Open a raw websocket and return the payload of the HANDSHAKE parameter
    frame that the server sends before any crypto."""
    import pybase64
    from websocket import create_connection
    ua = "HiveMessageBusClientV0.0.1"
    auth = pybase64.b64encode(f"{ua}:{STRONG_KEY}".encode()).decode()
    ws = create_connection(f"ws://127.0.0.1:{hub.ws_port}?authorization={auth}",
                           timeout=timeout)
    try:
        hello, handshake = json.loads(ws.recv()), json.loads(ws.recv())
    finally:
        ws.close()
    assert hello["msg_type"] == HiveMessageType.HELLO, hello
    assert handshake["msg_type"] == HiveMessageType.HANDSHAKE, handshake
    return handshake["payload"]


def test_max_protocol_version_advertised(hub):
    hub.start_core(logname="core5.log")

    payload = _read_advertised_handshake(hub)
    assert payload["max_protocol_version"] == 3, payload
    # v3 is the only protocol, so there is no floor to advertise
    assert "min_protocol_version" not in payload, payload


# ---------------------------------------------------------------------------
# 5b. Noise handshake patterns (CRYPTO-1 §3.4.2)
# ---------------------------------------------------------------------------
@pytest.mark.clause("CRYPTO-1/3.2/2e4b.2", "CRYPTO-1/3.2/1b07")
def test_default_pattern_is_xxpsk2(hub):
    """CRYPTO-1 §3.4.2 — XXpsk2 is the mandatory default. A client whose static
    key the server has not pinned is offered XXpsk2 and nothing else."""
    hub.start_core(logname="core_xx.log")

    payload = _read_advertised_handshake(hub)
    assert payload["noise"]["patterns"] == ["XXpsk2"], payload


@pytest.mark.clause("CRYPTO-1/3.2/f98c", "CRYPTO-1/3.2/4582", "CRYPTO-1/3.2/2e4b.1")
def test_kkpsk0_negotiated_on_reconnect(hub, monkeypatch):
    """CRYPTO-1 §3.4.2 — once both peers hold each other's static keys, KKpsk0
    SHOULD be the negotiated pattern on reconnection. The client names the
    pattern in the first Noise frame that it sends."""
    def connect_and_get_pattern(client):
        patterns, emit = [], client.emit

        def record(message, *args, **kwargs):
            if message.msg_type == HiveMessageType.HANDSHAKE:
                patterns.append(message.payload["noise"].get("pattern"))
            return emit(message, *args, **kwargs)

        monkeypatch.setattr(client, "emit", record)
        try:
            client.connect(site_id="e2e", handshake_max_retries=5)
            assert client.noise_transport is not None
        finally:
            client.close()
        # XXpsk2 sends a second frame, which names no pattern. A KKpsk0 that
        # fails is followed by an XXpsk2 attempt, so the last name counts.
        return [p for p in patterns if p][-1]

    hub.start_core(logname="core_kk.log")

    assert connect_and_get_pattern(_client(hub, STRONG_KEY, STRONG_PW)) == "XXpsk2"
    # the second client reads the pin that the first one stored
    assert connect_and_get_pattern(_client(hub, STRONG_KEY, STRONG_PW)) == "KKpsk0"


# ---------------------------------------------------------------------------
# 5c. Identity pinning — a contradicted static key aborts (CRYPTO-1 §3.4.5)
# ---------------------------------------------------------------------------
def test_noise_pinning_aborts_on_contradicted_key(hub):
    """A server static key that contradicts the pinned one (simulated MITM) MUST
    NOT complete a session.

    The client holds a pin, so it first tries KKpsk0 against the pinned key,
    which this server cannot complete. It then retries once with XXpsk2, where
    the server presents its real static key. The client compares that key with
    the pin, refuses the server and stops, which ``connect()`` reports as a
    ``ConnectionRefusedError``.
    """
    hub.start_core(logname="core_pin.log")

    # First connect pins the genuine server static key via TOFU.
    c1 = _connect(hub, STRONG_KEY, STRONG_PW, retries=5)
    c1.close()
    pins = dict(c1.identity.pinned_noise_keys)
    assert pins, "a completed XXpsk2 handshake must pin the server static key"

    for node_id in pins:
        c1.identity.pin_noise_key(node_id, "ab" * 32)

    # Reconnect WITHOUT clearing pins.
    c2 = _client(hub, STRONG_KEY, STRONG_PW)
    try:
        with pytest.raises(ConnectionRefusedError,
                           match="does not match the pinned key"):
            c2.connect(site_id="e2e", handshake_max_retries=5)
    finally:
        c2.close()

    assert not c2.handshake_event.is_set(), \
        "handshake_event marks a usable session; a refused server must not set it"
    assert c2.noise_transport is None, \
        "no Noise transport may be left installed after an aborted handshake"


# ---------------------------------------------------------------------------
# 6. derive-psk provisioning matches the poorman reference
# ---------------------------------------------------------------------------
def test_derive_psk_matches_poorman(hub):
    from poorman_handshake.noise import derive_psk
    node_id = "provision-node-42"
    out = hub.cli("derive-psk", "--password", STRONG_PW, "--node-id", node_id)
    printed = out.stdout.strip().splitlines()[-1].strip()
    expected = derive_psk(STRONG_PW, node_id=node_id).hex()
    assert printed == expected, f"derive-psk {printed} != poorman {expected}"
    assert len(bytes.fromhex(printed)) == 32

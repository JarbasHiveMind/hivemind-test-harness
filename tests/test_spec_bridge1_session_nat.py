"""
HIVEMIND-BRIDGE-1 §4 conformance — the per-connection session NAT.

``test_spec_bridge1.py`` pins the payload-opacity and null-stripping half of
§4. This file pins the other half: the per-connection session_id
namespacing that keeps two peers from colliding onto one OVOS session, the
multiplexing of several declared sessions over one connection, and the
contents-merge that keeps a thin control message from clobbering a
satellite's HELLO-established baseline (the real timezone-bleed regression,
hivemind-core#287).

Pinned here, via hivescope's NAT-aware assertions:

  * BRIDGE-1 §4 — a non-admin's declared ``session_id`` is stamped inbound as
    ``conn_nonce:declared`` (``assert_session_id_natted``), while the
    session's other contents cross unchanged (``assert_session_inbound_preserved``).
  * BRIDGE-1 §4 — distinct declared session ids sent over one connection each
    land on a distinct, isolated Layer-1 session that still shares the
    connection's nonce (``assert_sessions_isolated``).
  * BRIDGE-1 §4 — a thin message that omits a field the peer established at
    HELLO keeps the baseline value, not a freshly-fabricated orchestrator
    default (``assert_session_contents_merged_over_baseline``).
  * BRIDGE-1 §4/§4.1 — an admin connection is exempt from the NAT: its
    declared id is stamped raw and may address the reserved, device-local
    "default" session, while a non-admin's "default" is isolated per
    connection (``assert_session_id_natted(..., admin=True)``).
"""
import pytest
from ovos_bus_client.message import Message

from hivemind_bus_client.message import HiveMessage, HiveMessageType
from hivescope import Link
from hivescope.topology import TopologyBuilder
from hivescope.assertions import (
    assert_session_inbound_preserved,
    assert_session_id_natted,
    assert_sessions_isolated,
    assert_session_contents_merged_over_baseline,
)

from tests.conftest import poll_until

ALLOWED = "recognizer_loop:utterance"


def _bridge(**satellite_kwargs):
    b = TopologyBuilder()
    b.add_master("M0")
    b.add_satellite("S0", upstream=b.get_master("M0"), link=Link(),
                    allowed_types=[ALLOWED, "speak"], **satellite_kwargs)
    b.start_all()
    return b


def _send(b, declared_session):
    """Send one utterance from S0 declaring ``declared_session`` and wait for
    it to reach M0's agent bus."""
    s0, m0 = b.get_satellite("S0"), b.get_master("M0")
    before = len(m0.recorder.snapshot())
    s0.send(Message(ALLOWED, {"utterances": ["hi"]}, {"session": declared_session}))
    poll_until(lambda: len(m0.recorder.snapshot()) > before, timeout=3,
               message=f"{ALLOWED} never reached the agent bus")


def _hello(b, session):
    """S0 says HELLO again with ``session``: the baseline of its connection."""
    b.get_satellite("S0").send(HiveMessage(HiveMessageType.HELLO, {"session": session}))


# ---------------------------------------------------------------------------
# BRIDGE-1 §4 — per-message NAT of a non-admin's declared session_id
# ---------------------------------------------------------------------------

class TestPerMessageSessionNAT:
    """BRIDGE-1 §4 — the id is namespaced by the connection; the contents are
    not touched."""

    @pytest.mark.clause(
        "BRIDGE-1/4/1e3f", "BRIDGE-1/4/15b5", "BRIDGE-1/4/cdbc.2")
    def test_declared_session_id_is_natted_and_contents_preserved(self):
        b = _bridge()
        try:
            s0, m0 = b.get_satellite("S0"), b.get_master("M0")
            declared = "caller-declared-id"
            contents = {"lang": "pt-pt", "site_id": "the-attic",
                        "time_format": "half", "date_format": "DMY",
                        "blacklisted_skills": ["skill-of-the-peer"]}
            _send(b, {"session_id": declared, **contents})

            assert_session_id_natted(m0, s0, declared)
            assert_session_inbound_preserved(m0, s0, contents)
        finally:
            b.stop_all()


# ---------------------------------------------------------------------------
# BRIDGE-1 §4 — multiplexing several declared sessions over one connection
# ---------------------------------------------------------------------------

class TestMultiplexIsolation:
    """BRIDGE-1 §4 (hivemind-core#287) — a relay forwarding several peers, or
    a per-call bridge minting a fresh session_id per call, must never merge
    two declared sessions onto one Layer-1 session."""

    def test_distinct_declared_ids_land_on_distinct_isolated_sessions(self):
        b = _bridge()
        try:
            s0, m0 = b.get_satellite("S0"), b.get_master("M0")
            declared_ids = ["call-1", "call-2", "call-3"]
            for declared in declared_ids:
                _send(b, {"session_id": declared})

            assert_sessions_isolated(m0, s0, declared_ids)
        finally:
            b.stop_all()


# ---------------------------------------------------------------------------
# BRIDGE-1 §4 — contents-merge over the HELLO baseline
# ---------------------------------------------------------------------------

class TestContentsMergedOverBaseline:
    """BRIDGE-1 §4 — the connection's HELLO-established baseline (location,
    lang, ...) survives a later thin message that does not repeat it. Losing
    this merge is the timezone-bleed regression: a fresh ``Session`` fabricates
    the master's own defaults for the missing fields instead of keeping the
    satellite's real values."""

    @pytest.mark.clause("BRIDGE-1/4/6b31.1", "BRIDGE-1/4/6b31.2")
    def test_a_thin_message_keeps_the_hello_baseline(self):
        b = _bridge()
        try:
            s0, m0 = b.get_satellite("S0"), b.get_master("M0")
            declared = "the-session"

            baseline = {"lang": "pt-PT", "system_unit": "imperial",
                        "location": {"lat": 41.15, "lon": -8.61, "tz": "Europe/Lisbon"}}
            _hello(b, {"session_id": declared, **baseline})

            # A later thin message names the session but carries none of these
            # fields. The client adds only its site_id.
            _send(b, {"session_id": declared})

            session = m0.agent_protocol.last_injected(ALLOWED).context["session"]
            assert session["lang"] == baseline["lang"]
            assert session["system_unit"] == baseline["system_unit"]
            # the server may add the older names of the location keys
            assert session["location"].items() >= baseline["location"].items()
        finally:
            b.stop_all()

    @pytest.mark.clause("BRIDGE-1/4/6b31.1")
    @pytest.mark.xfail(strict=True, raises=AssertionError,
                       reason="HiveMind-core#488: the pipeline of the HELLO is lost")
    def test_a_thin_message_keeps_the_pipeline_of_the_hello(self):
        b = _bridge()
        try:
            _hello(b, {"session_id": "the-session", "pipeline": ["my-pipeline"]})
            _send(b, {"session_id": "the-session"})
            assert_session_contents_merged_over_baseline(
                b.get_master("M0"), b.get_satellite("S0"), {"pipeline": ["my-pipeline"]})
        finally:
            b.stop_all()

    @pytest.mark.clause("BRIDGE-1/4/cdbc.1")
    def test_a_declared_field_overlays_the_hello_baseline(self):
        b = _bridge()
        try:
            s0, m0 = b.get_satellite("S0"), b.get_master("M0")
            _hello(b, {"session_id": "the-session", "lang": "pt-PT", "system_unit": "imperial"})

            _send(b, {"session_id": "the-session", "lang": "de-DE"})

            assert_session_contents_merged_over_baseline(
                m0, s0, {"lang": "de-DE", "system_unit": "imperial"})
        finally:
            b.stop_all()


# ---------------------------------------------------------------------------
# BRIDGE-1 §4/§4.1 — the admin exemption
# ---------------------------------------------------------------------------

class TestAdminExemption:
    """BRIDGE-1 §4/§4.1 — an admin is trusted to address orchestrator
    sessions directly, including the reserved, device-local "default"; a
    non-admin's "default" is namespaced like any other declared id and can
    never reach that reserved session."""

    @pytest.mark.clause("POLICY-1/4.1/000a")
    def test_admin_declared_id_is_stamped_raw(self):
        b = _bridge(is_admin=True)
        try:
            s0, m0 = b.get_satellite("S0"), b.get_master("M0")
            _send(b, {"session_id": "default"})

            assert_session_id_natted(m0, s0, "default", admin=True)
            delivered = m0.agent_protocol.last_injected(ALLOWED)
            assert delivered is not None, "the policy chain denied an administrator"
            assert delivered.context["session"]["session_id"] == "default"
        finally:
            b.stop_all()

    @pytest.mark.clause("POLICY-1/4.1/000a")
    def test_non_admin_default_is_natted_and_not_denied(self):
        """Two satellites name the reserved id. The server admits both, and each
        gets a private session of its own."""
        b = TopologyBuilder()
        m0 = b.add_master("M0")
        satellites = [b.add_satellite(name, upstream=m0, link=Link(), allowed_types=[ALLOWED])
                      for name in ("S0", "S1")]
        b.start_all()
        try:
            sessions = set()
            for satellite in satellites:
                default = {"session": {"session_id": "default"}}
                satellite.send(HiveMessage(HiveMessageType.HELLO, default))
                m0.agent_protocol.clear()
                satellite.send(Message(ALLOWED, {"utterances": ["hi"]}, default))

                delivered = m0.agent_protocol.last_injected(ALLOWED)
                assert delivered is not None, "the server denied the reserved id"
                assert_session_id_natted(m0, satellite, "default")
                sessions.add(delivered.context["session"]["session_id"])

                received = satellite.recorder.received(HiveMessageType.BUS.value, direction="in")
                assert "hive.policy.denied" not in [r.payload["type"] for r in received]
            assert len(sessions) == 2 and "default" not in sessions
        finally:
            b.stop_all()

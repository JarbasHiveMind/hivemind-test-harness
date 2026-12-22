"""
TS-CASCADE-01..05 — CASCADE message type scenarios.

CASCADE = PROPAGATE(BUS) with response. Floods entire hive, collects
answers from ALL agents. Diverse opinions before picking.
"""
import threading
import time
import uuid

import pytest
from ovos_bus_client.message import Message

from hivemind_bus_client.message import HiveMessage, HiveMessageType
from hivescope.topology import TopologyBuilder
from tests.conftest import poll_until

# The answering node runs the agent off its IOLoop (HiveMind-core 5.3.6a1), so
# an answer reaches the originator, or the select callback, after ``send``
# returns. The cells wait for it rather than reading state straight after.
ANSWER_TIMEOUT = 5.0


def _cascade_msg(utterance: str = "what is the weather?",
                 query_id: str = None,
                 originator_peer: str = None) -> HiveMessage:
    """Build a CASCADE(BUS(utterance)) message."""
    qid = query_id or str(uuid.uuid4())
    bus_msg = Message("recognizer_loop:utterance",
                      {"utterances": [utterance]})
    inner = HiveMessage(HiveMessageType.BUS, payload=bus_msg)
    return HiveMessage(
        HiveMessageType.CASCADE,
        payload=inner,
        metadata={
            "query_id": qid,
            "originator_peer": originator_peer or "",
            "is_response": False,
        },
    )


def _setup_agent_responder(master_node, query_id: str, answer: str = "sunny"):
    """Register a bus handler that answers the agent's natural_language_query.

    hivescope's ``TestAgentProtocol.natural_language_query`` emits a
    ``recognizer_loop:utterance`` carrying a *fresh, internal* ``query_id`` in
    its context and then streams back any ``speak`` (terminated by
    ``ovos.utterance.handled``) carrying that same ``query_id``. So the
    responder must echo the qid from the *incoming* bus message — not the outer
    CASCADE/QUERY ``query_id`` (which the satellite chose and which never
    reaches the agent bus). hivemind-core re-wraps the streamed answer into a
    response correlated to the outer ``query_id`` before routing it back to the
    originator, so correlation at the network layer is preserved either way.
    """
    bus = master_node.agent_protocol.bus

    def _responder(msg: Message):
        qid = msg.context.get("query_id")
        bus.emit(Message("speak",
                         {"utterance": answer},
                         {"query_id": qid, "source": "skills"}))
        # signal end-of-query so natural_language_query stops streaming promptly
        bus.emit(Message("ovos.utterance.handled", {}, {"query_id": qid}))

    bus.on("recognizer_loop:utterance", _responder)


def _grant_query_access(host_master, satellite,
                        types=("recognizer_loop:utterance",)):
    """Whitelist the message types the satellite may inject.

    hivemind-core is deny-by-default / whitelist-only (MessageTypeACLPolicy):
    a client with an empty ``allowed_types`` cannot inject anything, so its
    QUERY/CASCADE utterances are policy-denied at admission. Grant the type on
    both the live connection (what the policy reads) and the DB row.
    """
    conn = host_master.hm_protocol.clients.get(satellite.peer)
    if conn is not None:
        conn.allowed_types = list(types)
    key = satellite.identity.access_key
    db_client = host_master.db.get_client_by_api_key(key)
    if db_client is not None:
        db_client.allowed_types = list(types)
        host_master.db.update_item(db_client)


class TestCascadeAllRespond:
    """TS-CASCADE-01 — All nodes respond, originator collects responses."""

    def test_cascade_master_responds(self, minimal_topology):
        b = minimal_topology
        s0 = b.get_satellite("S0")
        m0 = b.get_master("M0")

        query_id = "c-all-01"
        _setup_agent_responder(m0, query_id)
        _grant_query_access(m0, s0)

        responses = []
        s0.shim.emitter.on(HiveMessageType.CASCADE, responses.append)

        msg = _cascade_msg(query_id=query_id, originator_peer=s0.peer)
        s0.send(msg)

        # At minimum, master's agent should respond
        poll_until(lambda: responses, timeout=ANSWER_TIMEOUT,
                   message="Satellite should receive at least one CASCADE response")
        resp = responses[0]
        assert resp.metadata.get("is_response") is True
        assert resp.metadata.get("query_id") == query_id


class TestCascadeStarTopology:
    """TS-CASCADE-02 — Star topology: CASCADE forwards to all siblings."""

    def test_cascade_forwarded_to_siblings(self, star_topology):
        b = star_topology
        s0 = b.get_satellite("S0")
        s1 = b.get_satellite("S1")
        s2 = b.get_satellite("S2")
        m0 = b.get_master("M0")

        query_id = "c-star-01"

        # Track CASCADE messages received by sibling satellites
        s1_received = []
        s1.shim.emitter.on(HiveMessageType.CASCADE, s1_received.append)
        s2_received = []
        s2.shim.emitter.on(HiveMessageType.CASCADE, s2_received.append)

        msg = _cascade_msg(query_id=query_id, originator_peer=s0.peer)
        s0.send(msg)

        # Siblings should receive the CASCADE (forwarded by master)
        assert len(s1_received) >= 1, "S1 should receive CASCADE"
        assert len(s2_received) >= 1, "S2 should receive CASCADE"

    def test_cascade_with_master_response(self, star_topology):
        b = star_topology
        s0 = b.get_satellite("S0")
        m0 = b.get_master("M0")

        query_id = "c-star-02"
        _setup_agent_responder(m0, query_id)
        _grant_query_access(m0, s0)

        responses = []
        s0.shim.emitter.on(HiveMessageType.CASCADE, responses.append)

        msg = _cascade_msg(query_id=query_id, originator_peer=s0.peer)
        s0.send(msg)

        # Should get master's response
        poll_until(lambda: [r for r in responses if r.metadata.get("is_response")],
                   timeout=ANSWER_TIMEOUT,
                   message="Should receive master's CASCADE response")


class TestCascadeRelayForwarding:
    """TS-CASCADE-03 — Responses traverse relays correctly."""

    def test_cascade_reaches_top_master(self, chain_topology):
        b = chain_topology
        s0 = b.get_satellite("S0")
        m0 = b.get_master("M0")
        r1_master = b.get_master("R1_master")

        query_id = "c-relay-01"

        r1_master.recorder.clear()

        msg = _cascade_msg(query_id=query_id, originator_peer=s0.peer)
        s0.send(msg)

        # R1's master side should process the CASCADE
        r1_master.recorder.assert_received(HiveMessageType.CASCADE, direction="in")


class TestCascadeACLDenied:
    """TS-CASCADE-05 — can_propagate=False disconnects client."""

    @pytest.mark.clause("NODE-1/4/ded6")
    def test_cascade_acl_denied(self):
        b = TopologyBuilder()
        try:
            b.add_master("M0")
            b.add_satellite("S0", upstream=b.get_master("M0"), can_propagate=False)
            b.start_all()

            m0 = b.get_master("M0")
            s0 = b.get_satellite("S0")

            illegal_calls = []
            m0.hm_protocol.illegal_callback = illegal_calls.append

            msg = _cascade_msg(query_id="c-acl-01", originator_peer=s0.peer)
            s0.send(msg)

            assert len(illegal_calls) == 1, "illegal_callback should fire for unauthorized CASCADE"
        finally:
            b.stop_all()


class TestCascadeSelectCallback:
    """TS-CASCADE-06 — cascade_select_callback for disambiguation."""

    def test_select_callback_invoked(self, minimal_topology):
        """When cascade_select_callback is set, it receives collected responses."""
        b = minimal_topology
        s0 = b.get_satellite("S0")
        m0 = b.get_master("M0")

        query_id = "c-select-01"
        _setup_agent_responder(m0, query_id, answer="sunny")
        _grant_query_access(m0, s0)

        # Set up a select callback that picks the first response
        selected = []

        def _select(qid, responses):
            selected.append((qid, len(responses)))
            if responses:
                # Return the first response's first message
                return responses[0].messages[0] if responses[0].messages else None
            return None

        m0.hm_protocol.cascade_select_callback = _select

        msg = _cascade_msg(query_id=query_id, originator_peer=s0.peer)
        s0.send(msg)

        # The callback should have been invoked
        poll_until(lambda: selected, timeout=ANSWER_TIMEOUT,
                   message="cascade_select_callback should be invoked")
        assert selected[0][0] == query_id

    def test_select_callback_none_does_not_emit(self, minimal_topology):
        """When callback returns None, no message is emitted (waiting for more).

        The cell waits for the agent's stream to end (ovos.utterance.handled)
        and for hivemind-core to finish the query, then counts speaks by the
        agent's internal query_id, so a late chunk in the stream or a wrong
        speak from core is still counted (#81).
        """
        b = minimal_topology
        s0 = b.get_satellite("S0")
        m0 = b.get_master("M0")

        query_id = "c-select-02"
        _grant_query_access(m0, s0)
        bus = m0.agent_protocol.bus
        agent_query_ids = []

        def _responder(msg: Message):
            qid = msg.context.get("query_id")
            agent_query_ids.append(qid)
            bus.emit(Message("speak", {"utterance": "waiting"},
                             {"query_id": qid, "source": "skills"}))

            def _late_speak():
                time.sleep(2.0)
                bus.emit(Message("speak", {"utterance": "late"},
                                 {"query_id": qid, "source": "skills"}))
                bus.emit(Message("ovos.utterance.handled", {},
                                 {"query_id": qid}))

            threading.Thread(target=_late_speak, daemon=True).start()

        bus.on("recognizer_loop:utterance", _responder)
        invoked = []

        def _select(qid, responses):
            invoked.append(len(responses))
            return None  # not ready to select yet

        m0.hm_protocol.cascade_select_callback = _select

        emitted = []
        bus.on("speak", lambda m: emitted.append(
            (m.context.get("query_id"), m.data.get("utterance"))))
        handled = []
        bus.on("ovos.utterance.handled",
               lambda m: handled.append(m.context.get("query_id")))

        msg = _cascade_msg(query_id=query_id, originator_peer=s0.peer)
        s0.send(msg)

        poll_until(lambda: invoked, timeout=ANSWER_TIMEOUT,
                   message="cascade_select_callback should be invoked")
        poll_until(lambda: agent_query_ids, timeout=ANSWER_TIMEOUT,
                   message="the agent should answer the cascade")
        agent_qid = agent_query_ids[0]
        # Wait for the agent's stream to end before counting speaks (#81).
        poll_until(lambda: agent_qid in handled, timeout=ANSWER_TIMEOUT,
                   message="agent stream should end with ovos.utterance.handled")
        # Core takes the late chunk and the end of the stream on a worker
        # thread, and can emit after the last callback returns. It has no
        # public "query done" signal, so read its in-flight counter.
        poll_until(lambda: len(invoked) >= 2
                   and m0.hm_protocol._query_in_flight == 0,
                   timeout=ANSWER_TIMEOUT,
                   message="hivemind-core should finish the query")
        query_speaks = [utterance for qid, utterance in emitted
                        if qid == agent_qid]
        other_speaks = [utterance for qid, utterance in emitted
                        if qid != agent_qid]
        assert query_speaks == ["waiting", "late"], (
            f"expected exactly the agent's two chunks, got {query_speaks}")
        assert other_speaks == [], (
            f"callback returned None but other speaks appeared: {other_speaks}")


class TestCascadeResponseMetadata:
    """TS-CASCADE-04 — Responses include responder identity."""

    def test_response_includes_responder_peer(self, minimal_topology):
        b = minimal_topology
        s0 = b.get_satellite("S0")
        m0 = b.get_master("M0")

        query_id = "c-meta-01"
        _setup_agent_responder(m0, query_id)
        _grant_query_access(m0, s0)

        responses = []
        s0.shim.emitter.on(HiveMessageType.CASCADE, responses.append)

        msg = _cascade_msg(query_id=query_id, originator_peer=s0.peer)
        s0.send(msg)

        resp_messages = poll_until(
            lambda: [r for r in responses if r.metadata.get("is_response")],
            timeout=ANSWER_TIMEOUT,
            message="Satellite should receive a CASCADE response")
        assert "responder_peer" in resp_messages[0].metadata

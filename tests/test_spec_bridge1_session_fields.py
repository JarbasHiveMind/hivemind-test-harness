"""
HIVEMIND-BRIDGE-1 §4.2 and §5 conformance: the fields of a session.

A peer declares its session, and the server may change it. Pinned here:

  * §4.2: each registered field that a message declares reaches the OVOS bus,
    and no field makes the server deny the message.
  * §4: a field that the server does not know crosses in both directions.
  * §4.2: the language, location and units of the peer do not become those of
    the server.
  * §4.2 and §5: a change that the server makes wins over each value that the
    peer declares, in the session and in the message context.

Each satellite is on a ``Link``, so each message crosses in its wire form. The
tests read a message at the moment when the OVOS bus gets it.
"""
import json

import pytest
from ovos_bus_client.message import Message
from ovos_bus_client.session import Session

from hivemind_bus_client.message import HiveMessage, HiveMessageType
from hivemind_ovos_agent_plugin.policy import SetContextField, SetSessionField
from hivemind_plugin_manager import PolicyPlugin, Verdict
from hivescope import Link
from hivescope.topology import TopologyBuilder

UTTERANCE = "recognizer_loop:utterance"

HANDLER = {"skill_id": "a.skill", "activated_at": 1.0}

# A value for each field that OVOS-SESSION-1 §3 registers, except session_id,
# which the server translates.
REGISTERED = {
    "lang": "pt-PT",
    "secondary_langs": ["gl-ES"],
    "output_lang": "pt-PT",
    "stt_lang": "pt-PT",
    "request_lang": "pt-PT",
    "detected_lang": "pt-PT",
    "pipeline": ["a-pipeline"],
    "intent_context": {"a": "b"},
    "active_handlers": [HANDLER],
    "converse_handlers": [HANDLER],
    "response_mode": {"skill_id": "a.skill", "expires_at": 1.0},
    "fallback_handlers": ["a.skill"],
    "persona_id": "a-persona-that-no-node-has",
    "site_id": "the-attic",
    "location": {"lat": 41.15, "lon": -8.61, "tz": "Europe/Lisbon"},
    "blacklisted_skills": ["b.skill"],
    "blacklisted_intents": ["b.skill:intent"],
    "blacklisted_pipelines": ["b-pipeline"],
    **{f"{kind}_transformers": [f"a-{kind}-plugin"]
       for kind in ("audio", "utterance", "metadata", "intent", "dialog", "tts")},
    **{f"blacklisted_{kind}_transformers": [f"b-{kind}-plugin"]
       for kind in ("audio", "utterance", "metadata", "intent", "dialog", "tts")},
}


class Bridge:
    """A server with satellites, and what the OVOS bus of the server gets."""

    def __init__(self, **satellites):
        self.topology = TopologyBuilder()
        self.master = self.topology.add_master("M0")
        self.satellites = {
            name: self.topology.add_satellite(name, self.master, link=Link(),
                                              allowed_types=[UTTERANCE], **options)
            for name, options in satellites.items()}
        self.arrived = []
        self.master.agent_protocol.bus.on(UTTERANCE, lambda message: self.arrived.append(message.serialize()))

    def __enter__(self):
        self.topology.start_all()
        return self

    def __exit__(self, *_):
        self.topology.stop_all()

    def hello(self, name, session):
        """The satellite says HELLO again: ``session`` is its new baseline."""
        self.satellites[name].send(HiveMessage(HiveMessageType.HELLO, {"session": session}))

    def ask(self, name, session, **context):
        """Send an utterance, and return its context on the OVOS bus."""
        self.arrived.clear()
        self.satellites[name].send(
            Message(UTTERANCE, {"utterances": ["hi"]}, {"session": session, **context}))
        assert self.denials(name) == []
        assert len(self.arrived) == 1, "the utterance did not reach the OVOS bus one time"
        return json.loads(self.arrived[0])["context"]

    def received(self, name, msg_type):
        """The messages of this type that came in to the satellite."""
        records = self.satellites[name].recorder.received(HiveMessageType.BUS.value, direction="in")
        return [r.payload for r in records if r.payload["type"] == msg_type]

    def denials(self, name):
        return [m["data"] for m in self.received(name, "hive.policy.denied")]


class TestADeclaredFieldReachesOvos:

    @pytest.mark.clause("BRIDGE-1/4.2/2878", "BRIDGE-1/4.2/ddb0")
    def test_each_registered_field_of_a_message(self):
        with Bridge(S0={}) as bridge:
            session = bridge.ask("S0", {"session_id": "abc", **REGISTERED})["session"]
            assert {field: session.get(field) for field in REGISTERED} == REGISTERED

    @pytest.mark.clause("BRIDGE-1/4.2/ddb0")
    def test_no_field_of_a_hello_makes_the_server_deny(self):
        with Bridge(S0={}) as bridge:
            bridge.hello("S0", {"session_id": "abc", **REGISTERED})
            session = bridge.ask("S0", {"session_id": "abc"})["session"]
            assert session["persona_id"] == REGISTERED["persona_id"]

    @pytest.mark.clause("BRIDGE-1/4/4bd8")
    @pytest.mark.parametrize("declared_in", ["hello", "message"])
    def test_an_unknown_field_crosses_in_both_directions(self, declared_in):
        unknown = {"field_of_the_future": {"nested": [1, {"deep": "value"}]}}
        with Bridge(S0={}) as bridge:
            if declared_in == "hello":
                bridge.hello("S0", {"session_id": "abc", **unknown})
                context = bridge.ask("S0", {"session_id": "abc"})
            else:
                context = bridge.ask("S0", {"session_id": "abc", **unknown})
            assert context["session"].items() >= unknown.items()

            bridge.master.emit_on_bus(
                Message(UTTERANCE, {}, context).reply("speak", {"utterance": "hello"}))
            [answer] = bridge.received("S0", "speak")
            assert answer["context"]["session"].items() >= unknown.items()

    @pytest.mark.clause("BRIDGE-1/4.2/99fa")
    @pytest.mark.parametrize("declared_in", ["hello", "message"])
    def test_language_location_and_units_stay_those_of_the_peer(self, declared_in):
        server = Session("any").serialize()
        declared = {
            "lang": "pt-PT",
            "location": {"lat": 41.15, "lon": -8.61, "tz": "Europe/Lisbon"},
            "system_unit": "imperial" if server["system_unit"] == "metric" else "metric",
            "time_format": "full" if server["time_format"] == "half" else "half",
            "date_format": "DMY" if server["date_format"] == "MDY" else "MDY",
        }
        for field, value in declared.items():
            assert server.get(field) != value, f"{field}: the test needs a value of its own"

        with Bridge(S0={}) as bridge:
            if declared_in == "hello":
                bridge.hello("S0", {"session_id": "abc", **declared})
                session = bridge.ask("S0", {"session_id": "abc"})["session"]
            else:
                session = bridge.ask("S0", {"session_id": "abc", **declared})["session"]

            # the server may add the older names of the location keys
            location = declared.pop("location")
            assert session["location"].items() >= location.items()
            assert session.items() >= declared.items()


class ServerChange(PolicyPlugin):
    """A policy of the operator that sets a session field and a context key."""

    def review(self, message, client):
        return Verdict.allow(SetSessionField("pipeline", ["pipeline-of-the-server"]),
                             SetContextField(("room",), "room-of-the-server"))


class TestAChangeOfTheServerWins:

    @pytest.mark.clause("BRIDGE-1/4.2/da99", "BRIDGE-1/5/6ee3")
    def test_a_peer_cannot_undo_its_blacklists(self):
        """The satellite declares lists without the restriction, in its HELLO
        and in each message. The restriction holds each time, and only for the
        satellite that has it."""
        lists = ("blacklisted_skills", "blacklisted_intents")
        with Bridge(S0={"skill_blacklist": ["lock.skill"],
                        "intent_blacklist": ["door.skill:open"]}, S1={}) as bridge:
            for own in ([], ["own.entry"]):
                declared = {"session_id": "abc", **dict.fromkeys(lists, own)}
                for name in ("S0", "S1"):
                    bridge.hello(name, declared)
                for message_session in (declared, {"session_id": "abc"}):
                    session = bridge.ask("S0", message_session)["session"]
                    assert "lock.skill" in session["blacklisted_skills"]
                    assert "door.skill:open" in session["blacklisted_intents"]

                    session = bridge.ask("S1", message_session)["session"]
                    assert "lock.skill" not in session.get("blacklisted_skills", [])
                    assert "door.skill:open" not in session.get("blacklisted_intents", [])

    @pytest.mark.clause("BRIDGE-1/4.2/da99", "BRIDGE-1/5/6ee3")
    def test_a_peer_cannot_undo_a_change_of_a_field_or_a_context_key(self):
        with Bridge(S0={}) as bridge:
            chain = bridge.master.hm_protocol.policy_chain
            chain.policies.append(ServerChange())
            chain._optional.append(False)

            context = bridge.ask("S0", {"session_id": "abc", "pipeline": ["pipeline-of-the-peer"]},
                                 room="room-of-the-peer")
            assert context["session"]["pipeline"] == ["pipeline-of-the-server"]
            assert context["room"] == "room-of-the-server"

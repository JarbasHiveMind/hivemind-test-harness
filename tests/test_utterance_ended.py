"""A negative check needs the end of its own utterance (#87).

Each test below runs one negative end-to-end test against a stub: the
satellite sends its utterance, and the capture returns one message whose type
and session the case selects.
"""
import importlib
import uuid
from types import SimpleNamespace

import pytest
from ovos_bus_client.message import Message

NEGATIVE_TESTS = [
    ("test_e2e_acl_skills", "TestSkillBlacklist", "test_blacklisted_skill_not_executed"),
    ("test_e2e_acl_skills", "TestIntentBlacklist", "test_blacklisted_intent_blocked"),
    ("test_e2e_lang", "TestLangMismatch", "test_german_utterance_no_match"),
    ("test_e2e_lang", "TestLangMismatch", "test_french_utterance_no_match"),
    ("test_e2e_relay_acl", "TestRelayBlacklistPropagation", "test_relay_blacklist_blocks_leaf"),
    ("test_e2e_relay_acl", "TestLeafBlacklistAtRelay", "test_leaf_blacklist_blocks_skill"),
]


@pytest.fixture(params=NEGATIVE_TESTS, ids=lambda case: case[2])
def run_negative_test(request, monkeypatch):
    """Run the negative test with one message in its capture."""
    module_name, class_name, test_name = request.param
    if module_name == "test_e2e_lang":
        pytest.importorskip("ovos_workshop", reason="needs the ovos extra")
    module = importlib.import_module(f"tests.{module_name}")

    def run(msg_type, end_session):
        sent = []
        satellite = SimpleNamespace(
            shim=SimpleNamespace(session_id=str(uuid.uuid4())), send=sent.append)
        topology = SimpleNamespace(get_satellite=lambda name: satellite)
        agent = SimpleNamespace(clear=lambda: None)

        def wait(timeout):
            declared = sent[0].context["session"]["session_id"]
            session_id = end_session(satellite.shim.session_id, declared)
            return [Message(msg_type, {}, {"session": {"session_id": session_id}})]

        monkeypatch.setattr(module, "open_capture",
                            lambda agent: SimpleNamespace(wait=wait))
        getattr(getattr(module, class_name)(), test_name)((topology, agent))

    return run


@pytest.mark.parametrize("end_type", ["ovos.utterance.handled", "ovos.intent.unmatched"])
@pytest.mark.parametrize("end_session", [
    pytest.param(lambda satellite, declared: f"ns:{uuid.uuid4()}", id="other-satellite"),
    pytest.param(lambda satellite, declared: f"ns:{satellite}", id="earlier-utterance"),
])
def test_end_of_another_utterance_fails(run_negative_test, end_type, end_session):
    with pytest.raises(AssertionError, match="reach the end of the"):
        run_negative_test(end_type, end_session)


def test_own_utterance_without_an_end_fails(run_negative_test):
    """The utterance itself carries the declared session, but is not its end."""
    with pytest.raises(AssertionError, match="reach the end of the"):
        run_negative_test("recognizer_loop:utterance",
                          lambda satellite, declared: f"ns:{declared}")


@pytest.mark.parametrize("end_type", ["ovos.utterance.handled", "ovos.intent.unmatched"])
@pytest.mark.parametrize("end_session", [
    pytest.param(lambda satellite, declared: f"ns:{declared}", id="direct"),
    pytest.param(lambda satellite, declared: f"ns2:ns1:{declared}", id="through-relay"),
])
def test_end_of_own_utterance_passes(run_negative_test, end_type, end_session):
    run_negative_test(end_type, end_session)

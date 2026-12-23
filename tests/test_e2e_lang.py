"""
Language-dependent intent matching E2E tests via HiveMind.

Tests that session language propagation through HiveMind affects
intent matching correctly. Skills only match intents for languages
they have locale files for.

Test IDs
--------
TS-LANG-01 through TS-LANG-05
"""

from uuid import uuid4

import pytest
from ovos_bus_client.message import Message
from ovos_spec_tools import SpecMessage
from ovos_workshop.intents import IntentBuilder
from ovos_workshop.skills import OVOSSkill

from hivescope.topology import TopologyBuilder
from tests.conftest import (
    skill_not_ready,
    open_capture,
    make_ovoscope_agent,
    VOICE_TYPES,
    SKILL_HELLO,
    skill_missing, make_utterance, intent_matched, utterance_ended,
    wait_for_skill_intents,
)

# MiniCroft boot alone can take up to MINICROFT_READY_TIMEOUT (180s), and skill
# handlers run serially after that, so the repo-wide 30s default is far too
# tight for this module.
pytestmark = pytest.mark.timeout(300)

# ovos-skill-hello-world 0.2.8a2 moved HelloWorldIntent from an Adapt
# IntentBuilder to HelloWorldIntent.intent, so only Padatious matches it.
HELLO_PIPELINE = ["ovos-padatious-pipeline-plugin-high"]
DEFAULT_PIPELINE = [
    "ovos-adapt-pipeline-plugin-high",
    "ovos-padatious-pipeline-plugin-high",
    "ovos-adapt-pipeline-plugin-medium",
    "ovos-padatious-pipeline-plugin-medium",
    "ovos-adapt-pipeline-plugin-low",
    "ovos-padatious-pipeline-plugin-low",
    "ovos-fallback-pipeline-plugin-high",
    "ovos-fallback-pipeline-plugin-medium",
    "ovos-fallback-pipeline-plugin-low",
]

MULTILANG_SKILL_ID = "multilang-test-skill.test"


class MultiLangTestSkill(OVOSSkill):
    """Injected skill that responds differently based on language.

    Has no locale files, so the intent is registered programmatically with
    inline Adapt vocabulary. The padatious
    ``@intent_handler("test.lang.intent")`` form only logs ``Unable to find
    "test.lang.intent"`` for a package-less injected skill and never reaches
    the pipeline.
    """

    def initialize(self):
        self.register_vocabulary("test language", "TestLangKeyword")
        self.register_intent(
            IntentBuilder("TestLangIntent").require("TestLangKeyword"),
            self.handle_lang_test,
        )

    def handle_lang_test(self, message: Message):
        lang = self.lang
        self.speak(f"language is {lang}")


@pytest.fixture(scope="module")
def lang_topology():
    """MiniCroft with hello-world + multilang test skill."""
    agent = make_ovoscope_agent(
        skill_ids=[SKILL_HELLO],
        extra_skills={MULTILANG_SKILL_ID: MultiLangTestSkill}
    )

    if not wait_for_skill_intents(agent, SKILL_HELLO):
        skill_not_ready(f"{SKILL_HELLO} registered no intent handler "
                    f"within 120s - the skill did not load")

    b = TopologyBuilder()
    try:
        b.add_master("M0", agent_protocol=agent)
        b.add_satellite("S0", upstream=b.get_master("M0"),
                         allowed_types=VOICE_TYPES)
        b.start_all()
        yield b, agent
    finally:
        b.stop_all()
        agent.shutdown()


@pytest.mark.skipif(skill_missing(SKILL_HELLO), reason="ovos-skill-hello-world not installed")
class TestLangPropagation:
    """TS-LANG-01..02 — language propagation through HiveMind."""

    def test_english_utterance_matches(self, lang_topology):
        """TS-LANG-01 — en-US utterance matches hello-world intent."""
        b, agent = lang_topology
        agent.clear()
        s0 = b.get_satellite("S0")

        cap = open_capture(agent)
        s0.send(make_utterance("hello world", HELLO_PIPELINE, s0.shim.session_id,
                                lang="en-US"))
        messages = cap.wait(timeout=15)

        assert intent_matched(messages, SKILL_HELLO) is not None, (
            f"English utterance should match.\nCaptured: {[m.msg_type for m in messages]}"
        )

    def test_lang_preserved_in_hub_message(self, lang_topology):
        """TS-LANG-02 — lang field preserved when message reaches hub bus."""
        b, agent = lang_topology
        agent.clear()
        s0 = b.get_satellite("S0")

        cap = open_capture(agent)
        s0.send(make_utterance("hello world", HELLO_PIPELINE, s0.shim.session_id,
                                lang="en-US"))
        messages = cap.wait(timeout=15)

        utterance = next(
            (m for m in messages if m.msg_type == "recognizer_loop:utterance"),
            None,
        )
        assert utterance is not None
        assert utterance.data.get("lang") == "en-US"


@pytest.mark.skipif(skill_missing(SKILL_HELLO), reason="ovos-skill-hello-world not installed")
class TestLangMismatch:
    """TS-LANG-03..04 — wrong language does not match English-only skill."""

    def test_german_utterance_no_match(self, lang_topology):
        """TS-LANG-03 — German 'hallo welt' does not match en-US hello-world."""
        b, agent = lang_topology
        agent.clear()
        s0 = b.get_satellite("S0")

        session_id = str(uuid4())
        cap = open_capture(agent)
        s0.send(make_utterance("hallo welt", HELLO_PIPELINE, session_id,
                                lang="de-DE"))
        messages = cap.wait(timeout=15)

        # Should NOT match the hello-world skill (English-only vocab)
        assert intent_matched(messages, SKILL_HELLO) is None, (
            f"German utterance should not match English intent.\nCaptured: {[m.msg_type for m in messages]}"
        )
        assert utterance_ended(messages, session_id), (
            f"Utterance did not reach the end of the hub pipeline.\nCaptured: {[m.msg_type for m in messages]}"
        )

    def test_french_utterance_no_match(self, lang_topology):
        """TS-LANG-04 — French 'bonjour le monde' does not match en-US hello-world."""
        b, agent = lang_topology
        agent.clear()
        s0 = b.get_satellite("S0")

        session_id = str(uuid4())
        cap = open_capture(agent)
        s0.send(make_utterance("bonjour le monde", HELLO_PIPELINE, session_id,
                                lang="fr-FR"))
        messages = cap.wait(timeout=15)

        assert intent_matched(messages, SKILL_HELLO) is None, (
            f"French utterance should not match English intent.\nCaptured: {[m.msg_type for m in messages]}"
        )
        assert utterance_ended(messages, session_id), (
            f"Utterance did not reach the end of the hub pipeline.\nCaptured: {[m.msg_type for m in messages]}"
        )


@pytest.mark.skipif(skill_missing(SKILL_HELLO), reason="ovos-skill-hello-world not installed")
class TestLangInResponse:
    """TS-LANG-05 — skill response carries the correct language."""

    def test_response_lang_matches_request(self, lang_topology):
        """TS-LANG-05 — speak message session lang matches request lang."""
        b, agent = lang_topology
        agent.clear()
        s0 = b.get_satellite("S0")

        cap = open_capture(agent)
        s0.send(make_utterance("hello world", HELLO_PIPELINE, s0.shim.session_id,
                                lang="en-US"))
        messages = cap.wait(timeout=15)

        speak = next((m for m in messages if m.msg_type == SpecMessage.SPEAK), None)
        assert speak is not None
        sess = speak.context.get("session", {})
        assert sess.get("lang") == "en-US", (
            f"Response lang should be en-US, got {sess.get('lang')}"
        )

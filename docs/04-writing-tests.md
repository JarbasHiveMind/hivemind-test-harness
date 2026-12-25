# Write a Test
<!-- agent-hint
covers: where a test goes, fixtures and helpers, and the rules that CI enforces
source: tests/conftest.py, tests/test_escalate.py, pyproject.toml, test/test_e2e_sharding.py, spec_coverage/plugin.py
generated: no
verify: python3 docs/check_examples.py
see: 03-topologies.md, 02-protocol-coverage.md
-->

This page shows how to add a test to the harness.

## Where the test goes

| The test needs | Put it in |
|---|---|
| The message handling of one repository | `tests/e2e/` of that repository, with hivescope |
| Relays or a large topology | `tests/` of this repository |
| A real OVOS skill | `tests/test_e2e_*.py` |
| An embedded or JavaScript client | `tests/test_embedded_*.py`, `tests/test_js_e2e.py` or `tests/test_micropython_e2e.py` |
| Load on a real listener | `tests/`, with `@pytest.mark.slow` |

## Example

This test sends an `ESCALATE` from a satellite behind a relay. It checks that the relay and the top node both process it.

<!-- excerpt: tests/test_escalate.py -->
```python
def _escalate_msg():
    inner = HiveMessage(HiveMessageType.RENDEZVOUS,
                        payload={"data": "escalate-payload"})
    return HiveMessage(HiveMessageType.ESCALATE, payload=inner)
```

<!-- excerpt: tests/test_escalate.py -->
```python
    def test_escalate_reaches_top_master(self, chain_topology):
        b = chain_topology
        s0 = b.get_satellite("S0")
        m0 = b.get_master("M0")
        r1_master = b.get_master("R1_master")

        m0_escalate_calls = []
        m0.hm_protocol.escalate_callback = m0_escalate_calls.append

        r1_escalate_calls = []
        r1_master.hm_protocol.escalate_callback = r1_escalate_calls.append

        s0.send(_escalate_msg())

        assert len(r1_escalate_calls) == 1, "Relay master should process ESCALATE"
        assert len(m0_escalate_calls) == 1, "Top master should also receive ESCALATE"
```

## Build your own topology

Use `TopologyBuilder` when no fixture fits. Call `start_all()` after you add the nodes, and `stop_all()` in a `finally` block.

The server admits only the message types in the `allowed_types` of a client. A satellite without `recognizer_loop:utterance` gets `hive.policy.denied` for an utterance. `VOICE_TYPES` holds these types:

- `recognizer_loop:utterance`
- `recognizer_loop:record_begin`
- `recognizer_loop:record_end`
- `recognizer_loop:b64_transcribe`
- `speak:b64_audio`

## Helpers

`tests/conftest.py` defines these helpers:

| Helper | Use |
|---|---|
| `poll_until(predicate, timeout)` | Wait for a condition. It raises `PollTimeout` when the time ends |
| `free_port()` | Get a free TCP port |
| `skill_missing(*skill_ids)` | True when one of the skills is not installed |
| `make_ovoscope_agent(skill_ids)` | An agent with a live MiniCroft and a 180 second start limit |
| `wait_for_skill_intents(agent, skill_id)` | Wait until the skill registers a handler |
| `skill_not_ready(reason)` | Fail under CI, and skip on a developer machine |
| `make_utterance(text, pipeline, session_id)` | An utterance message with a session and a pipeline |
| `open_capture(agent)` | A capture that ends when the utterance ends |
| `wait_for_satellite_message(satellite, msg_type)` | Wait for an OVOS message at the satellite |
| `intent_matched(messages, skill_id)` | The match notification of a skill, or `None` |
| `utterance_ended(messages, session_id)` | True when the utterance of the session ended |
| `assert_types_in_order(messages, *types)` | Check the order of message types |

## Rules that CI enforces

- Each `tests/test_e2e_*.py` module must be in exactly one shard of the `ovos-e2e` job. `test/test_e2e_sharding.py` checks this.
- The default limit of a test is 30 seconds in `harness-tests` and 300 seconds in `ovos-e2e`. A `pytest.mark.timeout(<seconds>)` mark on a test or a module replaces the default in both jobs.
- pytest runs with `--strict-markers`. Register a new marker in `pyproject.toml`.
- A test that proves a specification clause has the `clause` mark. See [Protocol coverage](02-protocol-coverage.md).

## Negative utterance tests

A test that expects no answer also checks `utterance_ended()`. Without it, the test passes when the utterance never reaches the server. Declare a new session id for each check, so that the late end of an earlier utterance cannot satisfy it.

## Load tests

The `tornado_hub` fixture starts the real listener. Give each satellite its own access key with `tornado_hub.register(name)`. The Noise pin store uses the access key, so two satellites with one key retry the handshake.

---
[← Prev](03-topologies.md) · [Home](index.md) · [Next →](05-running-tests.md)

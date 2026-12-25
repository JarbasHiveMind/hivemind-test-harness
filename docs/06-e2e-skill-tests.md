# Skill Tests
<!-- agent-hint
covers: how a skill test connects a satellite to real OVOS skills, the skill ids, mocks and known failures
source: tests/conftest.py, tests/test_e2e_*.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: 05-running-tests.md, 07-message-routing.md
-->

The skill tests run real OVOS skills behind hivemind-core. A satellite sends an utterance, and the test checks what returns to it.

## How it works

```mermaid
sequenceDiagram
    participant S as Satellite
    participant M as Master node
    participant A as MiniCroft
    S->>M: BUS recognizer_loop:utterance
    M->>A: utterance with session and peer
    A->>M: speak, addressed to the peer
    M->>S: BUS speak
```

The agent of the master node is `OvoscopeAgentProtocol` of hivescope. It holds a MiniCroft from [ovoscope](https://github.com/OpenVoiceOS/ovoscope), which runs the OVOS intent service and the skills. `make_ovoscope_agent(skill_ids)` builds it. The first start loads the default plugins, so give the module a long time limit.

A skill registers its intents after it loads. Call `wait_for_skill_intents()` before the first utterance. A test sets the intent pipeline in the session of its utterance.

## Skills

A module skips its tests when a skill that it needs is not installed.

| Constant | Skill id | In the ovos extra | Modules |
|---|---|---|---|
| `SKILL_HELLO` | `ovos-skill-hello-world.openvoiceos` | yes | test_e2e_acl_skills.py, test_e2e_admin_broadcast.py, test_e2e_binary_skill.py, test_e2e_lang.py, test_e2e_misc_skills.py, test_e2e_multi_satellite.py, test_e2e_relay_acl.py, test_e2e_relay_skills.py, test_e2e_session.py, test_e2e_shared_bus.py, test_e2e_stop.py |
| `SKILL_DATETIME` | `ovos-skill-date-time.openvoiceos` | yes | test_e2e_acl_skills.py, test_e2e_relay_acl.py, test_e2e_session.py, test_e2e_skills.py |
| `SKILL_PERSONAL` | `ovos-skill-personal.openvoiceos` | no | test_e2e_skills.py |
| `SKILL_NAPTIME` | `ovos-skill-naptime.openvoiceos` | no | test_e2e_skills.py |
| `SKILL_FALLBACK` | `ovos-skill-fallback-unknown.openvoiceos` | yes | test_e2e_acl_skills.py, test_e2e_relay_acl.py, test_e2e_skills.py |
| `SKILL_VOLUME` | `ovos-skill-volume.openvoiceos` | yes | test_e2e_acl_skills.py, test_e2e_get_response.py, test_e2e_multi_satellite.py, test_e2e_relay_skills.py, test_e2e_volume_phal.py |
| `SKILL_EASTER_EGGS` | `ovos-skill-easter-eggs.openvoiceos` | no | test_e2e_ask_yesno_selection.py, test_e2e_skills.py |
| `SKILL_SPELLING` | `ovos-skill-spelling.openvoiceos` | no | test_e2e_skills.py |
| `SKILL_PARROT` | `ovos-skill-parrot.openvoiceos` | no | test_e2e_converse.py |
| `SKILL_IP` | `ovos-skill-ip.openvoiceos` | no | test_e2e_misc_skills.py |
| `SKILL_COUNT` | `ovos-skill-count.openvoiceos` | yes | test_e2e_misc_skills.py, test_e2e_stop.py |
| `SKILL_RANDOMNESS` | `skill-ovos-randomness.openvoiceos` | yes | test_e2e_converse_advanced.py, test_e2e_get_response.py |
| `SKILL_DICTATION` | `ovos-skill-dictation.openvoiceos` | no | test_e2e_converse_advanced.py |
| `SKILL_TUNEIN` | `ovos-skill-tunein.openvoiceos` | no | none |

Three ids differ from the entry point that the package registers:

- `SKILL_SPELLING`: ovos-skill-spelling registers `skill-ovos-spelling.openvoiceos`.
- `SKILL_EASTER_EGGS`: skill-easter-eggs registers `skill-easter-eggs.openvoiceos`.
- `SKILL_TUNEIN`: ovos-skill-tunein registers `skill-ovos-tunein.openvoiceos`. No module uses this id.

The spelling tests and the easter-eggs tests therefore skip, also when the skill is installed.

## Test skills and mocks

Some modules define their own skill or mock in the test file:

- `SatelliteAutoResponder` answers a spoken question from the satellite, for `get_response()` dialogs.
- `test_e2e_ocp.py` injects a skill that emits `ovos.common_play.*` messages.
- `test_e2e_scheduler.py` injects a skill that calls `schedule_event()`, with `enable_event_scheduler=True`.
- `MockVolumePHAL` in `test_e2e_volume_phal.py` records `mycroft.volume.*` messages on the internal bus of the satellite.

## Negative tests

A test that expects no answer must first prove that the utterance reached the server and ended. Use `utterance_ended()` with a new session id.

## Known failures

| Test | Cause |
|---|---|
| Full two-turn `get_response()` dialog | [hivemind-test-harness#93](https://github.com/JarbasHiveMind/hivemind-test-harness/issues/93) |
| Some `ask_yesno()` and `ask_selection()` steps | `get_response()` over HiveMind does not complete in these steps |
| Dictation capture | [hivemind-test-harness#86](https://github.com/JarbasHiveMind/hivemind-test-harness/issues/86) |
| Outbound message blacklist | hivemind-core has no outbound message blacklist. It admits messages by `allowed_types` |
| Date and time intents | Padatious training of the skill fails in some boots, so the mark is not strict |

These tests have the `xfail` mark. Four more tests can pass when they must fail: two hello world tests ([#105](https://github.com/JarbasHiveMind/hivemind-test-harness/issues/105)) and two language tests ([#106](https://github.com/JarbasHiveMind/hivemind-test-harness/issues/106)).

---
[← Prev](05-running-tests.md) · [Home](index.md) · [Next →](07-message-routing.md)

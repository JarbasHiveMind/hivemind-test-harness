# Protocol Coverage
<!-- agent-hint
covers: the clause list of the specifications, the coverage gate, and the test modules with their CI jobs
source: spec_coverage/, tests/, .github/workflows/tests.yml, .github/workflows/nightly-slow.yml, .github/workflows/spec-drift.yml
generated: no
verify: python3 docs/check_examples.py
see: 04-writing-tests.md, 05-running-tests.md
-->

This page shows how the harness counts its coverage of the HiveMind specifications. It also lists the test modules.

## Clauses of the specifications

The [ten specifications](https://github.com/JarbasHiveMind/architecture) of HiveMind hold the requirements of the protocol. `spec_coverage/clauses.tsv` lists each sentence with a MUST or SHOULD keyword. It leaves out the "Conformance" section of each specification, because that section repeats the body. Its first line names the commit of `architecture` that the list comes from. A sentence with two keywords gives two clauses.

The list holds the id and the level of a clause, not its text. `extract.py --text` prints the sentences from a clone of `architecture`.

An id looks like `CRYPTO-1/3.4/1a78`. It holds the specification, the section and a hash of the sentence. An edit in another sentence does not move an id. An edit in the sentence itself gives a new id, so its test shows up for review.

These commands print the coverage. CI writes the same table in the summary of the `spec-coverage` job:

```bash
python spec_coverage/gate.py           # the table by specification
python spec_coverage/gate.py --gaps    # also the open MUST clauses
```

### Mark a test

```python
@pytest.mark.clause("CRYPTO-1/3.4/1a78")
def test_psk_derivation_matches_the_specification():
    ...
```

Put the mark on a test only when the test obeys all of these rules:

- The test drives the public entry points.
- The test turns red when the implementation breaks the clause.
- For a MUST NOT, the test tries the forbidden case.

A test that passes on any exception proves no clause. A test that asserts only that a message arrived proves no clause. When in doubt, leave the clause as a gap.

A marked test for a known defect needs
`@pytest.mark.xfail(strict=True, reason="<repo>#<issue>: ...")`.

### The status file

`spec_coverage/status.tsv` has one line for each clause that no test here proves:

| Status | Meaning | Note |
|---|---|---|
| `gap` | no test proves it | optional: what is missing |
| `untestable` | no test can observe it, for example a rule for authors | the reason |
| `elsewhere` | a test in another repository proves it | `<owner>/<repo> <file>::<test>` |

### What makes CI red

`spec-coverage-lint` is red in these cases:

- A clause has no mark and no line in the status file.
- A clause has both a mark and a line.
- A mark or a line names an unknown id.
- Two marked tests have one name.
- The clause list differs from the commit of `architecture` that it names.
- A line of the status file is not valid, for example a second line for one clause or an `untestable` line without a reason.
- A clause mark is not a decorator of a function or a class, for example in `pytestmark`.
- A test in `test/` fails: a test of the gate, or the check that each `tests/test_e2e_*.py` module is in exactly one shard.

The other jobs check these things:

| Job | Red when |
|---|---|
| `spec-coverage` | A marked test, or one parameter or subtest of it, ran in no job, only skipped, or failed |
| `spec-elsewhere` (each night) | A test that an `elsewhere` line names is gone |
| `spec-drift` (each week) | The clause list differs from the `dev` branch of `architecture` |

Each test job of `tests.yml` writes the outcome of its marked tests to a file, with
`--clause-results` in `PYTEST_ADDOPTS`, and uploads it. `spec-coverage` joins
the files of these jobs and shards. The nightly `slow-tests` job writes no such file. The `elsewhere` check finds the name of the
test, but it cannot tell whether the CI of the other repository skips it.

### Update the clause list

Pull requests compare the list with the commit in its first line. Only the `spec-drift` job compares it with `dev`. When that job is red, update the list and its commit:

```bash
git clone https://github.com/JarbasHiveMind/architecture <clone of architecture>
python spec_coverage/extract.py <clone of architecture> origin/dev --check  # show the changes
python spec_coverage/extract.py <clone of architecture> origin/dev          # write the list
python spec_coverage/extract.py <clone of architecture> --text              # read the sentences
python spec_coverage/gate.py
```

The gate then names each mark and each line with a changed clause. Read the new
sentence, review the test, and put the new id in the mark or in the line.

## Message types

| Type | Modules that test it |
|---|---|
| `HANDSHAKE` | `test_handshake.py`, `test_protocol_v3_noise.py`, `test_spec_crypto1.py` |
| `HELLO` | `test_handshake.py`, `test_spec_bridge1_session_nat.py` |
| `BUS` | `test_bus.py`, `test_route_metadata.py`, `test_protocol_rules.py` |
| `SHARED_BUS` | `test_shared_bus.py`, `test_e2e_shared_bus.py`, `test_spec_wire1.py` |
| `BROADCAST` | `test_broadcast.py`, `test_spec_node1.py` |
| `PROPAGATE` | `test_propagate.py`, `test_routing.py`, `test_ping_pong.py` |
| `ESCALATE` | `test_escalate.py`, `test_routing.py` |
| `INTERCOM` | `test_intercom.py`, `test_protocol_fixes.py` |
| `PING` | `test_ping_pong.py`, `test_ping_exactly_once.py` |
| `QUERY` | `test_query.py`, `test_conformance_wave5.py` |
| `CASCADE` | `test_cascade.py` |
| `RENDEZVOUS` | `test_rendezvous.py`, `test_unimplemented_types.py` |
| `BINARY` | `test_binary.py`, `test_e2e_binary_skill.py`, `test_voice_pe_protocol.py` |

`test_binary.py` sends each of the seven binary payload types.

## Test modules

The second column names the CI jobs that run at least one test of the module. `slow-tests` runs each night. The other jobs run on each pull request.

| Module | CI job | What it tests |
|---|---|---|
| `test_acl.py` | harness-tests | Skill and intent blacklists on the session, and `allowed_types` |
| `test_all_topologies.py` | harness-tests, slow-tests | `BUS`, `PROPAGATE` and `ESCALATE` on six topology fixtures. `BROADCAST`, `SHARED_BUS` and `BINARY` on the smaller ones |
| `test_audio_transformers.py` | harness-tests | Transformer hooks of the audio binary protocol |
| `test_binary.py` | harness-tests | Binary payloads |
| `test_broadcast.py` | harness-tests | `BROADCAST` from the server, an admin and a non-admin, and `target_site_id` |
| `test_bus.py` | harness-tests | `BUS` injection, replies, `allowed_types`, several satellites |
| `test_cascade.py` | harness-tests | `CASCADE` answers, access control and the select callback |
| `test_conformance_wave5.py` | harness-tests | Query timeout, HTTP retention bound, binary metadata limit, audio format refusal |
| `test_e2e_acl_skills.py` | ovos-e2e (1) | Blacklists against real skills |
| `test_e2e_admin_broadcast.py` | ovos-e2e (1) | Admin broadcast with a live agent |
| `test_e2e_ask_yesno_selection.py` | ovos-e2e (3) | `ask_yesno()` and `ask_selection()` |
| `test_e2e_binary_skill.py` | ovos-e2e (1) | Binary audio, then a skill answer |
| `test_e2e_converse.py` | ovos-e2e (1) | Converse with the parrot skill |
| `test_e2e_converse_advanced.py` | ovos-e2e (2) | Cancel, timeout, concurrent dialogs, dictation |
| `test_e2e_get_response.py` | ovos-e2e (2) | `get_response()` dialogs |
| `test_e2e_lang.py` | ovos-e2e (1) | Session language |
| `test_e2e_misc_skills.py` | ovos-e2e (4) | IP and count skills, empty and long utterances |
| `test_e2e_multi_satellite.py` | ovos-e2e (4) | A response reaches only the satellite that asked |
| `test_e2e_ocp.py` | ovos-e2e (4) | OCP messages from a test skill |
| `test_e2e_relay_acl.py` | ovos-e2e (5) | Blacklists through a relay |
| `test_e2e_relay_skills.py` | ovos-e2e (5) | Skills behind one and two relays |
| `test_e2e_scheduler.py` | ovos-e2e (6) | `schedule_event()` callbacks |
| `test_e2e_session.py` | ovos-e2e (6) | Session identity, pipeline and language |
| `test_e2e_shared_bus.py` | ovos-e2e (6) | `SHARED_BUS` with a live agent |
| `test_e2e_skills.py` | ovos-e2e (6) | Date-time, personal, naptime, fallback, easter-eggs and spelling skills |
| `test_e2e_stop.py` | ovos-e2e (6) | The stop command |
| `test_e2e_volume_phal.py` | ovos-e2e (6) | Volume messages that reach the satellite |
| `test_embedded_clients.py` | micropython-e2e | Settings and message callbacks of the MicroPython client, without a server |
| `test_embedded_comprehensive.py` | embedded-tests | MicroPython client cryptography and binary protocol |
| `test_embedded_interop.py` | embedded-tests | Cryptography between the MicroPython client and hivemind-bus-client |
| `test_escalate.py` | harness-tests | `ESCALATE` and `can_escalate` |
| `test_handshake.py` | harness-tests | Handshake, sessions, invalid keys |
| `test_handshake_rate_limit.py` | harness-tests | Rate limit of failed handshakes |
| `test_helloworld_hivemind.py` | ovos-e2e (1) | The hello world skill through a satellite |
| `test_hivemind_bus_client_e2e.py` | harness-tests | hivemind-bus-client over a localhost WebSocket |
| `test_intercom.py` | harness-tests | `INTERCOM` |
| `test_js_e2e.py` | js-e2e | The JavaScript client |
| `test_load_admission.py` | slow-tests | Many connections at once on the real listener |
| `test_micropython_e2e.py` | micropython-e2e | The MicroPython client over a localhost WebSocket |
| `test_ovoscope_integration.py` | ovos-e2e (1) | The OvoScope agent with the OVOS intent service |
| `test_ping_exactly_once.py` | harness-tests | Each node gets each `PING` one time |
| `test_ping_pong.py` | harness-tests, slow-tests | `PING` discovery and the hive map |
| `test_propagate.py` | harness-tests | `PROPAGATE` and `can_propagate` |
| `test_protocol_fixes.py` | harness-tests | Regression tests of protocol defects |
| `test_protocol_rules.py` | harness-tests | Which messages a node consumes and which it forwards |
| `test_protocol_v3_noise.py` | ovos-e2e (2) | Protocol v3 against a `hivemind-core` process |
| `test_query.py` | harness-tests | `QUERY` answers and escalation |
| `test_rendezvous.py` | harness-tests | Store-and-forward mailbox. Skips without `hivemind-rendezvous` |
| `test_route_metadata.py` | harness-tests | Route data on forwarded messages |
| `test_routing.py` | harness-tests | `ESCALATE` and `PROPAGATE` through two relays |
| `test_shared_bus.py` | harness-tests | `SHARED_BUS` |
| `test_skill_not_ready.py` | harness-tests | A skill fixture fails under CI and skips on a developer machine |
| `test_solver_harness.py` | ovos-e2e (4) | `HiveMindSolver` with a mock client |
| `test_spec_agent1.py` | harness-tests | HIVEMIND-AGENT-1 |
| `test_spec_audio1.py` | harness-tests | HIVEMIND-AUDIO-1 |
| `test_spec_bridge1.py` | harness-tests | HIVEMIND-BRIDGE-1 payload and session |
| `test_spec_bridge1_session_fields.py` | harness-tests | HIVEMIND-BRIDGE-1 session fields, and the changes that the server makes |
| `test_spec_bridge1_session_nat.py` | harness-tests | HIVEMIND-BRIDGE-1 session ids per connection |
| `test_spec_crypto1.py` | harness-tests | HIVEMIND-CRYPTO-1 |
| `test_spec_msg1.py` | harness-tests | HIVEMIND-MSG-1 |
| `test_spec_musts.py` | harness-tests | Requirements from several specifications |
| `test_spec_node1.py` | harness-tests | HIVEMIND-NODE-1 |
| `test_spec_policy1.py` | harness-tests | HIVEMIND-POLICY-1 |
| `test_spec_wire1.py` | harness-tests | HIVEMIND-WIRE-1 |
| `test_topology_plots.py` | ovos-e2e (6), slow-tests | Plot files of the topologies |
| `test_unimplemented_types.py` | harness-tests | Frames that must not break a node |
| `test_utterance_ended.py` | harness-tests, ovos-e2e (1) | The end-of-utterance check of the negative tests |
| `test_voice_pe_protocol.py` | harness-tests | The message flows of a Voice PE satellite |

The CI jobs do not check out the MicroPython client for `embedded-tests`, so its two modules skip there.

Two guard modules are in `test/`, and the `spec-coverage-lint` job runs them:

| Module | What it tests |
|---|---|
| `test/test_e2e_sharding.py` | Each `tests/test_e2e_*.py` module is in exactly one `ovos-e2e` shard |
| `test/test_spec_coverage.py` | The clause gate fails for each way in which a clause can lose its test |

---
[← Prev](01-architecture.md) · [Home](index.md) · [Next →](03-topologies.md)

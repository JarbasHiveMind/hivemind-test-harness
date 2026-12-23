# Protocol Coverage

The first section shows how to read the coverage of the specifications. The
other sections list the test modules and the behaviour that each one tests.

## Clauses of the specifications

The [ten specifications](https://github.com/JarbasHiveMind/architecture) of
HiveMind hold the requirements of the protocol. `spec_coverage/clauses.tsv`
lists each sentence with a MUST or SHOULD keyword, and the commit of
`architecture` that the list comes from. A sentence with two keywords gives
two clauses. The list holds the id and the level of a clause, not its text:
`extract.py --text` prints the sentences from a clone of `architecture`.

An id looks like `CRYPTO-1/3.4/1a78`: the specification, the section and a hash
of the sentence. An edit in another sentence does not move an id. An edit in the
sentence itself gives a new id, so its test shows up for review.

These commands print the coverage. CI writes the same table in the summary of
the `spec-coverage` job:

```bash
python spec_coverage/gate.py           # the table by specification
python spec_coverage/gate.py --gaps    # also each clause with no test
```

### Mark a test

```python
@pytest.mark.clause("CRYPTO-1/3.4/1a78")
def test_psk_derivation_matches_the_specification():
```

Put the mark on a test only when all of these are true:

- the test drives the public entry points;
- the test turns red when the implementation breaks the clause;
- for a MUST NOT, the test tries the forbidden case.

A test that passes on any exception, or that asserts only that a message
arrived, proves no clause. When in doubt, leave the clause as a gap.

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

| Job | Red when |
|---|---|
| `spec-coverage-lint` | a clause has no mark and no line; a clause has both; a mark or a line names an unknown id; two marked tests have one name; the clause list differs from the commit of `architecture` that it names; a test of the gate fails |
| `spec-coverage` | a marked test, or one parameter or subtest of it, ran in no job, was skipped or deselected in every job, or failed |
| `spec-elsewhere` (nightly) | a test of an `elsewhere` line is gone |
| `spec-drift` (weekly) | the clause list differs from the `dev` branch of `architecture` |

Each test job writes the outcome of its marked tests to a file, with
`--clause-results` in `PYTEST_ADDOPTS`, and uploads it. `spec-coverage` joins
the files of all jobs and shards. The `elsewhere` check finds the name of the
test, but it cannot tell whether the CI of the other repository skips it.

### Update the clause list

Pull requests compare the list with the commit in its first line; only the weekly `spec-drift` job compares it with `dev`.
When that job is red, update the list and its commit:

```bash
git clone https://github.com/JarbasHiveMind/architecture <clone of architecture>
python spec_coverage/extract.py <clone of architecture> origin/dev --check  # show the changes
python spec_coverage/extract.py <clone of architecture> origin/dev          # write the list
python spec_coverage/extract.py <clone of architecture> --text              # read the sentences
python spec_coverage/gate.py
```

The gate then names each mark and each line with a changed clause. Read the new
sentence, review the test, and put the new id in the mark or in the line.

---

## Message Types (`HiveMessageType`)

| Type | Value | Direction | Description | Status | Test file(s) |
|---|---|---|---|---|---|
| HANDSHAKE | `shake` | both | Noise handshake of protocol 3 (XXpsk2, KKpsk0) | tested | `test_handshake.py`, `test_protocol_v3_noise.py` |
| HELLO | `hello` | both | Session sync after handshake | tested | `test_handshake.py` |
| BUS | `bus` | both | OVOS bus message injection | tested | `test_bus.py`, `test_route_metadata.py`, the `test_e2e_*` suite |
| SHARED_BUS | `shared_bus` | satellite→master | Passive bus monitoring | tested | `test_shared_bus.py` |
| BROADCAST | `broadcast` | admin-satellite→master→all | Fan-out to all connected nodes | tested | `test_broadcast.py` |
| PROPAGATE | `propagate` | satellite→master→siblings+upstream | Fan-out + escalate combined | tested | `test_propagate.py` |
| ESCALATE | `escalate` | satellite→masters-only | Forward up authority chain | tested | `test_escalate.py` |
| INTERCOM | `intercom` | satellite→master→target-satellite | RSA-encrypted peer-to-peer routing | tested | `test_intercom.py` |
| PING | `ping` | both | Network topology discovery | tested | `test_ping_pong.py`, `test_ping_exactly_once.py` |
| QUERY | `query` | upstream+response | Like ESCALATE but stops at first responder | tested | `test_query.py` |
| CASCADE | `cascade` | both+response | Like PROPAGATE but expects responses from all | tested | `test_cascade.py` |
| RENDEZVOUS | `rendezvous` | both | Store-and-forward mail for an offline peer; also the harness stand-in for an inert inner payload | tested | `test_rendezvous.py`, `test_unimplemented_types.py`, `test_propagate.py`, `test_escalate.py` |
| BINARY | `bin` | satellite→master | Binary data container (7 subtypes) | tested | `test_binary.py`, `test_e2e_binary_skill.py`. **Gap:** the binarize (bitstring) encoding is not covered — see [FAQ](../FAQ.md) |

### RENDEZVOUS

`HiveMindListenerProtocol.handle_rendezvous_message` serves RENDEZVOUS from a
store-and-forward mailbox when the optional `hivemind-rendezvous` package is installed
and `rendezvous.enabled` is set; every other node replies `not_a_rendezvous_node`.
Requires hivemind-core 4.13.0a1 and hivemind-rendezvous 1.0.0a1.

`test_rendezvous.py` (TS-RDV-01..09) covers deposit, collect and ack, the INTERCOM-only
rule, at-least-once redelivery before ack, and the mailbox binding — a caller cannot
collect or ack another node's mail, because the request has no field that names a
mailbox. The suite skips when hivemind-rendezvous is absent.

`test_unimplemented_types.py` still asserts only that a RENDEZVOUS frame reaches the
master without crashing; that remains valid as the inert-inner-payload case used by
PROPAGATE/ESCALATE/BROADCAST.

QUERY and CASCADE are fully implemented with dedicated handlers and test suites.

---

## Binary Payload Types (`HiveMindBinaryPayloadType`): all 7 covered

| Type | Value | Direction | Test |
|---|---|---|---|
| UNDEFINED | 0 | satellite→master | `test_binary.py::TestUndefinedBinary` |
| RAW_AUDIO | 1 | satellite→master | `test_binary.py::TestRawAudio` |
| NUMPY_IMAGE | 2 | satellite→master | `test_binary.py::TestNumpyImage` |
| FILE | 3 | satellite→master | `test_binary.py::TestFileTransfer` |
| STT_AUDIO_TRANSCRIBE | 4 | satellite→master | `test_binary.py::TestSttTranscribe` |
| STT_AUDIO_HANDLE | 5 | satellite→master | `test_binary.py::TestSttHandle` |
| TTS_AUDIO | 6 | master→satellite | `test_binary.py::TestReceiveTts` |

---

## Handshake

The in-process network completes the Noise handshake of protocol 3, with the PSK
that comes from the access key and the password (`test_handshake.py`,
`test_spec_crypto1.py`). `test_protocol_v3_noise.py` runs the same handshake
against a real `hivemind-core` process.

---|---|---|
| Password-based PAKE | tested | Default mode. All tests use this |
| RSA pubkey exchange | partial | `connect()` falls back to `start_handshake()` for no-password mode. Not exercised by a dedicated test |
| Pre-shared key | not tested | Requires `crypto_key` set in identity. No dedicated test |
| No crypto | not tested | Requires `require_crypto=False`. No dedicated test |

---

## Routing & Access Control

| Feature | Status | Test |
|---|---|---|
| `can_escalate=False` | tested | `test_escalate.py::TestEscalateRespectsCantEscalate` |
| `can_propagate=False` | tested | `test_propagate.py::TestPropagateCannotPropagate` |
| `is_admin` broadcast check | tested | `test_broadcast.py::TestBroadcastFromNonAdmin` |
| `msg_blacklist` (outbound) | removed upstream | hivemind-core is whitelist-only; `Client.message_blacklist` no longer exists. `register_satellite(msg_blacklist=...)` is accepted and ignored. The old `test_acl.py::TestMessageBlacklist` asserted removed behaviour and was deleted (see the comment at `tests/test_acl.py`). |
| `skill_blacklist` (downstream delivery) | tested | `test_acl.py::TestSkillBlacklist` (session injection) + `test_e2e_acl_skills.py` (live OVOS enforcement) |
| `intent_blacklist` (downstream delivery) | tested | `test_acl.py::TestIntentBlacklist` (session injection) + `test_e2e_acl_skills.py` (live OVOS enforcement) |
| `allowed_types` (admission whitelist) | tested | `test_bus.py::TestAllowedTypes`, `test_acl.py::TestAllowedTypes` — including the `hive.policy.denied` response with deny code `acl_disallowed_type` |
| `target_site_id` (BROADCAST) | tested | `test_broadcast.py::TestBroadcastTargetSiteId` |
| `target_pubkey` (INTERCOM) | tested | `test_intercom.py::TestIntercomNoEncryption` |

---

## Relay Chain Routing

| Scenario | Status | Test |
|---|---|---|
| ESCALATE climbs 1 relay | tested | `test_escalate.py::TestEscalateChain` |
| ESCALATE climbs 2 relays | tested | `test_routing.py::TestDeepChainEscalate` |
| PROPAGATE crosses 1 relay | tested | `test_propagate.py::TestPropagateChain` |
| PROPAGATE crosses 2 relays | tested | `test_routing.py::TestDeepChainPropagate` |
| BROADCAST downstream through relay | tested | `test_spec_musts.py::TestBroadcastThroughRelay` |
| QUERY through relay (no answer → escalate) | tested | `test_query.py::TestQueryEscalateOnTimeout::test_query_escalates_through_relay` |
| CASCADE through relay | tested | `test_cascade.py::TestCascadeRelayForwarding::test_cascade_reaches_top_master` |
| CASCADE select callback | tested | `test_cascade.py::TestCascadeSelectCallback` |
| BUS upstream through relay | implicit | ESCALATE/PROPAGATE cover cross-boundary routing |

---

## Session Management

| Behaviour | Status | Test |
|---|---|---|
| Each satellite gets unique `session_id` | tested | `test_handshake.py::TestMultipleSatellites` |
| Non-admin cannot use `session_id="default"` | tested | `test_handshake.py::TestAdminDefaultSession` |
| Admin can use any session | tested | `test_handshake.py::TestAdminDefaultSession` |
| Session context propagated through BUS | tested | `test_bus.py::TestSatelliteInjectsBus` |
| Session IDs don't bleed across satellites | tested | `test_bus.py::TestMultipleSatellitesBus` |

---

## All Test Modules

### In-process protocol layer (CI job: `harness-tests`)

| File | Purpose |
|---|---|
| `test_acl.py` | Skill/intent blacklist injection, allowed_types admission + deny code |
| `test_all_topologies.py` | Cross-topology protocol validation |
| `test_audio_transformers.py` | Audio pipeline transformer integration |
| `test_binary.py` | All 7 binary payload types |
| `test_broadcast.py` | Admin/non-admin broadcast, target_site_id |
| `test_bus.py` | BUS inject, reply, allowed_types, multi-satellite |
| `test_cascade.py` | CASCADE responses, star forwarding, relay, ACL, disambiguation |
| `test_escalate.py` | Upstream-only routing, can_escalate ACL |
| `test_handshake.py` | Handshake, session setup, multi-satellite |
| `test_hivemind_bus_client_e2e.py` | Real hivemind-bus-client over a loopback websocket |
| `test_intercom.py` | Peer-to-peer RSA-encrypted routing |
| `test_ping_exactly_once.py` | PING delivered exactly once per node across relays |
| `test_ping_pong.py` | PING network topology discovery |
| `test_propagate.py` | Fan-out + escalate, can_propagate ACL |
| `test_protocol_fixes.py` | Regression tests for bugs fixed in core/client |
| `test_protocol_rules.py` | Protocol invariant validation |
| `test_query.py` | QUERY local answer, escalate on timeout, relay chain, ACL |
| `test_route_metadata.py` | Route/hop metadata carried on forwarded messages |
| `test_routing.py` | Deep chain escalate/propagate, hop tracking |
| `test_shared_bus.py` | Passive bus monitoring (share_bus flag) |
| `test_unimplemented_types.py` | RENDEZVOUS / unknown-type stub safety |
| `test_rendezvous.py` | RENDEZVOUS deposit/collect/ack, mailbox binding, at-least-once |
| `test_voice_pe_protocol.py` | Voice PE protocol message handling |
| `test_conformance_wave5.py` | TRANSPORT-1 §4, NODE-1 §5.5, WIRE-1 §4.1 and AUDIO-1 §2 |
| `test_spec_agent1.py` | HIVEMIND-AGENT-1 agent-side contract |
| `test_spec_audio1.py` | HIVEMIND-AUDIO-1 binary audio contract |
| `test_spec_bridge1.py` | HIVEMIND-BRIDGE-1 source/destination/session fidelity |
| `test_spec_bridge1_session_nat.py` | HIVEMIND-BRIDGE-1 §4 per-connection session NAT, multiplex isolation, contents-merge, admin exemption |
| `test_spec_crypto1.py` | HIVEMIND-CRYPTO-1 handshake, AEAD and origin authentication |
| `test_spec_msg1.py` | HIVEMIND-MSG-1 normative requirements |
| `test_spec_musts.py` | Cross-spec MUSTs that had no other coverage |
| `test_spec_node1.py` | HIVEMIND-NODE-1 routing, flooding and relay duties |
| `test_spec_policy1.py` | HIVEMIND-POLICY-1 admission chain |
| `test_spec_wire1.py` | HIVEMIND-WIRE-1 framing and the frozen type registry |

### Live OVOS skill execution (CI job: `ovos-e2e`)

| File | Purpose |
|---|---|
| `test_e2e_acl_skills.py` | Downstream skill/intent blacklist ENFORCEMENT by OVOS |
| `test_e2e_admin_broadcast.py` | Admin broadcast reaching live skills |
| `test_e2e_ask_yesno_selection.py` | ask_yesno / ask_selection dialogs over HiveMind |
| `test_e2e_binary_skill.py` | Binary payload delivered to a skill |
| `test_e2e_converse.py` | Converse loop over HiveMind |
| `test_e2e_converse_advanced.py` | Cancel, timeout and concurrent get_response |
| `test_e2e_get_response.py` | get_response round-trips through a satellite |
| `test_e2e_lang.py` | Per-session language routing |
| `test_e2e_misc_skills.py` | IP/count skills and utterance edge cases |
| `test_e2e_multi_satellite.py` | Two satellites, independent sessions |
| `test_e2e_ocp.py` | OCP media pipeline over HiveMind |
| `test_e2e_relay_acl.py` | Blacklists compounding through a relay chain |
| `test_e2e_relay_skills.py` | Skill execution through 1 and 2 relays |
| `test_e2e_scheduler.py` | schedule_event callbacks reaching the satellite |
| `test_e2e_session.py` | Session identity end-to-end |
| `test_e2e_shared_bus.py` | shared_bus monitoring with a live agent |
| `test_e2e_skills.py` | Date-time / personal / naptime / fallback / spelling skills |
| `test_e2e_stop.py` | Stop handling over HiveMind |
| `test_e2e_volume_phal.py` | Volume skill against a mock PHAL on the satellite |
| `test_helloworld_hivemind.py` | Full utterance→skill→speak round-trip |
| `test_ovoscope_integration.py` | OvoscopeAgentProtocol with a real IntentService |
| `test_protocol_v3_noise.py` | Protocol v3 Noise XXpsk2 against a REAL hivemind-core subprocess |
| `test_solver_harness.py` | HiveMindSolver plugin harness |
| `test_topology_plots.py` | Topology + discovery plot rendering |

### Other runtimes

| File | CI job | Purpose |
|---|---|---|
| `test_js_e2e.py` | `js-e2e` | JavaScript client protocol compatibility (skips without `node`) |
| `test_embedded_interop.py` | `embedded-tests` | Embedded ↔ standard client crypto interoperability |
| `test_embedded_comprehensive.py` | `embedded-tests` | MicroPython crypto + binary protocol |
| `test_embedded_clients.py` | `micropython-e2e` | Embedded client protocol against an in-process server |
| `test_micropython_e2e.py` | `micropython-e2e` | MicroPython client over a loopback websocket |

The four embedded modules call `pytest.importorskip` on the MicroPython client
package, so they skip cleanly when that checkout is absent.

### CI guard (directory `test/`)

| File | Purpose |
|---|---|
| `test/test_e2e_sharding.py` | Asserts every `tests/test_e2e_*.py` appears in exactly one `ovos-e2e` shard |
| `test/test_spec_coverage.py` | Asserts that the clause gate turns red for each way in which a clause loses its test |

These modules sit in `test/`, not `tests/`. The `spec-coverage-lint` job runs them with `pytest test/`.

---

## Bugs Fixed in External Repos (with regression tests)

All bugs were fixed directly in the source repos, not monkey-patched in the test harness.

| Bug | Repo | File | Regression test |
|---|---|---|---|
| `bool(s.read(1))` always True (should be `.bool`) | hivemind-websocket-client | `serialization.py` | `test/test_serialization.py::TestDecodeBitstringRegressions` |
| `HiveMessage.__init__` missing nested-HiveMessage normalization | hivemind-websocket-client | `message.py` | `test/test_message.py::TestHiveMessageInitNormalization` |
| `message.serialize()` returns str but MycroftMessage requires dict | hivemind-websocket-client | `protocol.py` | `test/test_message.py` |
| `clients = {}` class-level dict shared across all instances | hivemind-core | `protocol.py` | `test/unittests/test_protocol_regressions.py::TestClientsInstanceDict` |
| `payload` (HiveMessage) passed as Message `data=` (requires dict) | hivemind-core | `protocol.py` | `test/unittests/test_protocol_regressions.py` |
| `message.payload.serialize()` fails for dict payload | hivemind-core | `protocol.py` | `test/unittests/test_protocol_regressions.py` |
| `handle_broadcast_message` forwarded inner payload instead of BROADCAST wrapper | hivemind-core | `protocol.py` | `test/unittests/test_protocol_regressions.py::TestHandleBroadcastForwardsBroadcastWrapper` |
| `handle_propagate_message` forwarded inner payload instead of PROPAGATE wrapper | hivemind-core | `protocol.py` | `test/unittests/test_protocol_regressions.py::TestHandlePropagateForwardsPropagateWrapper` |
| `handle_broadcast`/`handle_propagate` passed outer wrapper to `handle_intercom` (recursion) | hivemind-websocket-client | `protocol.py` | `test/test_protocol_regressions.py::TestHandleBroadcastIntercomRecursion` |

---
[← Architecture: HiveMind Test Harness](01-architecture.md) · [Home](index.md) · [Network Topologies →](03-topologies.md)

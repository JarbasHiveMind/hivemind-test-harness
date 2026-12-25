# Topologies
<!-- agent-hint
covers: the topology fixtures of the harness and their shapes
source: tests/conftest.py
generated: no
verify: python3 docs/check_examples.py
see: 04-writing-tests.md, 07-message-routing.md
-->

This page shows the topology fixtures that `tests/conftest.py` defines. Each fixture builds the nodes, starts them and stops them after the test.

| Fixture | ID | Shape |
|---|---|---|
| `minimal_topology` | T1 | One master node `M0` and one satellite `S0` |
| `star_topology` | T2 | `M0` and satellites `S0` to `S2`. A parameter changes the number |
| `admin_star_topology` | T2 | `M0`, the admin satellite `S0`, and `S1` and `S2` |
| `chain_topology` | T3 | `M0`, the relay `R1`, and `S0` |
| `deep_chain_topology` | T3 | `M0`, relays `R1` and `R2`, and `S0` |
| `huge_hive_topology` | T4 | `M0`, 10 relays and 46 satellites from a fixed random seed |
| `chaotic_hive_topology` | T5 | `M0`, 3 relays and 7 satellites in an irregular tree |
| `asymmetric_hive_topology` | T6 | A chain of 10 relays to `S_deep`, and 3 satellites on `M0` |

The satellites of these fixtures can send the message types in `VOICE_TYPES`. The relays have no allowed types. To send an utterance through a relay, build your own topology and give `allowed_types` to `add_relay()`.

## Chain

```mermaid
flowchart TD
    M0 --- R1["R1 (relay)"]
    R1 --- S0
```

A relay is a satellite of the node above it and a server for the nodes below it. Both sides share one agent bus.

## Irregular tree

```mermaid
flowchart TD
    M0 --- R1
    R1 --- S0
    R1 --- S1
    R1 --- S2
    M0 --- R2
    R2 --- S3
    R2 --- R3
    R3 --- S4
    R3 --- S5
    M0 --- S6
```

## One long branch

```mermaid
flowchart LR
    S_short0 --- M0
    S_short1 --- M0
    S_short2 --- M0
    M0 --- RA0
    RA0 -.- RA9["RA9 (10th relay)"]
    RA9 --- S_deep
```

## Huge mesh

`huge_hive_topology` has 10 relays and 46 satellites. The seed is fixed, so each run builds the same mesh. A test gets the number of connections from the helpers `huge_hive_total_satellites()` and `huge_hive_expected_satellites()`. The second number also counts the satellite side of each relay.

## Other builders

hivescope has its own builders in `hivescope.scenarios`, for example `single_satellite()` and `chain_topology()`. It also has the fixtures `topology`, `master_node`, `satellite_node`, `admin_satellite` and `restricted_satellite`.

---
[← Prev](02-protocol-coverage.md) · [Home](index.md) · [Next →](04-writing-tests.md)

# Message Routing
<!-- agent-hint
covers: what a node does with each message type, the context of an injected message, and the way back to the satellite
source: hivescope TestAgentProtocol and RelayAgentProtocol, hivemind-core protocol.py, tests/test_protocol_rules.py, tests/test_propagate.py, tests/test_broadcast.py
generated: no
verify: grep -n "class TestPayloadMessagesConsumedOnly" tests/test_protocol_rules.py
see: 01-architecture.md, 06-e2e-skill-tests.md
-->

This page shows where a message goes in a HiveMind mesh, as the tests of the harness check it.

## Consumed and forwarded messages

| Message type | What a node does |
|---|---|
| `BUS`, `SHARED_BUS`, `INTERCOM`, `BINARY` | The next node consumes it. The agent of a relay can send a `BUS` message up: see [Relays](#relays) |
| `ESCALATE` | It goes up, to each node above the sender. The sender needs `can_escalate` |
| `PROPAGATE` | It goes up and down, to all nodes but the sender. The sender needs `can_propagate` |
| `BROADCAST` | Each connected node gets it, and relays forward it. Only the server, or an admin with `can_broadcast`, can start it |

## An utterance, from satellite to agent

A satellite sends a `BUS` message. hivemind-core then does these steps in `handle_inject_agent_msg`:

1. It copies the session of the connection, and puts the fields of the message session over it.
2. It runs the policy chain. A message type that is not in `allowed_types` gets `hive.policy.denied`.
3. It runs the utterance transformers.
4. It writes the context keys, and puts the message on the agent bus.

| Context key | Value |
|---|---|
| `source` and `peer` | The peer id of the connection |
| `destination` | The label of the agent of the node |
| `session.session_id` | For an admin, the declared id. For other clients, the declared id with a prefix that identifies the client. The prefix stays the same after a reconnect |

A client cannot set `source` or `destination`. The node writes them.

## The way back

An OVOS skill answers with `message.reply()`, which swaps `source` and `destination`. The answer then names the peer in `destination`.

In the harness, `TestAgentProtocol` of hivescope reads the agent bus:

- It sends a message to each connected peer that `destination` names.
- It does not send a message when `source` names a connected peer, because that message is a request.
- It sets `source` to `hive` on the message that it sends.

Before the server sends an answer, it removes its prefix from the session id. The satellite gets the id that it declared.

## Relays

A relay shares one agent bus between its two sides. `RelayAgentProtocol` of hivescope sends a `BUS` message from below up to the node above. It routes the answer back by session id.

```mermaid
sequenceDiagram
    participant S as S0
    participant R as Relay R1
    participant M as M0
    S->>R: BUS utterance
    R->>M: BUS utterance, session id with the prefix that R1 added
    M->>R: BUS speak
    R->>S: BUS speak
```

## The end of an utterance

The agent reports the end of an utterance with `ovos.utterance.handled` or `ovos.intent.unmatched`. `utterance_ended()` in `tests/conftest.py` looks for one of them with the declared session id. A negative test needs this, because an utterance that never arrived also gives no answer.

---
[← Prev](06-e2e-skill-tests.md) · [Home](index.md) · [Next →](api.md)

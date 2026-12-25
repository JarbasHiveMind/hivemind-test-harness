# Node Roles
<!-- agent-hint
covers: the master node, the satellite node and the relay of the simulator
source: hivescope node.py and topology.py, tests/conftest.py
generated: no
verify: grep -n "add_relay" tests/conftest.py
see: api.md, 01-architecture.md
-->

The tests build each mesh from three roles. The classes are in [hivescope](https://github.com/JarbasHiveMind/hivescope).

## Master node

A `MasterNode` holds the server class of hivemind-core, with test plugins for the agent, the binary data and the network.

| Member | Use |
|---|---|
| `hm_protocol` | The `HiveMindListenerProtocol` under test. Set a callback, for example `escalate_callback` |
| `agent_protocol` | The agent bus and the messages that it got |
| `register_satellite(key)` | Add a client to the database |
| `emit_on_bus(message)` | Act as a skill that emits a message |
| `send_to_all(message)` | Send a frame to each connected client |

## Satellite node

A `SatelliteNode` holds the client protocol of hivemind-bus-client. It opens no WebSocket.

| Member | Use |
|---|---|
| `send(message)` | Send to the master node. A `Message` goes as `BUS`. Without a session, it gets the session of the satellite |
| `internal_bus` | The local `FakeBus` of the device |
| `shim.emitter` | Listen for HiveMind frames by message type |
| `peer` | The peer id of the connection |

## Relay

`add_relay()` makes one node with two sides. The `upstream` side is a satellite of the node above. The `listener` side is a master node for the nodes below. Both sides share one agent bus.

---
[← Prev](api.md) · [Home](index.md)

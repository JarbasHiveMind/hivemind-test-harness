# API Names
<!-- agent-hint
covers: the hivescope names that the tests import, and the methods that tests use most
source: tests/, hivescope topology.py, node.py and recorder.py
generated: no
verify: python3 docs/check_examples.py
see: nodes.md, 03-topologies.md
-->

The harness has no API of its own. Its tests import the simulator from [hivescope](https://github.com/JarbasHiveMind/hivescope), at the version that `pyproject.toml` sets or a later one. The hivescope documentation is the reference for these names.

## Imported names

| Name | Module | Use |
|---|---|---|
| `TopologyBuilder` | `hivescope.topology` | Build and start a mesh |
| `MasterNode` | `hivescope.node` | A server node |
| `SatelliteNode` | `hivescope.node` | A client node |
| `TestAgentProtocol` | `hivescope.plugins.agent` | An agent on a `FakeBus` that records messages |
| `OvoscopeAgentProtocol` | `hivescope.plugins.ovoscope_agent` | An agent with a MiniCroft |
| `InMemoryClientDatabase` | `hivescope.database` | A client database in memory |
| `make_identity` | `hivescope.utils` | A node identity for a test |
| `assert_policy_denied` | `hivescope.assertions` | Check that the server refused a message |
| `assert_session_id_natted` | `hivescope.assertions` | Check the prefix of a session id |
| `assert_session_inbound_preserved` | `hivescope.assertions` | Check that a message keeps its session fields on the agent bus |
| `assert_sessions_isolated` | `hivescope.assertions` | Check that the session ids of one connection stay separate |
| `assert_session_contents_merged_over_baseline` | `hivescope.assertions` | Check that the connection session fills the fields that a message omits |
| `plot_topology_builder` | `hivescope.topology_plot` | Plot a topology |
| `plot_hive_mapper` | `hivescope.topology_plot` | Plot the map of the mesh that a node discovered |
| `plot_topology_and_discovery` | `hivescope.topology_plot` | Plot a topology and that map |

## TopologyBuilder

| Method | Use |
|---|---|
| `add_master(name)` | Add a server node |
| `add_satellite(name, upstream)` | Add a client of a node. Keyword arguments set its rights |
| `add_relay(name, upstream)` | Add a relay. Its `listener` takes the satellites below |
| `start_all()` | Connect all satellites |
| `stop_all()` | Disconnect and clean up |
| `get_master(name)`, `get_satellite(name)`, `get_relay(name)` | Get a node |

The two sides of a relay `R1` are also nodes with the names `R1_sat` and `R1_master`.

## MessageRecorder

Each node has a `recorder`. The directions are `in`, `out` and `bus_inject`.

| Method | Use |
|---|---|
| `wait_for(msg_type, direction, timeout)` | Wait for a record, or `None` |
| `assert_received(msg_type, count, direction)` | Check the number of records |
| `assert_not_received(msg_type, direction)` | Check that no record exists |
| `received(msg_type, direction)` | The matching records |
| `snapshot()` | A copy of all records |
| `clear()` | Remove all records |

---
[← Prev](07-message-routing.md) · [Home](index.md) · [Next →](nodes.md)

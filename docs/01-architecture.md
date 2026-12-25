# Architecture
<!-- agent-hint
covers: the parts of the harness, the simulator that it uses, and the transports
source: tests/conftest.py, tests/_load.py, pyproject.toml, hivemind_test_harness/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: 07-message-routing.md, nodes.md
-->

This page shows the parts of the harness and how the tests connect a client to a server.

## Parts

| Part | Role |
|---|---|
| `tests/` | The test modules |
| `tests/conftest.py` | Topology fixtures and shared helpers |
| `tests/_load.py` | `burst()` and `LoadResult` for the load tests |
| `test/` | Tests of the CI guards |
| `spec_coverage/` | Clause list, `clause` marker and gate |
| `test_helpers/js_e2e_driver.mjs` | Node.js program that drives the HiveMind JavaScript client |
| [hivescope](https://github.com/JarbasHiveMind/hivescope) | The simulator: topology builder, nodes, recorder and agent plugins |

`tests/conftest.py` loads two pytest plugins: `hivescope.pytest_fixtures` and `spec_coverage.plugin`.

## The in-process simulator

Most modules run a mesh inside the pytest process. A master node holds the server class of hivemind-core, `HiveMindListenerProtocol`. A satellite node holds the client protocol of hivemind-bus-client, `HiveMindSlaveProtocol`. Frames pass between them as function calls.

```mermaid
flowchart LR
    S["SatelliteNode<br/>HiveMindSlaveProtocol"] <-->|frames as function calls| M["MasterNode<br/>HiveMindListenerProtocol"]
    M <--> A["Agent protocol<br/>FakeBus or MiniCroft"]
```

The Noise handshake runs in this path. After the handshake, the server encrypts each frame that it sends to a satellite. A frame from a satellite reaches the server as an object, without serialization or encryption. No transport plugin loads, so the path does not cover sockets or WebSocket framing.

## Transports

| Transport | Modules | What it adds |
|---|---|---|
| In-process calls | Most modules | Routing, handshake, access control and sessions |
| WebSocket on localhost (`use_loopback=True`) | `test_hivemind_bus_client_e2e.py`, `test_js_e2e.py`, `test_micropython_e2e.py` | A real client connects to the server class |
| Real Tornado listener (`HiveMindTornadoWebSocket` of hivemind-websocket-protocol) | `test_load_admission.py` | Admission cost on the single IOLoop of the listener |
| `hivemind-core listen` subprocess | `test_protocol_v3_noise.py` | Console scripts, configuration files, stored key pins and close reasons |

---
[Home](index.md) · [Next →](02-protocol-coverage.md)

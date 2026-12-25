[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/JarbasHiveMind/hivemind-test-harness)

# HiveMind Test Harness
<!-- agent-hint
covers: what the suite tests, install from a clone, one test run, links into docs/
source: pyproject.toml, tests/, hivemind_test_harness/__init__.py, .github/workflows/tests.yml
generated: no
verify: python3 docs/check_examples.py
see: docs/index.md
-->

HiveMind Test Harness is the integration test suite of HiveMind. It tests behaviour that crosses more than one repository. Examples are relay topologies, OVOS skills behind hivemind-core, embedded and JavaScript clients, and load on a real listener.

## Install

The harness is not on PyPI. Install it from a clone:

```bash
git clone https://github.com/JarbasHiveMind/hivemind-test-harness
cd hivemind-test-harness
uv venv -p 3.11
uv pip install --python .venv/bin/python --prerelease=allow -e ".[dev]"
```

`--prerelease=allow` is necessary because `pyproject.toml` sets prerelease versions as the minimum for the HiveMind packages.

## Quickstart

Run one test module:

```bash
.venv/bin/python -m pytest tests/test_handshake.py -v
```

The module connects satellites to a master node in one process. It needs no server process and no network port.

## What lives here

| Path | Content |
|---|---|
| `tests/` | The suite: protocol, topology, client, skill and load tests |
| `test/` | Tests of the CI guards |
| `spec_coverage/` | The clause list of the HiveMind specifications and the coverage gate |
| `test_helpers/` | The Node.js driver for the JavaScript client test |
| `hivemind_test_harness/` | A re-export of four hivescope names |

## Dependency: hivescope

The in-process simulator is in [hivescope](https://github.com/JarbasHiveMind/hivescope). It provides `TopologyBuilder`, the node classes, the recorder, pytest fixtures and assertions. A test of one repository belongs in the `tests/e2e/` folder of that repository, and uses hivescope directly. New code imports from `hivescope`, not from `hivemind_test_harness`.

## Documentation

| Page | What you get there |
|---|---|
| [Architecture](docs/01-architecture.md) | The parts of the harness and the transports that the tests use |
| [Protocol coverage](docs/02-protocol-coverage.md) | Specification clauses and the list of test modules |
| [Topologies](docs/03-topologies.md) | The topology fixtures |
| [Write a test](docs/04-writing-tests.md) | Fixtures, helpers and the rules that CI enforces |
| [Run the tests](docs/05-running-tests.md) | Commands, CI jobs, environment variables and other runtimes |
| [Skill tests](docs/06-e2e-skill-tests.md) | Real OVOS skills behind hivemind-core |
| [Message routing](docs/07-message-routing.md) | Where a message goes, and what happens to its context |
| [API names](docs/api.md) | The hivescope names that the tests use |
| [Node roles](docs/nodes.md) | Master node, satellite node and relay |
| [HiveMind testing guide](https://jarbashivemind.github.io/HiveMind-community-docs/developers/testing/) | How to test your own project with hivescope (community docs) |

## License

[Apache-2.0](LICENSE)

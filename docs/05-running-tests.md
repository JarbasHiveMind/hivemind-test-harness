# Run the Tests
<!-- agent-hint
covers: extras, test commands, CI jobs, environment variables and the runtimes that some modules need
source: pyproject.toml, .github/workflows/tests.yml, .github/workflows/nightly-slow.yml, .github/workflows/spec-drift.yml, tests/
generated: no
verify: python3 docs/check_examples.py
see: 02-protocol-coverage.md, 06-e2e-skill-tests.md
-->

This page shows how to run each part of the suite. First, install the harness as the [README](../README.md) shows.

## Extras

| Extra | Content |
|---|---|
| `dev` | pytest and the plugins that the tests import |
| `ovos` | ovos-core, ovos-messagebus, the intent pipelines and the test skills |
| `plot` | matplotlib and networkx, for the plot tests |

## The protocol tests

The `harness-tests` job runs this command:

<!-- command: harness-tests -->
```bash
.venv/bin/python -m pytest tests/ -v --tb=short -m "not slow" \
  --ignore-glob='tests/test_e2e_*.py' \
  --ignore-glob='tests/test_embedded_*.py' \
  --ignore=tests/test_micropython_e2e.py \
  --ignore=tests/test_helloworld_hivemind.py \
  --ignore=tests/test_ovoscope_integration.py \
  --ignore=tests/test_solver_harness.py \
  --ignore=tests/test_js_e2e.py \
  --ignore=tests/test_topology_plots.py \
  --ignore=tests/test_protocol_v3_noise.py
```

## The skill tests

The skill tests need the `ovos` extra and the native FANN library. CI installs the packages `libfann2` and `libfann-dev` with apt.

```bash
uv pip install --python .venv/bin/python --prerelease=allow -e ".[dev,ovos]"
.venv/bin/python -m pytest tests/test_e2e_session.py -v -p no:ovoscope --timeout=300
```

`-p no:ovoscope` disables the pytest plugin of ovoscope, as CI does.

## The protocol v3 test

`tests/test_protocol_v3_noise.py` starts `hivemind-core listen` and `ovos-messagebus` as processes. It finds both commands on `PATH`, so it needs the `ovos` extra:

```bash
PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pytest tests/test_protocol_v3_noise.py -v
```

## The slow tests

Large topologies and load tests have the `slow` mark. Give them a long time limit:

```bash
.venv/bin/python -m pytest tests/test_all_topologies.py tests/test_ping_pong.py \
  tests/test_load_admission.py -m slow --timeout=1800
```

The load tests check that each connection is admitted without errors. They print latency numbers and set no latency limit, because latency depends on the host.

The plot tests in `tests/test_topology_plots.py` need the `plot` extra. They write PNG files to the pytest temporary folder. Use `--basetemp` to keep the files.

## Embedded and JavaScript clients

The MicroPython modules need a clone of [hivemind-micropython-client](https://github.com/JarbasHiveMind/hivemind-micropython-client). Put it beside this repository, or give its path in `HIVEMIND_MICROPYTHON_CLIENT`. Without it, the modules skip.

The JavaScript test needs Node.js, [HiveMind-js](https://github.com/JarbasHiveMind/HiveMind-js) and three Node packages. Node looks for the `@noble` packages in the folders above `hivemind.js`. Thus, clone HiveMind-js into the root of this repository, and install the packages in the same root:

```bash
git clone https://github.com/JarbasHiveMind/HiveMind-js hivemind-js-src
npm install ws @noble/hashes@2.4.0 @noble/ciphers@2.4.0
HIVEMIND_JS_PATH="$PWD/hivemind-js-src/static/js/hivemind.js" \
  .venv/bin/python -m pytest tests/test_js_e2e.py -v
```

For a clone in another place, also run `npm install` in that clone.

## Environment variables

| Variable | Default | Read by | Effect |
|---|---|---|---|
| `HIVEMIND_LOAD_CLIENTS` | 100 | `tests/test_load_admission.py` | Number of connections in the load tests |
| `HIVEMIND_LOAD_HANDSHAKE_CLIENTS` | 15 | `tests/test_load_admission.py` | Number of connections that do a full handshake |
| `HIVEMIND_MICROPYTHON_CLIENT` | beside the repository | `tests/test_micropython_e2e.py` | Path of the MicroPython client. The three `tests/test_embedded_*.py` modules read it too |
| `HIVEMIND_JS_PATH` | beside the repository | `test_helpers/js_e2e_driver.mjs` | Path of `hivemind.js` |
| `CI` | unset | `tests/conftest.py` | A skill that is not ready fails the test. In `tests/test_protocol_v3_noise.py`, a missing console script fails the test |
| `HARNESS_ALLOW_SKILL_SKIP` | unset | `tests/conftest.py` | With `1`, a skill that is not ready skips under CI too |

hivescope loads a pytest plugin that points the XDG folders at a temporary folder for each session. Set `HIVESCOPE_NO_XDG_ISOLATION=1` to stop this.

## CI jobs

| Job | Workflow | What it runs |
|---|---|---|
| `harness-tests` | `tests.yml` | The protocol tests, on two Python versions |
| `ovos-e2e` | `tests.yml` | The skill tests in six shards |
| `embedded-tests` | `tests.yml` | `test_embedded_interop.py` and `test_embedded_comprehensive.py` |
| `micropython-e2e` | `tests.yml` | The MicroPython end-to-end modules. A failure does not fail the workflow |
| `js-e2e` | `tests.yml` | The JavaScript client test |
| `spec-coverage-lint` | `tests.yml` | The clause marks, the status file, the clause list and `test/` |
| `spec-coverage` | `tests.yml` | A check that each marked test ran and did not fail |
| `slow-tests` | `nightly-slow.yml` | The tests with the `slow` mark, each night |
| `spec-elsewhere` | `nightly-slow.yml` | A check that the tests in other repositories exist |
| `spec-drift` | `spec-drift.yml` | A comparison with the specifications, each week |

`tests.yml` runs on pushes and pull requests to `master`, `dev` and `main`.

A fourth workflow, `docs-mirror.yml`, starts when a push to `dev` changes `docs/api.md` or `docs/nodes.md`. It opens a draft pull request with a copy of both files in hivescope. It needs the `HIVEMIND_PAT` secret, and without the secret it skips the copy.

---
[← Prev](04-writing-tests.md) · [Home](index.md) · [Next →](06-e2e-skill-tests.md)

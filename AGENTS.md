# AGENTS.md: hivemind-test-harness

Integration tests for HiveMind behaviour that crosses repository boundaries. The in-process simulator is [hivescope](https://github.com/JarbasHiveMind/hivescope), a dependency. A test of one repository belongs in the `tests/e2e/` folder of that repository. Read [docs/index.md](docs/index.md).

## Map

| Path | Content |
|---|---|
| `tests/conftest.py` | Topology fixtures, skill ids and helpers |
| `tests/test_*.py` | The suite. [docs/02-protocol-coverage.md](docs/02-protocol-coverage.md) lists each module |
| `tests/_load.py` | Helpers of the load tests |
| `test/` | Tests of the CI guards |
| `spec_coverage/` | Clause list, status file, pytest plugin and gate |
| `test_helpers/js_e2e_driver.mjs` | Node.js driver of the JavaScript client test |
| `hivemind_test_harness/__init__.py` | Re-export of four hivescope names |
| `docs/check_examples.py` | Compares the docs with the sources |

## Commands

The setup and the protocol tests, as the `harness-tests` job in `.github/workflows/tests.yml` runs them:

```bash
uv venv
uv pip install --python .venv/bin/python --prerelease=allow -e ".[dev]"
.venv/bin/python -m pytest tests/ -v --tb=short -m "not slow" \
  --ignore-glob='tests/test_e2e_*.py' --ignore-glob='tests/test_embedded_*.py' \
  --ignore=tests/test_micropython_e2e.py --ignore=tests/test_helloworld_hivemind.py \
  --ignore=tests/test_ovoscope_integration.py --ignore=tests/test_solver_harness.py \
  --ignore=tests/test_js_e2e.py --ignore=tests/test_topology_plots.py \
  --ignore=tests/test_protocol_v3_noise.py
```

The guards and the clause checks, as the `spec-coverage-lint` job of the same file runs them:

```bash
python3 spec_coverage/gate.py --gaps
python3 spec_coverage/extract.py <clone of architecture> --check
.venv/bin/python -m pytest test/ -v --tb=short
```

`ovos-e2e` in `tests.yml` runs each skill module with `-p no:ovoscope --timeout=300` and the `ovos` extra. `nightly-slow.yml` runs `-m slow --timeout=1800`. `spec-drift.yml` runs `extract.py <clone> origin/dev --check`.

The docs check needs only the Python standard library:

```bash
python3 docs/check_examples.py
```

## Rules that a test or a workflow enforces

- Put each `tests/test_e2e_*.py` module in exactly one shard of `ovos-e2e`. `test/test_e2e_sharding.py` fails otherwise.
- Register each new marker in `pyproject.toml`. pytest runs with `--strict-markers`.
- A test that proves a specification clause has `@pytest.mark.clause("<id>")`. A clause without such a test has a line in `spec_coverage/status.tsv`. A clause with both, or with none, fails the gate.
- An `xfail` on a marked test needs `strict=True` and `reason="<repo>#<n>: ..."`.
- A marked test must run and pass in a CI job. Pull request jobs deselect `slow` tests, so do not mark a `slow` test.
- Do not edit `spec_coverage/clauses.tsv` by hand. `extract.py` writes it, and CI compares it with the commit in its first line.
- Under CI, a skill that is not ready fails the test. `skill_not_ready()` does this.

## Conventions

- `pyproject.toml` sets minimum versions, and comments give the reasons. Some dependencies have no version. The one maximum is `scikit-learn<1.7`. There is no lockfile, so that CI tests the latest prereleases.
- Most tests use in-process calls, which load no transport plugin. Say which transport a test uses. See [docs/01-architecture.md](docs/01-architecture.md).
- The load tests print latency numbers and assert no time limit, because the numbers depend on the host.
- The `tornado_hub` fixture skips when `hivemind-websocket-protocol` is not installed.
- `docs-mirror.yml` reads `docs/api.md` and `docs/nodes.md` by name to propose a copy to hivescope. Keep those file names. Without the `HIVEMIND_PAT` secret, the workflow skips the copy.

# HiveMind Test Harness
<!-- agent-hint
covers: the reading order of the docs pages
source: tests/, spec_coverage/, .github/workflows/
generated: no
verify: python3 docs/check_examples.py
see: ../README.md
-->

The harness tests HiveMind behaviour that crosses repository boundaries. To install it, read the [README](../README.md).

| Page | What you get there |
|---|---|
| [1. Architecture](01-architecture.md) | The parts of the harness and the transports that the tests use |
| [2. Protocol coverage](02-protocol-coverage.md) | Specification clauses and the list of test modules |
| [3. Topologies](03-topologies.md) | The topology fixtures |
| [4. Write a test](04-writing-tests.md) | Fixtures, helpers and the rules that CI enforces |
| [5. Run the tests](05-running-tests.md) | Commands, CI jobs, environment variables and other runtimes |
| [6. Skill tests](06-e2e-skill-tests.md) | Real OVOS skills behind hivemind-core |
| [7. Message routing](07-message-routing.md) | Where a message goes, and what happens to its context |
| [8. API names](api.md) | The hivescope names that the tests use |
| [9. Node roles](nodes.md) | Master node, satellite node and relay |

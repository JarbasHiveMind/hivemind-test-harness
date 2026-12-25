#!/usr/bin/env python3
"""Compare the tables and code blocks of the docs with the sources.

Reads the files of the repository as text and as syntax trees. Imports nothing
from the repository. Exits 1 on a difference.
"""
import ast
import fnmatch
import random
import re
import sys
import textwrap
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors = []
counts = {}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def check(what, ok, message):
    counts[what] = counts.get(what, 0) + 1
    if not ok:
        errors.append(f"{what}: {message}")


def rows(page, first_header):
    """Cells of each row of the table whose first header cell is ``first_header``."""
    lines = iter(read(page).splitlines())
    for line in lines:
        if line.startswith(f"| {first_header} |"):
            next(lines)
            found = []
            for row in lines:
                if not row.startswith("|"):
                    break
                found.append([c.strip().replace("`", "") for c in row.strip("|").split("|")])
            return found
    check("table", False, f"{page}: no table that starts with {first_header!r}")
    return []


def jobs_of(workflow):
    """{job name: text of the job}"""
    body = read(f".github/workflows/{workflow}").split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([\w-]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def ignored(job):
    return re.findall(r"--ignore(?:-glob)?='?([^'\s\\]+)", job)


def slow_marks(path):
    """(number of test functions, number of them marked slow)"""
    total = slow = 0

    def marked(node):
        return any("mark.slow" in ast.unparse(d) for d in node.decorator_list)

    def visit(node, inherited):
        nonlocal total, slow
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, inherited or marked(child))
            elif isinstance(child, ast.FunctionDef) and child.name.startswith("test_"):
                total += 1
                slow += inherited or marked(child)

    visit(ast.parse(read(path)), False)
    return total, slow


# 1. The module table: every test module, and the CI jobs that run it
modules = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("test_*.py"))
tests_yml = jobs_of("tests.yml")
nightly = jobs_of("nightly-slow.yml")["slow-tests"]
expected = {}
for module in modules:
    total, slow = slow_marks(module)
    jobs = []
    if total > slow:
        if not any(fnmatch.fnmatch(module, g) for g in ignored(tests_yml["harness-tests"])):
            jobs.append("harness-tests")
        for shard, files in re.findall(r"^\s+(\d)\) FILES=\"([^\"]+)\"", tests_yml["ovos-e2e"], re.M):
            if module in files.split():
                jobs.append(f"ovos-e2e ({shard})")
    jobs += [j for j in ("embedded-tests", "micropython-e2e", "js-e2e")
             if module in tests_yml[j].split()]
    if slow and not any(fnmatch.fnmatch(module, g) for g in ignored(nightly)):
        jobs.append("slow-tests")
    expected[Path(module).name] = ", ".join(jobs)

listed = {row[0]: row[1] for row in rows("docs/02-protocol-coverage.md", "Module")}
for name in sorted(expected.keys() | listed.keys()):
    check("module", listed.get(name) == expected.get(name),
          f"{name}: the page says {listed.get(name)!r}, the sources say {expected.get(name)!r}")

# 2. The message type table: each named module uses the type
for kind, names in rows("docs/02-protocol-coverage.md", "Type"):
    for name in names.split(", "):
        source = read(f"tests/{name}")
        used = f"HiveMessageType.{kind}" in source or (kind == "SHARED_BUS" and "shared_bus" in source)
        check("type", used, f"{name} does not use {kind}")

# 3. The topology table: the fixtures, their ids and the seeded counts
conftest = read("tests/conftest.py")
functions = {n.name: n for n in ast.parse(conftest).body
             if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
fixtures = {name: re.match(r"(T\w+)", ast.get_docstring(node)).group(1)
            for name, node in functions.items() if name.endswith("_topology")}
listed = {row[0]: row[1] for row in rows("docs/03-topologies.md", "Fixture")}
for name in sorted(fixtures.keys() | listed.keys()):
    check("fixture", listed.get(name) == fixtures.get(name),
          f"{name}: page {listed.get(name)!r}, conftest {fixtures.get(name)!r}")

seed = int(re.search(r"_HUGE_HIVE_SEED = (\d+)", conftest).group(1))
low, high, relays = map(int, re.search(
    r"_rng\.randint\((\d+), (\d+)\) for _ in range\((\d+)\)", conftest).groups())
rng = random.Random(seed)
leaves = sum(rng.randint(low, high) for _ in range(relays))
check("huge", f"{relays} relays and {leaves} satellites" in read("docs/03-topologies.md"),
      f"03-topologies.md must say {relays} relays and {leaves} satellites")

# 4. Helpers
for row in rows("docs/04-writing-tests.md", "Helper"):
    name = row[0].split("(")[0]
    check("helper", name in functions, f"{name} is not in tests/conftest.py")

voice = ast.literal_eval(next(
    n.value for n in ast.parse(conftest).body
    if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "VOICE_TYPES"))
for kind in voice:
    check("voice type", f"`{kind}`" in read("docs/04-writing-tests.md"), f"{kind} is missing")

# 5. Environment variables: the named file reads each one
for row in rows("docs/05-running-tests.md", "Variable"):
    name, default, source = row[:3]
    text = read(source)
    check("variable", name in text, f"{source} does not name {name}")
    if default.isdigit():
        check("default", f'"{name}", "{default}"' in text, f"{name}: the default is not {default}")

# 6. CI jobs and extras
listed = {row[0] for row in rows("docs/05-running-tests.md", "Job")}
actual = set(tests_yml) | set(jobs_of("nightly-slow.yml")) | set(jobs_of("spec-drift.yml"))
check("job", listed == actual, f"jobs differ: {sorted(listed ^ actual)}")
extras = tomllib.loads(read("pyproject.toml"))["project"]["optional-dependencies"]
listed = {row[0] for row in rows("docs/05-running-tests.md", "Extra")}
check("extra", listed == set(extras), f"extras differ: {sorted(listed ^ set(extras))}")

# 7. Skill ids: value, the ovos extra, and the modules that use each one
constants = dict(re.findall(r'^(SKILL_\w+) = "([^"]+)"', conftest, re.M))
installed = {re.split(r"[><=\[]", d)[0] for d in extras["ovos"]}
listed = {}
for name, skill_id, extra, used_by in rows("docs/06-e2e-skill-tests.md", "Constant"):
    listed[name] = skill_id
    package = skill_id.split(".")[0].replace("skill-ovos-", "ovos-skill-")
    check("skill extra", extra == ("yes" if package in installed else "no"),
          f"{name}: the ovos extra column is wrong")
    users = sorted(Path(m).name for m in modules
                   if re.search(rf"\b{name}\b", read(m)))
    check("skill modules", used_by == (", ".join(users) or "none"), f"{name}: modules are {users}")
for name in sorted(constants.keys() | listed.keys()):
    check("skill id", listed.get(name) == constants.get(name),
          f"{name}: page {listed.get(name)!r}, conftest {constants.get(name)!r}")

# 8. Code blocks that quote a test, and paths that the pages name
pages = [ROOT / "README.md", ROOT / "AGENTS.md", *sorted((ROOT / "docs").glob("*.md"))]
for page in pages:
    text = page.read_text(encoding="utf-8")
    for source, block in re.findall(r"<!-- excerpt: (\S+) -->\n```python\n(.*?)```", text, re.S):
        quoted = textwrap.dedent(block).strip().splitlines()
        lines = read(source).splitlines()
        found = any(textwrap.dedent("\n".join(lines[i:i + len(quoted)])).strip().splitlines() == quoted
                    for i in range(len(lines)))
        check("excerpt", found, f"{page.name}: a block is not in {source}")
    for path in re.findall(r"\b((?:tests|test|spec_coverage|test_helpers)/[\w./-]+\.(?:py|tsv|mjs))", text):
        check("path", (ROOT / path).exists() or "tests/e2e/" in path, f"{page.name}: no file {path}")
    for name in re.findall(r"\b(test_\w+\.py)\b", text):
        check("module name", (ROOT / "tests" / name).exists() or (ROOT / "test" / name).exists(),
              f"{page.name}: no module {name}")

# 9. The imported names: a test imports each one, and no hivescope name is missing
imports = set()
for module in (ROOT / "tests").glob("*.py"):
    for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            imports.update((node.module, alias.name) for alias in node.names)
listed = set()
for name, module, _use in rows("docs/api.md", "Name"):
    listed.add(name)
    check("import", (module, name) in imports, f"no test imports {name} from {module}")
for name in sorted({n for m, n in imports if (m or "").split(".")[0] == "hivescope"}):
    check("listed import", name in listed, f"docs/api.md does not list {name}")

# 10. The harness-tests command on the run page ignores what the workflow ignores
command = re.search(r"<!-- command: harness-tests -->\n```bash\n(.*?)```",
                    read("docs/05-running-tests.md"), re.S)
check("command", command is not None and ignored(command.group(1)) == ignored(tests_yml["harness-tests"]),
      "the harness-tests command differs from tests.yml")

print("compared: " + ", ".join(f"{what} {number}" for what, number in counts.items()))
for error in errors:
    print(f"ERROR {error}", file=sys.stderr)
print(f"differences: {len(errors)}")
sys.exit(1 if errors else 0)

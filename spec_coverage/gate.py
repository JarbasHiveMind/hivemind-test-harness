#!/usr/bin/env python3
"""Check that each spec clause has a test that ran, or a line in status.tsv.

    python spec_coverage/gate.py                 check the marks and the status file
    python spec_coverage/gate.py RESULTS_DIR     check also that each marked test ran
    python spec_coverage/gate.py --elsewhere     check also the tests in other repositories

RESULTS_DIR holds the ``--clause-results`` files of all CI jobs. A marked test
needs one job where it passed, or failed as its strict xfail says. The expected
tests come from the source files and not from the results, so a test that no job
collected is an error too. Prints the coverage table in Markdown.
"""
import argparse
import ast
import functools
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
TESTS = HERE.parent / "tests"
STATUSES = ("gap", "untestable", "elsewhere")
RAN = ("passed", "xfailed")
ISSUE = re.compile(r"[\w.-]+#\d+")
ELSEWHERE = re.compile(r"[\w.-]+/[\w.-]+( \S+\.\w+::\S+)+")


@functools.cache
def read_clauses():
    """{clause id: level}"""
    lines = (HERE / "clauses.tsv").read_text().splitlines()[3:]
    return {line.split("\t")[0]: line.split("\t")[1] for line in lines}


def read_status(path, clauses, errors):
    """{clause id: status} and the (repository, file, test) of other repositories"""
    status, elsewhere = {}, set()
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        clause, kind, note = (line.split("\t") + ["", ""])[:3]
        where = f"{path.name}:{number}: {clause}"
        if clause not in clauses:
            errors.append(f"{where}: no such clause. Its text changed or it is gone: "
                          "read clauses.tsv and review the line")
        elif clause in status:
            errors.append(f"{where}: a second line for this clause")
        elif kind not in STATUSES:
            errors.append(f"{where}: the status {kind!r} is not one of {', '.join(STATUSES)}")
        elif kind == "untestable" and not note:
            errors.append(f"{where}: untestable needs a reason")
        elif kind == "elsewhere" and not ELSEWHERE.fullmatch(note):
            errors.append(f"{where}: elsewhere needs <owner>/<repo> <file>::<test>")
        else:
            status[clause] = kind
            if kind == "elsewhere":
                repo, *tests = note.split()
                elsewhere.update((repo, *test.split("::", 1)) for test in tests)
    return status, elsewhere


def check_elsewhere(tests, errors):
    """The test still exists on dev. This cannot tell whether its CI runs it."""
    for repo, file, test in sorted(tests):
        url = f"https://raw.githubusercontent.com/{repo}/dev/{file}"
        try:
            with urllib.request.urlopen(url, timeout=30) as answer:
                source = answer.read().decode()
        except OSError as error:
            errors.append(f"status.tsv: {url}: {error}")
            continue
        for name in test.split("::"):
            if not re.search(rf"\b(def|class) {re.escape(name)}\b", source):
                errors.append(f"status.tsv: {repo} has no {file}::{test} on dev")


def is_mark(node):
    return isinstance(node, ast.Call) and ast.unparse(node.func) == "pytest.mark.clause"


def read_marks(tests, clauses, errors):
    """{test: its clauses} from the source of the tests."""
    marks = defaultdict(set)

    def visit(node, file, path, inherited):
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            ids = set(inherited)
            for mark in filter(is_mark, child.decorator_list):
                placed.add(mark)
                ids |= {arg.value for arg in mark.args if isinstance(arg, ast.Constant)}
            name = f"{path}::{child.name}"
            if isinstance(child, ast.ClassDef):
                visit(child, file, name, ids)
            elif ids and child.name.startswith("test"):
                if name in marks:
                    errors.append(f"{name}: a second test with this name, so the first never runs")
                marks[name] |= ids

    for file in sorted(tests.rglob("test_*.py")):
        tree, placed = ast.parse(file.read_text()), set()
        name = file.relative_to(tests.parent).as_posix()
        visit(tree, file, name, ())
        for node in ast.walk(tree):
            if is_mark(node) and node not in placed:
                errors.append(f"{name}:{node.lineno}: put the clause mark on a test "
                              "function or a test class")
    for test, ids in marks.items():
        for clause in sorted(ids - clauses.keys()):
            errors.append(f"{test}: no such clause: {clause}. Its text changed or it is gone: "
                          "read clauses.tsv and review the test")
    return marks


def read_results(folder):
    """{test: {node id: [(outcome, reason), ...]}} of all jobs."""
    results = defaultdict(lambda: defaultdict(list))
    files = sorted(folder.rglob("*.tsv"))
    for file in files:
        for line in file.read_text().splitlines():
            nodeid, outcome, reason = line.split("\t")
            results[nodeid.split("[")[0]][nodeid].append((outcome, reason))
    print(f"{len(files)} result files: {', '.join(f.stem for f in files)}", file=sys.stderr)
    return results


def check_runs(marks, results, errors):
    """Return {test: issue or ""} for each marked test that ran."""
    ran = {}
    for test in marks:
        if test not in results:
            errors.append(f"{test}: has a clause mark, and no job ran it")
            continue
        bad, issue = [], ""
        for nodeid, outcomes in results[test].items():
            kinds = [outcome for outcome, _ in outcomes]
            if "failed" in kinds or not set(kinds) & set(RAN):
                bad.append(f"{nodeid}: has a clause mark, and its outcome is "
                           f"{', '.join(sorted(set(kinds)))}")
            issue = next((ISSUE.search(why)[0] for kind, why in outcomes
                          if kind == "xfailed"), issue)
        errors.extend(bad)
        if not bad:
            ran[test] = issue
    errors.extend(f"{test}: is in the results, and the source has no clause mark for it"
                  for test in results.keys() - marks.keys())
    return ran


def table(clauses, state):
    columns = ("covered", "xfail", *STATUSES)
    counts = defaultdict(Counter)
    for clause, level in clauses.items():
        level = level.split()[0]
        for spec in (clause.split("/")[0], "All"):
            counts[spec, level][state.get(clause, "gap")] += 1
    rows = sorted(counts, key=lambda key: (key[0] == "All", key))
    yield "| Spec | Level | Clauses | " + " | ".join(c.capitalize() for c in columns) + " |"
    yield "| :--- | :--- |" + " ---: |" * (len(columns) + 1)
    for key in rows:
        cells = [counts[key].total(), *(counts[key][c] for c in columns)]
        yield f"| {key[0]} | {key[1]} | " + " | ".join(map(str, cells)) + " |"


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("results", nargs="?", type=Path)
    parser.add_argument("--status", type=Path, default=HERE / "status.tsv")
    parser.add_argument("--tests", type=Path, default=TESTS)
    parser.add_argument("--elsewhere", action="store_true",
                        help="look up the tests in other repositories on GitHub")
    parser.add_argument("--gaps", action="store_true", help="list the open MUST clauses")
    args = parser.parse_args(argv)

    errors, clauses = [], read_clauses()
    status, elsewhere = read_status(args.status, clauses, errors)
    if args.elsewhere:
        check_elsewhere(elsewhere, errors)
    marks = read_marks(args.tests, clauses, errors)
    issues = dict.fromkeys(marks, "")
    if args.results:
        issues = check_runs(marks, read_results(args.results), errors)

    tests = defaultdict(list)
    for test, issue in issues.items():
        for clause in marks[test]:
            tests[clause].append(issue)
    marked = set().union(*marks.values())
    state = dict(status)
    for clause in clauses:
        if clause in marked and clause in status:
            errors.append(f"status.tsv: {clause}: a test has this clause: remove the line")
        elif clause in tests:
            state[clause] = "xfail" if any(tests[clause]) else "covered"
        elif clause not in status and clause not in marked:
            errors.append(f"{clause}: no test and no line in status.tsv")

    print("\n".join(table(clauses, state)))
    known = sorted((clause, issue) for clause in tests for issue in set(tests[clause]) if issue)
    if known:
        print("\nKnown failures: " + ", ".join(f"`{c}` ({issue})" for c, issue in known) + ".")
    if args.gaps:
        print("\nMUST clauses with no test:\n")
        print("\n".join(f"- `{c}`" for c, level in clauses.items()
                        if level.startswith("MUST") and state.get(c, "gap") == "gap"))
    for error in errors:
        print(f"ERROR {error}", file=sys.stderr)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

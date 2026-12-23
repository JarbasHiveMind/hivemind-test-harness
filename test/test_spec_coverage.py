"""The spec coverage gate turns red for each way in which a clause can lose its test."""
import shutil

import pytest

from spec_coverage import gate

PSK = "CRYPTO-1/3.4/1a78"
SOURCE = f'''
import pytest

@pytest.mark.clause("{PSK}")
@pytest.mark.parametrize("n", [1, 2])
def test_psk(n):
    pass
'''


@pytest.fixture
def run(tmp_path, capsys):
    """Run the gate on one marked test and a gap line for every other clause."""
    def run(source=SOURCE, status=None, results=None, clause=PSK):
        tests, jobs = tmp_path / "tests", tmp_path / "jobs"
        for folder in (tests, jobs):
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir()
        (tests / "test_it.py").write_text(source)
        lines = {c: "gap" for c in gate.read_clauses() if c != clause}
        lines.update(status or {})
        path = tmp_path / "status.tsv"
        path.write_text("".join(f"{c}\t{line}\n" for c, line in lines.items() if line))
        argv = ["--tests", str(tests), "--status", str(path)]
        if results is not None:
            for job, rows in results.items():
                (jobs / f"{job}.tsv").write_text(
                    "".join(f"tests/test_it.py::{row}\n" for row in rows))
            argv.append(str(jobs))
        with pytest.raises(SystemExit) as stop:
            gate.main(argv)
        out, err = capsys.readouterr()
        return stop.value.code, out, err
    return run


def test_every_clause_has_a_test_that_ran_or_a_line(run):
    code, out, err = run(results={"a": ["test_psk[1]\tpassed\t", "test_psk[2]\tpassed\t"]})
    assert "ERROR" not in err
    assert code == 0
    assert "| CRYPTO-1 | MUST | 56 | 1 | 0 | 55 | 0 | 0 |" in out


def test_a_clause_with_no_test_and_no_line_is_red(run):
    code, _, err = run(source="def test_psk():\n    pass\n")
    assert code == 1
    assert f"ERROR {PSK}: no test and no line in status.tsv" in err


def test_a_stale_line_is_red(run):
    code, _, err = run(status={PSK: "gap"})
    assert code == 1
    assert f"{PSK}: a test has this clause: remove the line" in err


@pytest.mark.parametrize("where", ["mark", "status"])
def test_a_changed_clause_is_red(run, where):
    old = "CRYPTO-1/3.4/0000"
    code, _, err = (run(source=SOURCE.replace(PSK, old)) if where == "mark" else
                    run(status={old: "gap"}))
    assert code == 1
    assert "Its text changed or it is gone" in err


@pytest.mark.parametrize("line, message", [
    ("todo", "is not one of gap, untestable, elsewhere"),
    ("untestable", "untestable needs a reason"),
    ("elsewhere\tHiveMind-core", "elsewhere needs"),
])
def test_a_bad_status_line_is_red(run, line, message):
    code, _, err = run(status={"CRYPTO-1/3.4/693a": line})
    assert code == 1
    assert message in err


def test_a_marked_test_that_no_job_ran_is_red(run):
    code, _, err = run(results={"a": []})
    assert code == 1
    assert "test_psk: has a clause mark, and no job ran it" in err


def test_a_marked_test_skipped_in_every_job_is_red(run):
    rows = ["test_psk[1]\tpassed\t", "test_psk[2]\tskipped\t"]
    code, _, err = run(results={"a": rows, "b": rows})
    assert code == 1
    assert "test_psk[2]: has a clause mark, and its outcome is skipped" in err


def test_one_job_that_runs_the_test_is_enough(run):
    code, _, _ = run(results={"a": ["test_psk[1]\tskipped\t", "test_psk[2]\tpassed\t"],
                              "b": ["test_psk[1]\tpassed\t"]})
    assert code == 0


def test_a_failure_in_one_job_is_red(run):
    code, _, err = run(results={"a": ["test_psk[1]\tpassed\t"], "b": ["test_psk[1]\tfailed\t"]})
    assert code == 1
    assert "its outcome is failed, passed" in err


def test_a_known_failure_shows_its_issue(run):
    code, out, _ = run(results={"a": ["test_psk[1]\txfailed\tHiveMind-core#18: no limit"]})
    assert code == 0
    assert f"Known failures: `{PSK}` (HiveMind-core#18)." in out


def test_a_mark_outside_a_decorator_is_red(run):
    code, _, err = run(source=f'import pytest\npytestmark = pytest.mark.clause("{PSK}")\n')
    assert code == 1
    assert "put the clause mark on a test function or a test class" in err


def test_two_marked_tests_with_one_name_are_red(run):
    second = SOURCE.replace("import pytest\n", "")
    code, _, err = run(source=SOURCE + second,
                       results={"a": ["test_psk[1]\tpassed\t", "test_psk[2]\tpassed\t"]})
    assert code == 1
    assert "test_psk: a second test with this name, so the first never runs" in err


def test_a_case_that_every_job_deselects_is_red(run):
    rows = ["test_psk[1]\tpassed\t", "test_psk[2]\tdeselected\t"]
    code, _, err = run(results={"a": rows, "b": rows})
    assert code == 1
    assert "test_psk[2]: has a clause mark, and its outcome is deselected" in err
    code, _, _ = run(results={"a": rows, "b": ["test_psk[2]\tpassed\t"]})
    assert code == 0


def test_the_repository_itself_is_consistent(capsys):
    with pytest.raises(SystemExit) as stop:
        gate.main([])
    assert stop.value.code == 0, capsys.readouterr().err


@pytest.fixture
def outcomes(pytester):
    """The outcomes that the plugin writes for a marked test with this body."""
    def outcomes(source, *args):
        pytester.makepyfile(source)
        result = pytester.runpytest_subprocess(
            "-p", "spec_coverage.plugin", "--clause-results=out/r.tsv", "-p", "no:cacheprovider", *args)
        rows = pytester.path / "out" / "r.tsv"
        return result, ([line.split("\t")[1:] for line in rows.read_text().splitlines()]
                        if rows.exists() else [])
    return outcomes


@pytest.fixture(autouse=True)
def importable(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(gate.HERE.parent))
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)


@pytest.mark.parametrize("decorators, body, expected", [
    ("", "pass", ["passed", ""]),
    ("", "assert 0", ["failed", ""]),
    ("", "pytest.skip('no dep')", ["skipped", ""]),
    ("@pytest.mark.skip", "pass", ["skipped", ""]),
    ("", "pytest.xfail('x#1')", ["skipped", ""]),
    ("@pytest.mark.xfail(strict=True, reason='x#1: broken')", "assert 0", ["xfailed", "x#1: broken"]),
    ("@pytest.mark.xfail(strict=True, reason='x#1: broken')", "pass", ["failed", ""]),
    ("@pytest.mark.xfail(strict=True, run=False, reason='x#1')", "assert 0", ["skipped", ""]),
    ("", "request.applymarker(pytest.mark.xfail(reason='x#1')); assert 0", ["skipped", ""]),
    ("", "request.applymarker(pytest.mark.xfail(reason='broken')); assert 0", ["skipped", ""]),
])
def test_only_a_test_body_that_ran_counts(outcomes, decorators, body, expected):
    _, rows = outcomes(f'''
import pytest

{decorators}
@pytest.mark.clause("{PSK}")
def test_it(request):
    {body}
''')
    assert rows == [expected]


def test_a_deselected_case_is_in_the_results(outcomes):
    _, rows = outcomes(f'''
import pytest

@pytest.mark.clause("{PSK}")
@pytest.mark.parametrize("n", [1, pytest.param(2, marks=pytest.mark.slow)])
def test_it(n):
    pass
''', "-m", "not slow")
    assert sorted(rows) == [["deselected", ""], ["passed", ""]]


@pytest.mark.parametrize("body, expected", [
    ("pass", "passed"),
    ("self.skipTest('no dep')", "skipped"),
    ("self.assertEqual(n, 1)", "failed"),
])
def test_a_subtest_that_did_not_pass_counts(outcomes, body, expected):
    _, rows = outcomes(f'''
import unittest
import pytest

class TestIt(unittest.TestCase):
    @pytest.mark.clause("{PSK}")
    def test_it(self):
        for n in (1, 2):
            with self.subTest(n=n):
                {body}
''')
    assert rows == [[expected, ""]]


@pytest.mark.parametrize("decorators, message", [
    ('@pytest.mark.clause("CRYPTO-1/3.4/0000")', "no such clause: CRYPTO-1/3.4/0000"),
    ("@pytest.mark.clause()", "the mark is empty"),
    (f'@pytest.mark.xfail(reason="x#1")\n@pytest.mark.clause("{PSK}")', "needs strict=True"),
    (f'@pytest.mark.xfail(strict=True, reason="broken")\n@pytest.mark.clause("{PSK}")',
     "needs strict=True"),
])
def test_a_bad_mark_stops_the_collection(outcomes, decorators, message):
    result, _ = outcomes(f"import pytest\n\n{decorators}\ndef test_it():\n    pass\n")
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert message in result.stderr.str() + result.stdout.str()

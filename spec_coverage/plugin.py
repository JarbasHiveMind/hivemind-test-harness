"""Pytest plugin: the ``clause`` marker and the results file that gate.py reads.

    @pytest.mark.clause("CRYPTO-1/3.4/1a78")

An id that is not in clauses.tsv stops the collection. ``--clause-results PATH``
writes one row for each marked test: node id, outcome, xfail reason.
"""
from pathlib import Path

import pytest

from spec_coverage.gate import ISSUE, read_clauses


def pytest_addoption(parser):
    parser.addoption("--clause-results", metavar="PATH",
                     help="write the outcome of each test with a clause mark to PATH")


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "clause(id, ...): the test proves these clauses of spec_coverage/clauses.tsv")
    if config.getoption("--clause-results"):
        config.pluginmanager.register(Results(config), "clause-results")


def pytest_itemcollected(item):
    marks = list(item.iter_markers("clause"))
    if not marks:
        return
    for mark in marks:
        unknown = [c for c in mark.args if c not in read_clauses()]
        if unknown or not mark.args or mark.kwargs:
            raise pytest.UsageError(
                f"{item.nodeid}: no such clause: {', '.join(unknown) or 'the mark is empty'}. "
                "Its text changed, or the id is wrong: read spec_coverage/clauses.tsv "
                "and review the test.")
    for mark in item.iter_markers("xfail"):
        if not (mark.kwargs.get("strict") and ISSUE.search(mark.kwargs.get("reason", ""))):
            raise pytest.UsageError(
                f"{item.nodeid}: the xfail of a test with a clause mark needs strict=True "
                'and reason="<repo>#<n>: ..."')


class Results:
    """Record each marked test. Only its call phase can prove a clause."""

    def __init__(self, config):
        self.path = Path(config.getoption("--clause-results"))
        self.rows = {}

    def pytest_collection_finish(self, session):
        for item in session.items:
            if item.get_closest_marker("clause"):
                self.rows[item.nodeid] = ("not run", "")

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, call):
        outcome = yield
        # pytest.xfail() stops the test before its assertions.
        outcome.get_result().called_xfail = (
            call.excinfo is not None and call.excinfo.errisinstance(pytest.xfail.Exception))

    def pytest_runtest_logreport(self, report):
        if report.nodeid not in self.rows:
            return
        reason = getattr(report, "wasxfail", None)
        if report.failed:
            self.rows[report.nodeid] = ("failed", "")
        elif report.skipped and (reason is None or report.when != "call"
                                 or report.called_xfail):
            self.rows[report.nodeid] = ("skipped", "")
        elif report.when == "call":
            self.rows[report.nodeid] = (("passed", "") if reason is None else
                                        ("xfailed" if report.skipped else "xpassed", reason))

    def pytest_sessionfinish(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("".join(
            "\t".join([nodeid, outcome, " ".join(reason.split())]) + "\n"
            for nodeid, (outcome, reason) in self.rows.items()))

import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from issuepilot.api import create_app
from issuepilot.investigation_graph import InvestigationService
from issuepilot.investigation_store import InvestigationStore
from issuepilot.retrieval import HybridRetriever
from issuepilot.trace import InMemoryTraceStore
from issuepilot.workflow import DiagnosisWorkflow


class NoNetwork:
    names = ("must_not_call",)

    async def execute(self, *args):
        raise AssertionError("a replay must not use live tools")


@pytest.mark.asyncio
async def test_offline_api_runs_an_archived_failure_and_keeps_approval_and_audit(tmp_path: Path):
    async with AsyncSqliteSaver.from_conn_string(":memory:") as saver:
        service = InvestigationService(saver, InvestigationStore(tmp_path / "db"), NoNetwork())
        app = create_app(DiagnosisWorkflow(HybridRetriever([]), InMemoryTraceStore()), service)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as http:
            menu = await http.get("/api/replays")
            assert menu.status_code == 200
            assert {row["language"] for row in menu.json()} == {"Python", "Rust", "TypeScript"}
            assert "fix_url" not in menu.text
            assert (await http.post("/api/replays/unknown")).status_code == 404
            run = await http.post("/api/replays/syn-tests")
            assert run.status_code == 201
            result = run.json()["investigation"]
            comparison = run.json()["comparison"]
            assert result["replay_id"] == "syn-tests"
            assert result["plan"][0]["command"] == [
                "cargo",
                "test",
                "--all-features",
                "--release",
                "--tests",
            ]
            assert comparison["before"]["command"] == ["python", "-m", "pytest", "-q"]
            assert comparison["after"]["evidence_hits"] == 2
            assert comparison["after"]["plan_correct"] and not comparison["before"]["plan_correct"]
            assert comparison["fix_url"] not in json.dumps(result)
            base = "/api/investigations/" + result["id"]
            assert (await http.get(base)).json() == result
            assert "event: tools" in (await http.get(base + "/events")).text
            approved = (await http.post(base + "/approval", json={"decision": "approve"})).json()
            assert approved["status"] == "approved" and not approved["published"]
            with zipfile.ZipFile(
                io.BytesIO((await http.get(base + "/audit.zip")).content)
            ) as bundle:
                assert any(b"syn-tests" in bundle.read(name) for name in bundle.namelist())


@pytest.mark.asyncio
async def test_full_comparison_uses_frozen_unlabelled_input_and_blocks_unsupported_steps():
    from issuepilot.replay import answers, compare, compare_all, measure, run_snapshot, snapshots

    report = await compare_all()
    assert len(report["cases"]) == 8
    assert all(row["after"]["plan_correct"] for row in report["cases"])
    assert all(row["after"]["wrong_citations"] == 0 for row in report["cases"])
    assert all(row["after"]["tool_calls"] == 3 for row in report["cases"])
    assert (
        next(row for row in report["cases"] if row["id"] == "agentdeck-runner")["after"]["command"]
        == []
    )
    case = snapshots()["pycba-tests"]
    assert "fix_url" not in json.dumps(case)
    # Changing the archived workflow must change the outcome, even with the same ID.
    path = case["run"]["path"]
    case["files"][path] = "- name: Test package\n  run: npm test"
    attempt = await run_snapshot(case)
    metric = measure(attempt, case, answers()[case["id"]])
    assert metric["command"] == ["npm", "test"] and not metric["plan_correct"]
    assert "npm test" in attempt["investigation"]["evidence"][-1]["preview"]
    with pytest.raises(ValueError, match="Snapshot mismatch"):
        compare(case, attempt)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "other_step",
    [
        "  client:\n    steps:\n      - name: Install Playwright Chromium\n        run: npm test",
        "      - name: Install Playwright Chromium\n        run: npm test",
    ],
    ids=["other-job", "duplicate-label-in-failed-job"],
)
async def test_unsupported_failed_setup_cannot_inherit_a_same_named_test(other_step):
    from issuepilot.replay import run_snapshot, snapshots

    case = snapshots()["agentdeck-runner"]
    path = case["run"]["path"]
    excerpt = case["files"][path]
    case["files"][path] = f"jobs:\n  verify:\n    steps:\n{excerpt}\n{other_step}"

    result = (await run_snapshot(case))["investigation"]
    (step,) = result["plan"]
    assert step["mode"] == "manual" and step["command"] == []
    assert "verify / Install Playwright Chromium" in step["rationale"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name_field", "job_name", "sibling_label", "expected"),
    [
        (
            "name: Check Python ${{ matrix.python-version }}",
            "Check Python 3.13",
            "Test package",
            True,
        ),
        ("", "build (ubuntu-latest, 3.13)", "Test package", True),
        ("name: Check Python ${{ matrix.python-version }}", "Check Python 3.14", "Client", False),
    ],
)
async def test_matrix_job_selects_its_own_directory_and_declared_version(
    name_field, job_name, sibling_label, expected
):
    from issuepilot.replay import run_snapshot, snapshots

    case = snapshots()["pycba-tests"]
    case["job"]["name"] = job_name
    case["files"][case["run"]["path"]] = f"""jobs:
  build:
    {name_field}
    strategy:
      matrix:
        os: [ubuntu-latest]
        python-version: ["3.12", "3.13"]
    defaults:
      run:
        working-directory: backend
    steps:
      - name: Test package
        run: python -m pytest
  client:
    steps:
      - name: {sibling_label}
        working-directory: frontend
        run: npm test
"""
    (step,) = (await run_snapshot(case))["investigation"]["plan"]
    if expected:
        assert step["command"] == ["python", "-m", "pytest"]
        assert step["working_directory"] == "backend"
    else:
        assert step["mode"] == "manual" and step["command"] == []

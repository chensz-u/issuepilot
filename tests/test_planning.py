import base64
from pathlib import Path

import httpx
import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from issuepilot.investigation_domain import EvidenceArtifact
from issuepilot.investigation_graph import InvestigationService
from issuepilot.investigation_store import InvestigationStore
from issuepilot.investigation_tools import GitHubEvidenceClient, InvestigationToolRegistry


@pytest.mark.parametrize(
    ("path", "config", "expected"),
    [
        ("Cargo.toml", '[package]\nname = "widget"', ("cargo", "test")),
        ("package.json", '{"scripts":{"test":"vitest run"}}', ("npm", "test")),
        (
            "pyproject.toml",
            "[tool.pytest.ini_options]\naddopts='-q'",
            ("python", "-m", "pytest", "-q"),
        ),
        ("README.md", "run: npm test", ()),
        ("package.json", '{"scripts":{"build":"tsc"}}', ()),
        (".github/workflows/ci.yml", "- run: npm test && echo unrelated", ()),
        (".github/workflows/ci.yml", "- run: npm test\n- run: cargo test", ()),
    ],
)
def test_plan_needs_an_unambiguous_config(path, config, expected):
    item = EvidenceArtifact(
        id="config",
        kind="source",
        title=path,
        preview=config,
        source_url="https://github.com/a/b",
        tool="inspect_source_code",
    )
    state = {
        "title": "test failure",
        "body": "CI tests failed",
        "evidence": [item.model_dump()],
        "hypotheses": [
            {"id": "h", "statement": "CI", "status": "supported", "evidence_ids": ["config"]}
        ],
    }
    plan = InvestigationService._plan(state)["plan"]
    assert len(plan) == 1 and tuple(plan[0]["command"]) == expected
    assert plan[0]["evidence_ids"] == ["config"]
    assert plan[0]["mode"] == ("command" if expected else "manual")


@pytest.mark.asyncio
async def test_live_failure_uses_the_code_at_failure_not_the_latest_branch(tmp_path: Path):
    head, blob = "a" * 40, "b" * 40
    path = ".github/workflows/checks.yml"
    workflow = """name: Checks
jobs:
  test:
    steps:
      - name: Client tests
        working-directory: frontend
        run: npm test
      - name: Backend
        run: cargo test
"""

    def handle(request):
        url = request.url.path
        if url.endswith("/readme"):
            return httpx.Response(200, json={"content": "", "html_url": "https://github.com/a/b"})
        if url == "/search/issues":
            return httpx.Response(200, json={"items": []})
        if url.endswith("/commits"):
            return httpx.Response(200, json=[])
        if url.endswith("/actions/runs/81"):
            return httpx.Response(
                200,
                json={
                    "id": 81,
                    "name": "Checks",
                    "conclusion": "failure",
                    "path": path,
                    "head_sha": head,
                    "html_url": "https://github.com/a/b/actions/runs/81",
                },
            )
        if url.endswith("/runs/81/jobs"):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "name": "test",
                            "conclusion": "failure",
                            "steps": [{"name": "Client tests", "conclusion": "failure"}],
                        }
                    ]
                },
            )
        if url.endswith("/git/trees/" + head):
            return httpx.Response(
                200,
                json={"tree": [{"type": "blob", "path": path, "size": len(workflow), "sha": blob}]},
            )
        if url.endswith("/git/blobs/" + blob):
            return httpx.Response(
                200,
                json={
                    "encoding": "base64",
                    "content": base64.b64encode(workflow.encode()).decode(),
                },
            )
        raise AssertionError(f"unexpected or unpinned request {url}")

    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http,
        AsyncSqliteSaver.from_conn_string(":memory:") as saver,
    ):
        service = InvestigationService(
            saver,
            InvestigationStore(tmp_path / "db"),
            InvestigationToolRegistry(GitHubEvidenceClient(http)),
        )
        result = await service.start("a/b", "Checks run 81", "Client tests failed")
        (step,) = result.plan
        assert step.command == ("npm", "test")
        assert step.working_directory == "frontend"
        assert len(step.evidence_ids) == 2 and "workflow-81" in step.evidence_ids
        assert f"/blob/{head}/{path}" in result.evidence[-1].source_url
        assert "Client tests" in step.rationale
        assert "exit code 0" in step.rationale
        assert any("Client tests" in item.statement for item in result.hypotheses)
        assert result.status == "awaiting_approval"
        assert service.store.get(result.id).plan == result.plan


def test_config_supplements_a_matching_report_but_cannot_establish_a_failure():
    from issuepilot.planning import read_checks

    config = '{"scripts":{"test":"vitest run"}}'
    manifest = EvidenceArtifact(
        id="manifest",
        kind="source",
        title="package.json",
        preview=config,
        checks=read_checks("package.json", config),
        source_url="https://github.com/a/b/blob/main/package.json",
        tool="inspect_source_code",
    )
    issue = EvidenceArtifact(
        id="issue",
        kind="issue",
        title="Batched renderer stalls",
        preview="Empty response",
        source_url="https://github.com/a/b/issues/1",
        tool="search_issues",
    )
    state = {
        "title": "Batched renderer stalls",
        "body": "Run tests on this fix",
        "evidence": [manifest.model_dump(), issue.model_dump()],
    }
    state.update(InvestigationService._hypothesize(state))
    (step,) = InvestigationService._plan(state)["plan"]
    assert step["command"] == ["npm", "test"] and step["evidence_ids"] == ["manifest"]
    state.update(title="vitest run test", evidence=[manifest.model_dump()])
    state.update(InvestigationService._hypothesize(state))
    assert not InvestigationService._plan(state)["plan"]


@pytest.mark.asyncio
async def test_explicit_run_cannot_be_replaced_by_another_ci_failure():
    from issuepilot.investigation_domain import RepositoryRef

    def handle(request):
        if request.url.path.endswith("/runs/92"):
            return httpx.Response(
                200,
                json={
                    "id": 92,
                    "name": "CI",
                    "conclusion": "success",
                    "html_url": "https://github.com/a/b/actions/runs/92",
                },
            )
        if request.url.path.endswith("/actions/runs"):
            return httpx.Response(
                200,
                json={
                    "workflow_runs": [
                        {
                            "id": 81,
                            "name": "CI",
                            "conclusion": "failure",
                            "head_sha": "a" * 40,
                            "path": ".github/workflows/ci.yml",
                            "html_url": "https://github.com/a/b/actions/runs/81",
                        }
                    ]
                },
            )
        raise AssertionError(f"inspected an unrelated job: {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
        assert not await GitHubEvidenceClient(http).inspect_failed_workflows(
            RepositoryRef.parse("a/b"), "CI https://github.com/a/b/actions/runs/92 failed"
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("job_id", [102, 103, 999, None])
async def test_selects_only_the_linked_job_or_waits_for_a_complete_job_list(job_id):
    from issuepilot.investigation_domain import RepositoryRef

    url = "https://github.com/a/b/actions/runs/81"
    run = {
        "id": 81,
        "name": "CI",
        "conclusion": "failure",
        "path": ".github/workflows/ci.yml",
        "head_sha": "a" * 40,
        "html_url": url,
    }

    def job(number, name, conclusion):
        return {
            "id": number,
            "name": name,
            "html_url": f"{url}/job/{number}",
            "conclusion": conclusion,
            "steps": [{"name": "Check", "conclusion": conclusion}],
        }

    def handle(request):
        if request.url.path.endswith("/runs/81"):
            return httpx.Response(200, json=run)
        assert request.url.path.endswith("/runs/81/jobs")
        if request.url.params.get("page", "1") == "1":
            jobs = [job(101, "Backend", "failure")]
            jobs.extend(job(n, "Lint", "success") for n in range(1, 50))
        else:
            assert request.url.params["page"] == "2"
            jobs = [job(102, "Client", "failure"), job(103, "Docs", "success")] if job_id else []
        return httpx.Response(200, json={"jobs": jobs, "total_count": 52})

    link = f"{url}/job/{job_id}#step:4:1" if job_id else url
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
        (evidence,) = await GitHubEvidenceClient(http).inspect_failed_workflows(
            RepositoryRef.parse("a/b"), f"Backend changes. Inspect {link}"
        )
    if job_id == 102:
        assert evidence.failure and evidence.failure.job == "Client"
        assert evidence.failure.job_url == f"{url}/job/102"
    else:
        assert evidence.failure is None

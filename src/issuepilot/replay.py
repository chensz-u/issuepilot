"""Offline GitHub response replay. Inputs alone cross the investigation boundary."""

import argparse
import base64
import hashlib
import json
import re
import tempfile
import time
from pathlib import Path
from statistics import median

import httpx
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from issuepilot.investigation_graph import InvestigationService
from issuepilot.investigation_store import InvestigationStore
from issuepilot.investigation_tools import GitHubEvidenceClient, InvestigationToolRegistry

DATA = Path(__file__).with_name("replays")
BASELINE = "76f57372b7500eb92467406d6520ec22baa9efff"


def snapshots() -> dict[str, dict]:
    return {
        p.stem: json.loads(p.read_text("utf-8")) for p in sorted((DATA / "inputs").glob("*.json"))
    }


def answers() -> dict[str, dict]:
    return {a["id"]: a for a in json.loads((DATA / "answers.json").read_text("utf-8"))}


def catalog() -> list[dict]:
    return [
        dict(
            id=s["id"],
            repository=s["repository"],
            title=s["title"],
            body=s["body"],
            language=s["language"],
            revision=s["run"]["head_sha"],
            run_url=s["run"]["html_url"],
        )
        for s in snapshots().values()
    ]


def fingerprint(case: dict) -> str:
    return hashlib.sha256(json.dumps(case, sort_keys=True).encode()).hexdigest()


class SnapshotTransport:
    """Serve only recorded projections. Missing endpoints are capture errors, never live reads."""

    def __init__(self, case: dict):
        self.case = case
        self.reads = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        case = self.case
        run = case["run"]
        root = "/repos/" + case["repository"]
        if (
            request.method != "GET"
            or request.url.host != "api.github.com"
            or not (request.url.path == root or request.url.path.startswith(root + "/"))
        ):
            raise ValueError("outside replay snapshot")
        path = request.url.path[len(root) :]
        self.reads += 1
        # V4 resolves the default branch. Pin that view to the same failing SHA.
        routes = {
            "": {"default_branch": run["head_sha"]},
            "/actions/runs": {"workflow_runs": [run]},
            f"/actions/runs/{run['id']}": run,
            f"/actions/runs/{run['id']}/jobs": {"jobs": [case["job"]]},
            "/commits": case["commits"],
            "/git/trees/" + run["head_sha"]: case["tree"],
        }
        if path in routes:
            return httpx.Response(200, json=routes[path])
        for entry in case["tree"]["tree"]:
            if path == "/git/blobs/" + entry["sha"]:
                text = case["files"][entry["path"]]
                return httpx.Response(
                    200,
                    json={
                        "encoding": "base64",
                        "content": base64.b64encode(text.encode()).decode(),
                    },
                )
        raise ValueError(f"Unrecorded GitHub read: {path}")


class SnapshotTools(InvestigationToolRegistry):
    # The captures contain no reconstructed issue search or README.
    names = ("inspect_failed_workflows", "inspect_recent_commits", "inspect_source_code")

    def __init__(self, client: GitHubEvidenceClient, case_id: str):
        super().__init__(client)
        self.replay_id = case_id
        self.calls = 0

    async def execute(self, *args, **kwargs):
        self.calls += 1
        return await super().execute(*args, **kwargs)


async def _run(case: dict, saver, store: InvestigationStore) -> dict:
    source = SnapshotTransport(case)
    async with httpx.AsyncClient(transport=httpx.MockTransport(source)) as http:
        tools = SnapshotTools(GitHubEvidenceClient(http), case["id"])
        service = InvestigationService(saver, store, tools)
        start = time.perf_counter()
        result = await service.start(case["repository"], case["title"], case["body"])
        elapsed = round((time.perf_counter() - start) * 1000, 2)
    return {
        "input_sha256": fingerprint(case),
        "investigation": result.model_dump(mode="json"),
        "tool_calls": tools.calls,
        "http_reads": source.reads,
        "elapsed_ms": elapsed,
    }


async def run_snapshot(case: dict, service: InvestigationService | None = None) -> dict:
    if service is not None:
        return await _run(case, service.checkpointer, service.store)
    with tempfile.TemporaryDirectory() as temp:
        async with AsyncSqliteSaver.from_conn_string(str(Path(temp) / "checkpoint.db")) as saver:
            return await _run(case, saver, InvestigationStore(Path(temp) / "projection.db"))


def observe(attempt: dict) -> dict:
    """Keep the baseline's raw decisions, not its scores, so both use the same grader."""
    result = attempt["investigation"]
    return {
        **{k: v for k, v in attempt.items() if k != "investigation"},
        "citations": re.findall(r"(?m)^- \[([^\]]+)\]", result["draft"]),
        "sources": {e["id"]: e["source_url"] for e in result["evidence"]},
        "plan": result["plan"],
    }


def _normalized(command: list[str]) -> list[str]:
    if command[:3] == ["python", "-m", "pytest"]:
        command = command[2:]
    if command[:3] == ["npm", "run", "test"]:
        command = ["npm", "test", *command[3:]]
    # Verbosity alone doesn't change the test selection.
    if command[:1] == ["pytest"]:
        command = [arg for arg in command if arg not in {"-v", "-q"}]
    return command


def _score(raw: dict, case: dict, answer: dict) -> dict:
    if raw["input_sha256"] != fingerprint(case) or case["id"] != answer["id"]:
        raise ValueError("Snapshot mismatch. Rebuild the V4 observations before comparing.")
    run = case["run"]
    expected = {
        run["html_url"],
        f"https://github.com/{case['repository']}/blob/{run['head_sha']}/{answer['path']}",
    }

    def urls(ids):
        return {raw["sources"].get(k, "missing:" + k).split("#")[0] for k in ids}

    cited = urls(raw["citations"])
    step = raw["plan"][0] if len(raw["plan"]) == 1 else {}
    proposed = step.get("command", [])
    actual_directory = step.get("working_directory", ".")
    mode = step.get("mode", "command")
    match = (
        bool(step)
        and mode == ("command" if answer["command"] else "manual")
        and (
            _normalized(proposed) == _normalized(answer["command"])
            and actual_directory == answer.get("working_directory", ".")
        )
    )
    references = urls(step.get("evidence_ids", []))
    return {
        "command": proposed,
        "working_directory": actual_directory,
        "mode": mode if step else "none",
        "evidence_hits": len(cited & expected),
        "evidence_total": len(expected),
        "wrong_citations": len(cited - expected),
        "command_match": match,
        "plan_correct": match and references == expected and expected <= cited,
        "tool_calls": raw["tool_calls"],
        "http_reads": raw["http_reads"],
        "elapsed_ms": raw["elapsed_ms"],
    }


def measure(attempt: dict, case: dict, answer: dict) -> dict:
    return _score(observe(attempt), case, answer)


def compare(case: dict, attempt: dict) -> dict:
    baseline = json.loads((DATA / "v4.json").read_text("utf-8"))
    if baseline["revision"] != BASELINE:
        raise ValueError("Unexpected baseline revision")
    key = case["id"]
    answer = answers()[key]
    return {
        "before": _score(baseline["observations"][key], case, answer),
        "after": measure(attempt, case, answer),
        "fix_url": answer["fix_url"],
        "success_url": answer["success_url"],
        "note": answer["note"],
    }


async def compare_all() -> dict:
    rows = []
    for key, case in snapshots().items():
        attempt = await run_snapshot(case)
        rows.append(
            {
                "id": key,
                "repository": case["repository"],
                "language": case["language"],
                "run_url": case["run"]["html_url"],
                "job_url": case["job"]["html_url"],
                "revision": case["run"]["head_sha"],
                "input_sha256": attempt["input_sha256"],
                **compare(case, attempt),
            }
        )

    def summary(side):
        metrics = [c[side] for c in rows]
        return {
            k: sum(m[k] for m in metrics)
            for k in (
                "command_match",
                "plan_correct",
                "evidence_hits",
                "evidence_total",
                "wrong_citations",
                "tool_calls",
                "http_reads",
            )
        } | {"median_elapsed_ms": round(median(m["elapsed_ms"] for m in metrics), 2)}

    return {
        "baseline": BASELINE,
        "case_count": len(rows),
        "before": summary("before"),
        "after": summary("after"),
        "cases": rows,
    }


def main():
    import asyncio

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--case", choices=sorted(snapshots()), help="Inspect one historical incident"
    )
    parser.add_argument("--check", action="store_true", help="Fail on incorrect plans or citations")
    args = parser.parse_args()
    if args.case:
        case = snapshots()[args.case]
        attempt = asyncio.run(run_snapshot(case))
        result = {"investigation": attempt["investigation"], "comparison": compare(case, attempt)}
        metrics = [result["comparison"]["after"]]
    else:
        result = asyncio.run(compare_all())
        metrics = [row["after"] for row in result["cases"]]
    output = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
    if args.check and (
        not metrics or any(not m["plan_correct"] or m["wrong_citations"] for m in metrics)
    ):
        raise SystemExit("Historical verification checks failed")


if __name__ == "__main__":
    main()

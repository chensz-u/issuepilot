"""Derive a proposed check from repository evidence. No command is executed."""

import json
import re
import tomllib
from pathlib import PurePosixPath

import yaml

from issuepilot.investigation_domain import Check, EvidenceArtifact, FailedRun, InvestigationStep

MANIFESTS = ("package.json", "Cargo.toml", "pyproject.toml", "pytest.ini")
WORKFLOW = re.compile(r"\.github/workflows/[\w.-]+\.ya?ml")
RUN_REFERENCE = re.compile(r"(?:actions/runs/|\brun\s*#?\s+|\brun\s+#)(\d+)\b", re.I)
VALID_COMMAND = re.compile(
    r"(?:(?:python3? -m |uv run )?pytest|cargo (?:test|check|clippy|build)"
    r"|(?:npm|pnpm|yarn) (?:run )?(?:test|build|lint|typecheck|check))"
    r"(?: [\w.:/+=,@-]+)*"
)


def _directory(value: str) -> bool:
    return (
        bool(re.fullmatch(r"[\w./-]+", value))
        and not value.startswith(("/", "-"))
        and ".." not in value.split("/")
    )


def _default_directory(config: dict, fallback: str) -> str:
    return config.get("defaults", {}).get("run", {}).get("working-directory", fallback)


def _workflow_checks(data: dict | list) -> list[Check]:
    # Frozen excerpts contain the original YAML step list. Live files contain complete jobs.
    if isinstance(data, list):
        jobs, base = {"": {"steps": data}}, "."
    else:
        jobs, base = data.get("jobs", {}), _default_directory(data, ".")
    checks = []
    for name, job in jobs.items():
        directory = _default_directory(job, base)
        for step in job.get("steps", []):
            cwd = step.get("working-directory", directory)
            raw = step.get("run")
            if not isinstance(raw, str) or not isinstance(cwd, str) or not _directory(cwd):
                continue
            # Reject shell expansion, pipelines and multi-command steps wholesale.
            command = raw.strip()
            if "\n" in command or "\r" in command:
                continue
            command = " ".join(command.split())
            if VALID_COMMAND.fullmatch(command):
                checks.append(
                    Check(
                        command=tuple(command.split()),
                        directory=cwd,
                        label=str(step.get("name") or "Run " + command),
                        job=str(job.get("name") or name),
                    )
                )
    return checks


def read_checks(path: str, content: str) -> tuple[Check, ...]:
    """A filename, arbitrary README or issue text alone is never a runner signal."""
    try:
        if WORKFLOW.fullmatch(path):
            return tuple(_workflow_checks(yaml.safe_load(content)))
        filename = PurePosixPath(path)
        cwd = str(filename.parent)
        if not _directory(cwd):
            return ()
        if filename.name == "package.json":
            scripts = json.loads(content).get("scripts", {})
            return tuple(
                Check(command=("npm", "test") if k == "test" else ("npm", "run", k), directory=cwd)
                for k in ("test", "build", "lint", "typecheck", "check")
                if isinstance(scripts.get(k), str)
                and scripts[k].strip()
                and "no test specified" not in scripts[k].lower()
            )
        if filename.name == "Cargo.toml" and {"package", "workspace"}.intersection(
            tomllib.loads(content)
        ):
            return (Check(command=("cargo", "test"), directory=cwd),)
        if (
            filename.name == "pyproject.toml" and "pytest" in tomllib.loads(content).get("tool", {})
        ) or (filename.name == "pytest.ini" and re.search(r"(?m)^\[pytest\]", content)):
            return (Check(command=("python", "-m", "pytest", "-q"), directory=cwd),)
    except (ValueError, AttributeError, TypeError, RecursionError, yaml.YAMLError):
        # Invalid/partial manifests supply no command. Retain the original evidence for review.
        return ()
    return ()


def _choose(checks: list[Check], query: str, failure: FailedRun | None) -> list[Check]:
    if failure:
        exact = [c for c in checks if c.label.casefold() == failure.step.casefold()]
        job_match = [c for c in exact if c.job.casefold() == failure.job.casefold()]
        return job_match or exact
    wanted = set(re.findall(r"\w+", query.lower()))
    if wanted.intersection({"tests", "testing", "pytest", "vitest", "jest"}):
        wanted.add("test")
    actions = {"test", "build", "lint", "typecheck", "check", "clippy"} & wanted
    if actions:

        def action(check: Check) -> str:
            executable, *args = check.command
            if executable in {"pytest", "python", "python3", "uv"}:
                return "test"
            return args[1] if args[0] == "run" else args[0]

        return [check for check in checks if action(check) in actions]
    return checks


def propose(
    evidence: list[EvidenceArtifact], supported: set[str], query: str
) -> list[InvestigationStep]:
    if not supported:
        return []
    runs = [ev for ev in evidence if ev.id in supported and ev.failure]
    run = runs[0] if len(runs) == 1 else None
    failure = run.failure if run else None
    candidates = []
    for ev in evidence:
        if ev.kind != "source" or ev.id not in supported:
            continue
        if failure and ev.title != failure.path:
            continue
        checks = ev.checks if ev.checks is not None else read_checks(ev.title, ev.preview)
        candidates.extend((ev, check) for check in checks)
    selected = _choose([check for _, check in candidates], query, failure)
    options = {
        (check.command, check.directory): (ev, check)
        for ev, check in candidates
        if check in selected
    }
    if len(options) != 1 or len(runs) > 1 or (RUN_REFERENCE.search(query) and not run):
        reason = (
            "No unique supported check matches the report. "
            "Confirm the CI step and working directory before proceeding."
        )
        if failure:
            reason = (
                f"Review {failure.job} / {failure.step} at {failure.revision[:12]}. "
                "Check its runner environment and setup. No unique supported command matched."
            )
        return [
            InvestigationStep(
                id="confirm-check",
                mode="manual",
                command=(),
                title="Confirm the failed job and verification command",
                rationale=reason,
                evidence_ids=tuple(ev.id for ev in evidence if ev.id in supported),
            )
        ]
    ev, check = next(iter(options.values()))
    reason = (
        f"{ev.title} indicates this check. Compare the original and patched revisions "
        "in the same environment. Expect exit code 0 after the change."
    )
    ids = [ev.id]
    if failure and run:
        reason = (
            f"{failure.job} / {failure.step} failed at {failure.revision[:12]}. "
            f"Use the runner and toolchain in {failure.path}. Compare the original "
            "and patched revisions. Expect exit code 0 and a passing step on the same job."
        )
        ids.insert(0, run.id)
    return [
        InvestigationStep(
            id="verify-configured-check",
            title="Recheck the repository task",
            command=check.command,
            working_directory=check.directory,
            rationale=reason,
            evidence_ids=tuple(ids),
        )
    ]

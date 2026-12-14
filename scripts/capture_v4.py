"""Regenerate the offline baseline using the original implementation from Git history."""

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISION = "76f57372b7500eb92467406d6520ec22baa9efff"


async def capture():
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / "baseline.zip"
        subprocess.run(
            ["git", "archive", "--format=zip", "-o", str(archive), REVISION, "src/issuepilot"],
            cwd=ROOT,
            check=True,
        )
        sys.path.insert(0, str(archive) + "/src")
        import issuepilot

        # V4 supplies the real clients, retrieval, graph, decisions and persistence.
        # Only the shared replay transport/observation code comes from this checkout.
        if str(archive) not in issuepilot.__file__:
            raise RuntimeError("V4 import failed")
        issuepilot.__path__.append(str(ROOT / "src" / "issuepilot"))
        from issuepilot import investigation_graph, investigation_tools, replay

        for module in (investigation_graph, investigation_tools):
            if str(archive) not in module.__file__:
                raise RuntimeError(f"Not the frozen version of {module.__name__}")
        observations = {}
        for key, case in replay.snapshots().items():
            observations[key] = replay.observe(await replay.run_snapshot(case))
        result = {"revision": REVISION, "observations": observations}
        (replay.DATA / "v4.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"{len(observations)} V4 observations from {REVISION}")


if __name__ == "__main__":
    asyncio.run(capture())

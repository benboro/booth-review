"""Splits the browser suite into CI shards of about equal length.

`shard_durations.json` holds each test file's recorded seconds. Files go, longest
first, to the shard with the least time so far. The result depends only on the file
names and that JSON file, so every shard and every xdist worker computes the same split.

To refresh the durations (only the balance depends on them, never which tests run):

    uv run pytest -m e2e -n 4 --junitxml=/tmp/e2e.xml
    uv run python tests/e2e/e2e_shards.py /tmp/e2e.xml
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from statistics import mean
from xml.etree import ElementTree

DURATIONS_PATH = Path(__file__).parent / "shard_durations.json"


def file_name(nodeid: str) -> str:
    """The file name in a test id: 'tests/e2e/test_a.py::test_x[1]' -> 'test_a.py'."""
    return PurePosixPath(nodeid.partition("::")[0]).name


def assign_shards(files: Iterable[str], durations: dict[str, float], total: int) -> dict[str, int]:
    """Maps each file name to one shard, 1 to `total`. A file with no recorded
    duration counts as an average one."""
    default = mean(durations.values()) if durations else 1.0
    weights = {name: durations.get(name, default) for name in files}
    loads = [0.0] * total
    shards: dict[str, int] = {}
    for name in sorted(weights, key=lambda n: (-weights[n], n)):
        lightest = loads.index(min(loads))
        loads[lightest] += weights[name]
        shards[name] = lightest + 1
    return shards


def load_durations() -> dict[str, float]:
    durations: dict[str, float] = json.loads(DURATIONS_PATH.read_text(encoding="utf-8"))
    return durations


def record_durations(junit_xml: Path) -> None:
    """Rewrites the durations file from a full run's junit XML."""
    seconds: defaultdict[str, float] = defaultdict(float)
    for case in ElementTree.parse(junit_xml).iter("testcase"):
        module = next(p for p in case.attrib["classname"].split(".") if p.startswith("test_"))
        seconds[f"{module}.py"] += float(case.attrib["time"])
    rounded = {name: round(seconds[name], 1) for name in sorted(seconds)}
    DURATIONS_PATH.write_text(json.dumps(rounded, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    record_durations(Path(sys.argv[1]))

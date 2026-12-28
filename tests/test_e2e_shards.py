"""The e2e shard split (tests/e2e/e2e_shards.py): every browser test file runs in
exactly one CI shard, and every worker computes the same split."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml

E2E = Path(__file__).parent / "e2e"
_spec = importlib.util.spec_from_file_location("e2e_shards", E2E / "e2e_shards.py")
assert _spec is not None and _spec.loader is not None
e2e_shards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e2e_shards)

FILES = sorted(path.name for path in E2E.glob("test_*.py"))


@pytest.mark.parametrize("total", [1, 4, 5])
def test_every_e2e_file_is_in_exactly_one_shard(total: int) -> None:
    shards = e2e_shards.assign_shards(FILES, e2e_shards.load_durations(), total)
    assert sorted(shards) == FILES
    assert set(shards.values()) == set(range(1, total + 1))


def test_the_split_does_not_depend_on_collection_order() -> None:
    durations = e2e_shards.load_durations()
    assert e2e_shards.assign_shards(FILES, durations, 4) == e2e_shards.assign_shards(
        reversed(FILES), durations, 4
    )


def test_longest_files_go_to_the_least_loaded_shard_and_unknown_files_count_as_average() -> None:
    durations = {"a.py": 90.0, "b.py": 50.0, "c.py": 40.0, "gone.py": 60.0}  # mean 60
    assert e2e_shards.assign_shards(["a.py", "b.py", "c.py", "new.py"], durations, 2) == {
        "a.py": 1,
        "new.py": 2,
        "b.py": 2,
        "c.py": 1,
    }


def test_the_ci_matrix_runs_every_shard_once() -> None:
    ci = yaml.safe_load(Path(".github/workflows/ci.yml").read_text(encoding="utf-8"))
    e2e = ci["jobs"]["e2e"]
    shards = e2e["strategy"]["matrix"]["shard"]
    specs = [
        step["env"]["E2E_SHARD"] for step in e2e["steps"] if "E2E_SHARD" in step.get("env", {})
    ]
    assert shards == list(range(1, len(shards) + 1))
    assert specs == [f"${{{{ matrix.shard }}}}/{len(shards)}"]

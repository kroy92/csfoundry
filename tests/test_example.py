"""The example project (examples/shop) replays its recorded tests offline. It runs from a copy, so the example's
folder stays clean."""

import shutil
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "shop"


def test_the_example_project_replays_and_passes(pytester):
    folder = pytester.path / "shop"
    # A .env file is never copied: it may hold someone's values.
    shutil.copytree(EXAMPLE, folder, ignore=shutil.ignore_patterns("runs", ".env"))
    result = pytester.runpytest_subprocess(str(folder))
    assert result.ret == 0
    result.assert_outcomes(passed=34)

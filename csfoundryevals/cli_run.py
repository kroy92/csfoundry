"""csfoundryevals run, report and builtin-eval: run a project's tests with pytest, write a finished run's reports
again or compare two runs (report.py, report_summary.py), and run Copilot Studio's own evaluation (builtin_eval.py)."""

import subprocess
import sys
from pathlib import Path

from csfoundryevals import builtin_eval, checked_project, exit_codes, masking, project, report, report_summary

REPORT_USAGE = "Usage: csfoundryevals report <run folder, or runs/latest> [--compare <another run folder>]"


def run_command(words):
    """csfoundryevals run <folder> [--live | --rejudge] [--record] [--repeat N]: run the project's tests with pytest.
    Gives back pytest's exit code, which csfoundryevals' pytest plugin sets (exit_codes.py)."""
    if len(words) == 0 or words[0].startswith("--"):
        print("Usage: csfoundryevals run <project folder> [--live | --rejudge] [--record] [--repeat N]")
        return exit_codes.CONFIG
    number = 1
    while number < len(words):
        if words[number] == "--repeat" and number + 1 < len(words) and words[number + 1].isdigit():
            number = number + 2  # --repeat and its number
        elif words[number] in ["--live", "--rejudge", "--record"]:
            number = number + 1
        else:
            message = "Unknown option " + words[number] + ". csfoundryevals run knows --live, --rejudge, --record"
            print(message + " and --repeat N.")
            return exit_codes.CONFIG
    # pytest runs in a process of its own, so it loads csfoundryevals' plugin itself (this process has already
    # imported csfoundryevals). The folder's pytest.ini makes it pytest's root, where the plugin finds the
    # project's settings file.
    finished = subprocess.run([sys.executable, "-m", "pytest"] + words)
    return finished.returncode


def report_command(words):
    """csfoundryevals report <run folder> [--compare <another run folder>]: write a finished run's reports again from
    its results (and its chats, while its private folder is kept), or compare it with another run, in its
    share/compare.md. Exit code 0, or 2 for a mistake in what was asked."""
    if len(words) not in [1, 3] or (len(words) == 3 and words[1] != "--compare"):
        print(REPORT_USAGE)
        return exit_codes.CONFIG
    run_folder = find_run_folder(words[0])
    if run_folder is None:
        print("No finished run at " + words[0] + " (a run folder has share/results.json).")
        return exit_codes.CONFIG
    info, results, chats = report.read_run(run_folder)
    if len(words) == 1:
        masking.say("Report: " + str(report.write_reports(run_folder, info, results, chats)))
        return exit_codes.PASSED
    other_folder = find_run_folder(words[2])
    if other_folder is None:
        print("No finished run at " + words[2] + " (a run folder has share/results.json).")
        return exit_codes.CONFIG
    other_info, other_results, other_chats = report.read_run(other_folder)
    text = report_summary.comparison_text(info, results, other_info, other_results)
    report.write_text(run_folder / "share" / "compare.md", text)
    masking.say(text)
    return exit_codes.PASSED


def find_run_folder(text):
    """The run folder named, where runs/latest means the newest run there. None when it holds no finished run."""
    folder = Path(text).resolve()
    if folder.name == "latest" and folder.parent.is_dir():
        names = []
        for path in folder.parent.iterdir():
            if (path / "share" / "results.json").is_file():
                names.append(path.name)
        # Run folders are named by the time they started, so the newest has the last name.
        if len(names) > 0:
            folder = folder.parent / sorted(names)[-1]
    if not (folder / "share" / "results.json").is_file():
        return None
    return folder


def builtin_eval_command(words):
    """csfoundryevals builtin-eval <folder> --agent NAME (--export <file.csv> | --testset "name" --live [--published]):
    Copilot Studio's own evaluation (builtin_eval.py)."""
    if len(words) == 0 or words[0].startswith("--"):
        print("Usage: csfoundryevals builtin-eval <project folder> --agent NAME --export <file.csv>")
        print('   or: csfoundryevals builtin-eval <project folder> --agent NAME --testset "name" --live [--published]')
        return exit_codes.CONFIG
    settings = checked_project.read_checked(words[0])
    if settings is None:
        return exit_codes.CONFIG
    # On a laptop the values come from the project's .env file; a pipeline's own variables win.
    project.load_env_file(words[0])
    project.hide_test_users(settings)
    return builtin_eval.from_options(Path(words[0]).resolve(), settings, words[1:])


def selftest_command(words):
    """csfoundryevals selftest [pytest's options]: run csfoundryevals' own offline tests. They are in a checkout of its
    repository; the installed package has none. Gives back pytest's exit code."""
    root = Path(__file__).resolve().parent.parent
    if not (root / "tests").is_dir():
        print(
            "csfoundryevals selftest runs the tests of a checkout of csfoundryevals' repository; "
            + str(root)
            + " has none."
        )
        return exit_codes.CONFIG
    # pytest's temporary folders go in the checkout's .tmp, which every computer lets the tests write to. A fresh
    # checkout has no .tmp yet (it is git-ignored), and pytest makes only the last folder of --basetemp.
    (root / ".tmp").mkdir(exist_ok=True)
    options = [str(root / "tests"), "--rootdir", str(root), "--basetemp", str(root / ".tmp" / "selftest")]
    finished = subprocess.run([sys.executable, "-m", "pytest"] + options + words)
    return finished.returncode

"""What the workers of a parallel run (pytest -n 3, with pytest-xdist) share: the judges' calls and tokens, the
tests that changed data, and the pacing of messages. Each worker is a process of its own, so they share these
through a small file in the run's folder, shared.json, which one worker at a time may change: the one that made
the lock file, shared.lock. A run in one process keeps them in run.RUN.
"""

import json
import os
import time

from csfoundryevals import run

# How long a worker waits for the lock before it takes it anyway: the worker that held it must have stopped.
LOCK_WAIT_S = 10
LOCK_STEP_S = 0.05


def parallel():
    """True in a worker of a parallel run: pytest-xdist names each worker, like gw0, in PYTEST_XDIST_WORKER."""
    return os.environ.get("PYTEST_XDIST_WORKER", "") != ""


def add(name, amount, most=None):
    """Add amount to one of the run's counts (judge_calls, judge_tokens or write_tests) and give back True; or,
    when that would make it more than most, change nothing and give back False."""
    if not parallel():
        if most is not None and run.RUN[name] + amount > most:
            return False
        run.RUN[name] = run.RUN[name] + amount
        return True
    take_lock()
    counts = read_counts(run.RUN["run_folder"])
    added = most is None or counts.get(name, 0) + amount <= most
    if added:
        counts[name] = counts.get(name, 0) + amount
        write_counts(counts)
        run.RUN[name] = counts[name]
    drop_lock()
    return added


def count(name):
    """One of the run's counts, from every worker."""
    if not parallel():
        return run.RUN[name]
    return read_counts(run.RUN["run_folder"]).get(name, 0)


def message_wait(gap_s):
    """How long this worker waits before its next message, so the messages of all workers keep gap_s apart. It
    books that moment, so the next worker waits for the one after."""
    take_lock()
    counts = read_counts(run.RUN["run_folder"])
    now = time.time()
    moment = counts.get("next_message", now)
    if moment < now:
        moment = now
    counts["next_message"] = moment + gap_s
    write_counts(counts)
    drop_lock()
    return moment - now


def read_counts(run_folder):
    """The counts the workers share, from shared.json in the run's folder (none before the first)."""
    path = run_folder / "shared.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_counts(counts):
    """Save the counts the workers share."""
    (run.RUN["run_folder"] / "shared.json").write_text(json.dumps(counts), encoding="utf-8")


def take_lock():
    """Wait until this worker holds the lock: a file that only one process at a time can make."""
    path = run.RUN["run_folder"] / "shared.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    waited = 0
    while True:
        try:
            # O_EXCL makes os.open fail when the file is there already, so only one worker at a time gets it.
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return
        except FileExistsError:
            time.sleep(LOCK_STEP_S)
            waited = waited + LOCK_STEP_S
            if waited >= LOCK_WAIT_S:
                drop_lock()
                waited = 0


def drop_lock():
    """Let the lock go, so another worker can take it."""
    path = run.RUN["run_folder"] / "shared.lock"
    if path.is_file():
        os.remove(path)

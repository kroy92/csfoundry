"""Find selected tests that would share a recording, including tests assigned to different workers."""

import ast
import inspect
import textwrap

import csfoundryevals
from csfoundryevals import masking, recordings, run


def check_selection(items, worker):
    """Report direct clashes at collection. Keep all possible clashes for the first step."""
    clashes = run.RUN["recording_clashes"]
    if worker and worker["same_recording"]:
        for item in items:
            clashes[item.nodeid] = "All workers would write the same recording. Omit --dist=each when recording."
        return ""
    owners = {}
    for item in items:
        name = item.nodeid
        path = recordings.path_of(run.RUN["folder"], name)
        if path in owners:
            other = owners[path]
            message = other.nodeid + " and " + name + " use the same recording. Rename one test, file or parameter."
            if other.nodeid == name:
                message = name + " was selected twice for the same recording. Select it only once."
            message = masking.mask_text(message)
            if worker is None and starts_chat(other) and starts_chat(item):
                return message
            clashes[other.nodeid] = message
            clashes[name] = message
        owners[path] = item
    return ""


def starts_chat(item):
    """Recognise a direct call like chat = cf.start("shop") without running the test."""
    test = getattr(item, "obj", None)
    if not inspect.isfunction(test):
        return False
    # Ask Python which lines call a function. Merely mentioning cf.start does not open a chat.
    try:
        source = textwrap.dedent(inspect.getsource(test))
        function = ast.parse(source).body[0]
    except (OSError, SyntaxError):
        return False
    if not isinstance(function, ast.FunctionDef):
        return False
    # A local variable or argument can hide the import, even when it has the same name.
    names = inspect.getclosurevars(test).globals
    for line in function.body:
        value = getattr(line, "value", None)
        if isinstance(value, ast.Call) and calls_start(value.func, names):
            return True
    return False


def calls_start(function, names):
    """Check both 'from csfoundryevals import start' and 'import csfoundryevals as cf'."""
    if isinstance(function, ast.Name):
        return names.get(function.id) is csfoundryevals.start
    if isinstance(function, ast.Attribute) and function.attr == "start" and isinstance(function.value, ast.Name):
        return names.get(function.value.id) is csfoundryevals
    return False

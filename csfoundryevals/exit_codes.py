"""csfoundryevals' exit codes: one for each kind of problem, so a pipeline can tell them apart.

0  everything passed
1  a test did not pass: the agent's failure
2  a mistake in what was asked, in csfoundryevals.toml, or in a test (like a missing recording)
3  sign-in or preflight: a variable not set, a sign-in that does not work, a judge that is not ready
4  a service problem, throttling, or missing or ambiguous evidence for a required check
5  the judge's call budget ran out

A problem that is not the agent's failure is raised as a RuntimeError whose text starts with its kind, like
RuntimeError("timeout: the agent did not finish its reply in time"). kind_of reads the kind back, and each kind
gets its exit code.
"""

PASSED = 0
FAILED = 1
CONFIG = 2
SIGN_IN = 3
SERVICE = 4
BUDGET = 5
# What each exit code means, in a few words.
MEANINGS = {
    PASSED: "everything passed",
    FAILED: "the agent failed a check",
    CONFIG: "a mistake in the settings or a test",
    SIGN_IN: "a sign-in problem",
    SERVICE: "a service problem or missing or ambiguous evidence for a required check",
    BUDGET: "the judge's call budget ran out",
}
# The kinds of problem, and the exit code each one gives.
KIND_CODES = {
    "setup": CONFIG,
    "sign-in": SIGN_IN,
    "not found": SERVICE,
    "throttled": SERVICE,
    "service": SERVICE,
    "refused": SERVICE,
    "timeout": SERVICE,
    "connection": SERVICE,
    "judge": SERVICE,
    "budget": BUDGET,
}


def first_to_fix(codes):
    """One exit code for several problems. Codes 2 to 5 come first (in that order), then the agent's
    failures: with a broken setup or service the results can't be trusted, so that is fixed first."""
    for code in [CONFIG, SIGN_IN, SERVICE, BUDGET, FAILED]:
        if code in codes:
            return code
    return PASSED


def kind_of(text):
    """The kind a problem's text starts with, like "timeout" in "timeout: the agent did not ...", or ""."""
    kind = text.split(":")[0]
    if kind in KIND_CODES:
        return kind
    return ""


def first_line(error):
    """The first line of an error's words, which says what went wrong."""
    words = str(error).strip()
    if words == "":
        return type(error).__name__
    return words.splitlines()[0]


def code_of(text):
    """The exit code of a problem's text: its kind's code, or 1 (the agent's failure) when it has no kind."""
    kind = kind_of(text)
    if kind == "":
        return FAILED
    return KIND_CODES[kind]


def problem_of_status(status):
    """What an HTTP status means, as a problem's text that starts with its kind."""
    code = " (" + str(status) + ")"
    if status == 401 or status == 403:
        return "sign-in: the agent refused the sign-in" + code + "; sign in again or check its access"
    if status == 404 or status == 405:
        return "not found: no agent answers at this address" + code + "; check the agent's settings"
    if status == 429:
        return "throttled: too many requests" + code
    if status >= 500:
        return "service: the service failed" + code
    return "refused: the service refused the request" + code


def code_of_error(error):
    """The exit code of what a test raised: 1 for a failed check (the agent's failure), the kind's code for a
    problem (like "sign-in: ..."), and 2 for anything else, which is a mistake in the test."""
    if isinstance(error, AssertionError):
        return FAILED
    if isinstance(error, RuntimeError) and kind_of(str(error)) != "":
        return code_of(str(error))
    return CONFIG

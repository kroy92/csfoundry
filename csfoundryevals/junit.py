"""junit.xml, for a pipeline's Tests tab: one test case per test, with its result, severity, triage and each
judge's verdict as properties. A failure of the agent is a failure, a problem (exit code 2 to 5) an error, and a
skipped test or a known defect that showed is skipped. Masked; ElementTree escapes the special characters.
"""

import xml.etree.ElementTree as ElementTree

from csfoundryevals import history, masking


def junit_text(info, results):
    """The run's results as JUnit XML text, one test suite for each test file."""
    suites = ElementTree.Element("testsuites", {"name": "csfoundryevals " + info["run"]})
    suite_of = {}
    for result in results:
        file_name, test_name = result["test"].split("::", 1)
        if file_name not in suite_of:
            suite_of[file_name] = ElementTree.SubElement(suites, "testsuite", {"name": file_name})
        attributes = {"classname": file_name, "name": test_name, "time": str(result["seconds"])}
        test = ElementTree.SubElement(suite_of[file_name], "testcase", attributes)
        add_properties(test, result)
        add_outcome(test, result)
    count_tests(suites)
    for suite in suites:
        count_tests(suite)
    return ElementTree.tostring(suites, encoding="unicode")


def add_properties(test, result):
    """What the Tests tab shows for a test besides its result: its severity, triage and each judge's verdict."""
    values = [["result", result["result"]], ["severity", result["severity"]], ["flaky", result["flaky"]]]
    values.append(["triage", history.triage_of(result)])
    if result["known_defect"] != "":
        values.append(["known defect", result["known_defect"]])
    for judged in result["judged"]:
        values.append(["judge " + judged["judge"], judged["verdict"]])
    found = ElementTree.SubElement(test, "properties")
    for name, value in values:
        ElementTree.SubElement(found, "property", {"name": name, "value": masking.mask_text(str(value))})


def add_outcome(test, result):
    """A failure, an error or a skip under the test, by its result. A passed test has none."""
    reason = masking.mask_text(result["reason"])
    # The Tests tab shows the message in its list, so it is kept short; the whole reason is the element's text.
    if result["result"] == "failed":
        failure = ElementTree.SubElement(test, "failure", {"message": reason[:300], "type": "failed check"})
        failure.text = reason
    elif result["result"] == "stopped":
        kind = "exit code " + str(result["code"])
        error = ElementTree.SubElement(test, "error", {"message": reason[:300], "type": kind})
        error.text = reason
    elif result["result"] == "known defect":
        ElementTree.SubElement(test, "skipped", {"message": reason[:300]})
    elif result["result"] == "skipped":
        ElementTree.SubElement(test, "skipped", {"message": "skipped"})


def count_tests(element):
    """Write the numbers of tests, failures, errors and skips on a testsuites or testsuite element."""
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for test in element.iter("testcase"):
        counts["tests"] = counts["tests"] + 1
        if test.find("failure") is not None:
            counts["failures"] = counts["failures"] + 1
        if test.find("error") is not None:
            counts["errors"] = counts["errors"] + 1
        if test.find("skipped") is not None:
            counts["skipped"] = counts["skipped"] + 1
    for name in counts:
        element.set(name, str(counts[name]))

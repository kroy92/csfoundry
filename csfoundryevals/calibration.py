"""Calibration, like the Copilot Studio Kit's refinement mode: a person grades some of the judges' verdicts in the
project's grades.csv, and the reports show how often each judge agrees with them. A rejudge (pytest --rejudge)
asks the judges again about the recorded chats, so it shows whether a new judge agrees better.

grades.csv has a row for each verdict a person graded, pass or fail:

    test,judge,grade
    tests/test_policy.py::test_cancel_an_online_order,relevance,pass

The judge's verdict is its first one in that test.
"""

import csv

COLUMNS = ["test", "judge", "grade"]
GRADES = ["pass", "fail"]


def read_grades(project_folder):
    """The rows of the project's grades.csv (none when it has no such file). Gives back (rows, problem), where
    problem is "" or says what is wrong in the file."""
    path = project_folder / "grades.csv"
    if not path.is_file():
        return [], ""
    with open(path, encoding="utf-8-sig", newline="") as file:
        # strict: a quote left open is an error, instead of taking in the rows after it.
        reader = csv.DictReader(file, strict=True)
        names = None
        rows = []
        try:
            names = reader.fieldnames
            for row in reader:
                rows.append(row)
        except UnicodeDecodeError:
            return [], "grades.csv: save the file as UTF-8"
        except csv.Error:
            # Not the error's own words, which can quote the file.
            where = "grades.csv row " + str(len(rows) + 1)
            if names is None:
                where = "grades.csv header"
            return [], where + ": cannot be read; check its quotes and how long its cells are"
    return checked_grades(names, rows)


def checked_grades(names, rows):
    """Accept the grades only when the header and every row are valid."""
    if not names or sorted(names) != sorted(COLUMNS):
        return [], "grades.csv: needs the columns test, judge and grade"
    first_row = {}
    for number in range(len(rows)):
        line = "grades.csv row " + str(number + 1)
        if None in rows[number] or None in rows[number].values():
            return [], line + ": needs exactly three cells"
        if rows[number]["grade"] not in GRADES:
            return [], line + ": grade must be pass or fail"
        pair = (rows[number]["test"], rows[number]["judge"])
        if pair in first_row:
            line = "grades.csv rows " + str(first_row[pair]) + " and " + str(number + 1)
            return [], line + " repeat the same test and judge. Keep just one grade."
        first_row[pair] = number + 1
    return rows, ""


def judge_verdict(results, test, judge):
    """The judge's first verdict in a test of this run (pass, fail or n/a), or "" when the run has none."""
    for result in results:
        if result["test"] == test:
            for check in result["checks"]:
                if check["check"] == "judge " + judge:
                    return check["result"]
    return ""


def agreement_of(project_folder, results):
    """How often each judge agrees with the person's grades in this run: a row for each judge, [judge, graded,
    agree, agreement], and a line for each verdict that disagrees. None when the project has no grades."""
    grades, problem = read_grades(project_folder)
    # A problem in grades.csv stops the run at its start, so here it only means there is nothing to compare.
    if len(grades) == 0 or problem != "":
        return None
    counts = {}
    disagree = []
    for row in grades:
        verdict = judge_verdict(results, row["test"], row["judge"])
        if verdict not in GRADES:
            continue  # not in this run, or not applicable this time
        if row["judge"] not in counts:
            counts[row["judge"]] = {"graded": 0, "agree": 0}
        counts[row["judge"]]["graded"] = counts[row["judge"]]["graded"] + 1
        if verdict == row["grade"]:
            counts[row["judge"]]["agree"] = counts[row["judge"]]["agree"] + 1
        else:
            words = "- " + row["test"] + ": judge " + row["judge"] + " said " + verdict + ", a person " + row["grade"]
            disagree.append(words)
    rows = []
    for judge in counts:
        graded = counts[judge]["graded"]
        agree = counts[judge]["agree"]
        rows.append([judge, str(graded), str(agree), str(round(agree * 100 / graded)) + "%"])
    return {"rows": rows, "disagree": disagree}

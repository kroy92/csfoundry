"""Read a project's settings, rubrics.toml and grades.csv, check them, and print every problem: for the csfoundryevals
commands that need a project that is right (cli.py, cli_run.py)."""

from pathlib import Path

from csfoundryevals import calibration, check_judges, check_project, masking, project, rubrics


def read_checked(folder):
    """Read and check a project's csfoundryevals.toml, printing every problem. Gives back the settings or None."""
    settings, problem = project.read_project(folder)
    if settings is None:
        masking.say(problem)
        return None
    rubric_data, problem = rubrics.read_rubrics(folder)
    if problem != "":
        masking.say(problem)
        return None
    problems = check_project.check_settings(settings) + check_judges.problems_of(settings, rubric_data)
    problem = calibration.read_grades(Path(folder))[1]
    if problem != "":
        problems.append(problem)
    for problem in problems:
        masking.say(problem)
    if len(problems) > 0:
        masking.say(str(len(problems)) + " problem(s) found.")
        return None
    return settings

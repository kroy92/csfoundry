"""The csfoundryevals command: make a project, check it, show what it would use (cli_doctor.py), sign in, and run its
tests and write their reports (cli_run.py).

csfoundryevals new <folder> [--auth METHOD] makes a project from the template (templates/project): a csfoundryevals.toml
with one agent set up for the chosen sign-in method (every ID and secret as env:NAME), a judge, a tests folder
with two example tests, .env.example (every variable to fill in) and .gitignore. csfoundryevals skills <folder> writes
the skills for AI coding assistants (templates/skills) into a folder.
"""

import re
import shutil
import sys
from pathlib import Path

import csfoundryevals
from csfoundryevals import (
    agents_sdk,
    check_tests,
    checked_project,
    cli_doctor,
    cli_run,
    exit_codes,
    masking,
    preflight,
    project,
    rubrics,
    sign_in_user,
)
from csfoundryevals.sign_in_methods import AUTH_METHODS

TEMPLATE = Path(__file__).resolve().parent / "templates" / "project"
SKILLS_TEMPLATE = Path(__file__).resolve().parent / "templates" / "skills"
PIPELINES_TEMPLATE = Path(__file__).resolve().parent / "templates" / "pipelines"
DIRECT_LINE = ["directline_token_endpoint", "directline_secret"]
# The skills' folders before csfoundry became csfoundryevals. The skills command deletes them, so an assistant
# never sees two sets of skills. A project's own skills stay.
OLD_SKILLS = ["csfoundry-setup", "csfoundry-choose-evals", "csfoundry-explore", "csfoundry-write-tests"]
OLD_SKILLS = OLD_SKILLS + ["csfoundry-run-tests", "csfoundry-automate"]

HELP_TEXT = """csfoundryevals: code-first tests for Copilot Studio agents, judged with the Azure AI Evaluation SDK.
Its old name, csfoundry, runs the same commands.

Commands:
  csfoundryevals --version            show the version
  csfoundryevals new <folder>         make a new project (--auth METHOD: how the agent signs in;
                                      --pipelines: with azure-pipelines.yml)
  csfoundryevals check <folder>       check the settings and the test files for mistakes (nothing is sent anywhere)
      --preflight                     also check the variables, sign-ins and judge a live run needs
  csfoundryevals doctor <folder>      show the versions, each sign-in, and which variables are set
  csfoundryevals signin <folder>      sign in once as each agent's test user (--agent NAME for one agent)
  csfoundryevals run <folder>         run the project's tests with pytest: replays of their recordings
      --live                          talk to the real agents and judges (needs CSFOUNDRYEVALS_LIVE=1)
      --rejudge                       replay the chats, but call the real judges (needs CSFOUNDRYEVALS_LIVE=1)
      --record                        save each test's chats (with --live) or new judge results (with --rejudge)
      --repeat N                      with --live: run each test N times, to find flaky ones
  csfoundryevals report <run folder>  write a finished run's reports again (runs/latest: the newest run)
      --compare <run folder>          compare it with another run, in its share/compare.md
  csfoundryevals builtin-eval <folder> run a test set in Copilot Studio's own evaluation (docs/builtin-eval.md)
  csfoundryevals selftest             run csfoundryevals' own offline tests (in a checkout of its repository)
  csfoundryevals skills <folder>      write the skills for Claude Code, Codex and GitHub Copilot into a folder
"""


def main(words=None):
    """Run the command typed after csfoundryevals and return its exit code."""
    if words is None:
        words = sys.argv[1:]
    # On Windows, printing into a pipe (like a pipeline's log) uses an old code page. Print "?" for the
    # characters it lacks instead of stopping with an error.
    sys.stdout.reconfigure(errors="replace")
    if len(words) == 0:
        print(HELP_TEXT)
        return exit_codes.CONFIG
    command = words[0]
    if command == "--version":
        print("csfoundryevals " + csfoundryevals.__version__)
        return exit_codes.PASSED
    if command == "--help" or command == "-h":
        print(HELP_TEXT)
        return exit_codes.PASSED
    # Each command, and the function that runs it with the words typed after it.
    commands = {
        "new": new_command,
        "check": check_command,
        "doctor": doctor_command,
        "signin": signin_command,
        "run": cli_run.run_command,
        "report": cli_run.report_command,
        "builtin-eval": cli_run.builtin_eval_command,
        "selftest": cli_run.selftest_command,
        "skills": skills_command,
    }
    if command in commands:
        return commands[command](words[1:])
    print("Unknown command: " + command)
    print(HELP_TEXT)
    return exit_codes.CONFIG


def new_command(words):
    """csfoundryevals new <folder> [--auth METHOD] [--pipelines]. Exit code 0 when the project was made, 2 for a
    mistake."""
    if len(words) == 0 or words[0].startswith("--"):
        print("Usage: csfoundryevals new <new project folder> [--auth METHOD] [--pipelines]")
        return exit_codes.CONFIG
    folder = Path(words[0])
    method = "directline_token_endpoint"
    pipelines = False
    number = 1
    while number < len(words):
        if words[number] == "--auth" and number + 1 < len(words):
            method = words[number + 1]
            number = number + 2  # --auth and its method
        elif words[number] == "--pipelines":
            pipelines = True
            number = number + 1
        else:
            print("Usage: csfoundryevals new <new project folder> [--auth METHOD] [--pipelines]")
            return exit_codes.CONFIG
    if method not in AUTH_METHODS:
        masking.say("Unknown sign-in method " + method + ". Known: " + ", ".join(AUTH_METHODS) + ".")
        return exit_codes.CONFIG
    if folder.exists() and any(folder.iterdir()):
        masking.say("The folder " + str(folder) + " is not empty, so nothing was written.")
        return exit_codes.CONFIG

    shutil.copytree(TEMPLATE, folder, dirs_exist_ok=True)
    settings_file = folder / project.SETTINGS_FILE
    text = settings_file.read_text(encoding="utf-8").replace("{agent_settings}", agent_settings(method))
    settings_file.write_text(text, encoding="utf-8")
    (folder / ".env.example").write_text(env_example(text), encoding="utf-8")
    (folder / ".gitignore").write_text(".env\nruns/\n", encoding="utf-8")
    if pipelines:
        (folder / "azure-pipelines.yml").write_text(pipeline_text(text), encoding="utf-8")
        masking.say("Wrote azure-pipelines.yml: a replay on every pull request, and a live run every night.")
    masking.say("Made a csfoundryevals project in " + str(folder) + " (the agent signs in with " + method + ").")
    masking.say("Next: copy .env.example to .env and fill it in, then write your tests in the tests folder.")
    masking.say("Check it with: csfoundryevals check " + str(folder))
    return exit_codes.PASSED


def agent_settings(method):
    """The agent's channel and sign-in settings for a method, with env: names to fill in."""
    lines = []
    if method in DIRECT_LINE:
        lines.append('transport = "directline"')
        if method == "directline_token_endpoint":
            lines.append('token_endpoint = "env:AGENT_TOKEN_ENDPOINT"   # Channels > Native app')
            # The agent's Direct Line region is looked up through its token endpoint.
            lines.append('region = "auto"')
    elif method.startswith("app_"):
        lines.append('transport = "agents_sdk"')
        lines.append('connection_url = "env:AGENT_CONNECTION_URL"   # Channels > App (Agents SDK)')
    else:
        lines.append('transport = "agents_sdk"')
        lines.append('environment_id = "env:AGENT_ENVIRONMENT_ID"   # Settings > Advanced > Metadata')
        lines.append('schema_name = "env:AGENT_SCHEMA_NAME"')
    lines.append('auth = "' + method + '"')
    for key in AUTH_METHODS[method]["needs"]:
        lines.append(key + ' = "env:AGENT_' + key.upper() + '"')
    return "\n".join(lines)


def env_example(text):
    """.env.example: every env:NAME the settings use, once each, with no values."""
    lines = ["# Copy this file to .env in this folder and fill in each value. Never commit .env."]
    for line in text.splitlines():
        # A commented-out setting, like the judge's project, needs no value yet.
        if line.strip().startswith("#"):
            continue
        for name in re.findall(r'= "env:([A-Z0-9_]+)"', line):
            if name + "=" not in lines:
                lines.append(name + "=")
    return "\n".join(lines) + "\n"


def pipeline_text(settings_text):
    """azure-pipelines.yml for a new project: the template, with each variable the settings use named in the live
    steps, because Azure Pipelines gives a script its secret variables only when they are named."""
    lines = []
    for line in env_example(settings_text).splitlines()[1:]:
        name = line.rstrip("=")
        lines.append("                    " + name + ": $(" + name + ")")
    template = (PIPELINES_TEMPLATE / "azure-pipelines.yml").read_text(encoding="utf-8")
    return template.replace("{variables}", "\n".join(lines))


def check_command(words):
    """csfoundryevals check <folder> [--preflight]: list the problems in csfoundryevals.toml, rubrics.toml,
    grades.csv and the test files, and with --preflight also check what a live run needs (variables, sign-ins,
    judge), without opening a chat."""
    if len(words) == 0 or len(words) > 2 or (len(words) == 2 and words[1] != "--preflight"):
        print("Usage: csfoundryevals check <project folder> [--preflight]")
        return exit_codes.CONFIG
    settings = checked_project.read_checked(words[0])
    if settings is None:
        return exit_codes.CONFIG
    folder = Path(words[0])
    problems, files = check_tests.problems_of(folder, settings, rubrics.read_rubrics(folder)[0])
    for problem in problems:
        masking.say(problem)
    if len(problems) > 0:
        masking.say(str(len(problems)) + " problem(s) found in the test files.")
        return exit_codes.CONFIG
    found = str(len(settings["agents"])) + " agent(s), judge " + judge_about(settings)
    masking.say("OK: " + found + ", " + str(files) + " test file(s)")
    if len(words) == 1:
        return exit_codes.PASSED
    return preflight.run_preflight(settings, Path(words[0]).resolve(), sys.stdin.isatty())


def signin_command(words):
    """csfoundryevals signin <folder> [--agent NAME]: sign in once as each agent's test user, and save the sign-in."""
    if len(words) == 0 or (len(words) > 1 and (len(words) != 3 or words[1] != "--agent")):
        print("Usage: csfoundryevals signin <project folder> [--agent NAME]")
        return exit_codes.CONFIG
    settings = checked_project.read_checked(words[0])
    if settings is None:
        return exit_codes.CONFIG
    project.load_env_file(words[0])
    names = list(settings["agents"])
    if len(words) == 3:
        if words[2] not in names:
            masking.say("No agent " + words[2] + " in this project.")
            return exit_codes.CONFIG
        names = [words[2]]
    for name in names:
        agent = project.agent_of(settings, name, Path(words[0]).resolve())
        scopes = user_scopes(agent)
        if len(scopes) == 0:
            masking.say("Agent " + name + " signs in with " + agent["auth"] + ": there is no user sign-in to save.")
            continue
        try:
            # Each scope is its own sign-in (another app), so an agent with SSO may show two device codes.
            for scope in scopes:
                sign_in_user.get_token(agent, scope, True)
        except RuntimeError as error:
            masking.say(str(error))
            return exit_codes.SIGN_IN
        masking.say("Signed in for agent " + name + ". Live runs will use this saved sign-in.")
    return exit_codes.PASSED


def user_scopes(agent):
    """What csfoundryevals signin signs the test user in for: the agent, and with SSO its Token exchange URL."""
    scopes = []
    if agent["auth"].startswith("user_"):
        scopes.append(agents_sdk.token_scope(agent))
    if agent.get("sign_in") == "sso":
        scopes.append(project.get_value(agent["sso_scope"]))
    return scopes


def skills_command(words):
    """csfoundryevals skills <folder>: write the skills for AI coding assistants into a folder. Run it again after an
    upgrade: the skills are written over with the installed version's."""
    if len(words) != 1:
        print("Usage: csfoundryevals skills <folder>")
        return exit_codes.CONFIG
    folder = Path(words[0])
    deleted = 0
    # Claude Code reads .claude/skills; Codex and GitHub Copilot read .agents/skills.
    for tool_folder in [".claude", ".agents"]:
        skills_folder = folder / tool_folder / "skills"
        for name in OLD_SKILLS:
            if (skills_folder / name).is_dir():
                shutil.rmtree(skills_folder / name)
                deleted = deleted + 1
        shutil.copytree(SKILLS_TEMPLATE, skills_folder, dirs_exist_ok=True)
    masking.say("Wrote the skills to " + str(folder / ".claude" / "skills") + " (Claude Code) and")
    masking.say(str(folder / ".agents" / "skills") + " (Codex and GitHub Copilot).")
    if deleted > 0:
        masking.say("Deleted " + str(deleted) + " skill folder(s) with the old csfoundry-* names.")
    masking.say("Next: open " + str(folder.resolve()) + " in one of them and type /csfoundryevals-setup.")
    return exit_codes.PASSED


def judge_about(settings):
    """A few words about the project's judge, like "gpt-4.1-mini", or "none"."""
    if "judge" not in settings:
        return "none"
    return settings["judge"]["deployment"]


def doctor_command(words):
    """csfoundryevals doctor <folder>: what csfoundryevals would use, without calling anything or showing any value.
    Exit code 0: every variable is set; 3: some are not; 2: a mistake."""
    if len(words) != 1:
        print("Usage: csfoundryevals doctor <project folder>")
        return exit_codes.CONFIG
    settings = checked_project.read_checked(words[0])
    if settings is None:
        return exit_codes.CONFIG
    # On a laptop the values come from the project's .env file; a pipeline's own variables win.
    project.load_env_file(words[0])
    return cli_doctor.doctor_report(settings)

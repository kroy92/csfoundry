"""The csfoundry command: make a project, check it, show what it would use, sign in, and run its tests.

csfoundry new <folder> [--auth METHOD] makes a project from the template (templates/project): a csfoundry.toml
with one agent set up for the chosen sign-in method (every ID and secret as env:NAME), a judge, a tests folder
with two example tests, .env.example (every variable to fill in) and .gitignore. csfoundry skills <folder> writes
the skills for AI coding assistants (templates/skills) into a folder.
"""

import os
import platform
import re
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import csfoundry
from csfoundry import (
    agents_sdk,
    check_judges,
    check_project,
    exit_codes,
    masking,
    preflight,
    project,
    rubrics,
    sign_in_user,
)
from csfoundry.check_project import AUTH_METHODS, SIGN_IN

TEMPLATE = Path(__file__).resolve().parent / "templates" / "project"
SKILLS_TEMPLATE = Path(__file__).resolve().parent / "templates" / "skills"
DIRECT_LINE = ["directline_token_endpoint", "directline_secret"]
PACKAGES = ["azure-ai-evaluation", "microsoft-agents-copilotstudio-client", "msal", "azure-identity"]
# What the judge's or Dataverse's auth signs in with.
SERVICE_CREDENTIALS = {
    "azure_cli": "azure-identity AzureCliCredential (the account of az login)",
    "managed_identity": "azure-identity ManagedIdentityCredential",
    "azure_pipelines": "azure-identity AzurePipelinesCredential",
    "api_key": "an API key",
}

HELP_TEXT = """csfoundry: code-first tests for Copilot Studio agents, judged with the Azure AI Evaluation SDK.

Commands:
  csfoundry --version            show the version
  csfoundry new <folder>         make a new project (--auth METHOD: how the agent signs in)
  csfoundry check <folder>       check csfoundry.toml for mistakes (nothing is sent anywhere)
      --preflight                also check the variables, sign-ins and judge a live run needs
  csfoundry doctor <folder>      show the versions, each sign-in, and which variables are set
  csfoundry signin <folder>      sign in once as each agent's test user (--agent NAME for one agent)
  csfoundry run <folder>         run the project's tests with pytest: replays of their recordings
      --live                     talk to the real agents and judges (needs CSFOUNDRY_LIVE=1)
      --rejudge                  replay the chats, but call the real judges (needs CSFOUNDRY_LIVE=1)
      --record                   save each test's chats (with --live) or new judge results (with --rejudge)
      --repeat N                 with --live: run each test N times, to find flaky ones
  csfoundry skills <folder>      write the skills for Claude Code, Codex and GitHub Copilot into a folder
"""


def main(words=None):
    """Run the command typed after csfoundry and return its exit code."""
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
        print("csfoundry " + csfoundry.__version__)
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
        "run": run_command,
        "skills": skills_command,
    }
    if command in commands:
        return commands[command](words[1:])
    print("Unknown command: " + command)
    print(HELP_TEXT)
    return exit_codes.CONFIG


def new_command(words):
    """csfoundry new <folder> [--auth METHOD]. Exit code 0 when the project was made, 2 for a mistake."""
    if len(words) == 3 and words[1] == "--auth":
        folder = Path(words[0])
        method = words[2]
    elif len(words) == 1:
        folder = Path(words[0])
        method = "directline_token_endpoint"
    else:
        print("Usage: csfoundry new <new project folder> [--auth METHOD]")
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
    masking.say("Made a csfoundry project in " + str(folder) + " (the agent signs in with " + method + ").")
    masking.say("Next: copy .env.example to .env and fill it in, then write your tests in the tests folder.")
    masking.say("Check it with: csfoundry check " + str(folder))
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


def load_checked(folder):
    """Read and check a project's csfoundry.toml, printing every problem. Gives back the settings or None."""
    settings, problem = project.read_project(folder)
    if settings is None:
        masking.say(problem)
        return None
    rubric_data, problem = rubrics.read_rubrics(folder)
    if problem != "":
        masking.say(problem)
        return None
    problems = check_project.check_settings(settings) + check_judges.problems_of(settings, rubric_data)
    for problem in problems:
        masking.say(problem)
    if len(problems) > 0:
        masking.say(str(len(problems)) + " problem(s) found.")
        return None
    return settings


def check_command(words):
    """csfoundry check <folder> [--preflight]: list the problems in csfoundry.toml, and with --preflight also
    check what a live run needs (variables, sign-ins, judge), without opening a chat."""
    if len(words) == 0 or len(words) > 2 or (len(words) == 2 and words[1] != "--preflight"):
        print("Usage: csfoundry check <project folder> [--preflight]")
        return exit_codes.CONFIG
    settings = load_checked(words[0])
    if settings is None:
        return exit_codes.CONFIG
    masking.say("OK: " + str(len(settings["agents"])) + " agent(s), judge " + judge_about(settings))
    if len(words) == 1:
        return exit_codes.PASSED
    return preflight.run_preflight(settings, Path(words[0]).resolve(), sys.stdin.isatty())


def signin_command(words):
    """csfoundry signin <folder> [--agent NAME]: sign in once as each agent's test user, and save the sign-in."""
    if len(words) == 0 or (len(words) > 1 and (len(words) != 3 or words[1] != "--agent")):
        print("Usage: csfoundry signin <project folder> [--agent NAME]")
        return exit_codes.CONFIG
    settings = load_checked(words[0])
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
    """What csfoundry signin signs the test user in for: the agent, and with SSO its Token exchange URL."""
    scopes = []
    if agent["auth"].startswith("user_"):
        scopes.append(agents_sdk.token_scope(agent))
    if agent.get("sign_in") == "sso":
        scopes.append(project.get_value(agent["sso_scope"]))
    return scopes


def run_command(words):
    """csfoundry run <folder> [--live | --rejudge] [--record] [--repeat N]: run the project's tests with pytest.
    Gives back pytest's exit code, which csfoundry's pytest plugin sets (exit_codes.py)."""
    if len(words) == 0 or words[0].startswith("--"):
        print("Usage: csfoundry run <project folder> [--live | --rejudge] [--record] [--repeat N]")
        return exit_codes.CONFIG
    number = 1
    while number < len(words):
        if words[number] == "--repeat" and number + 1 < len(words) and words[number + 1].isdigit():
            number = number + 2  # --repeat and its number
        elif words[number] in ["--live", "--rejudge", "--record"]:
            number = number + 1
        else:
            message = "Unknown option " + words[number] + ". csfoundry run knows --live, --rejudge, --record"
            print(message + " and --repeat N.")
            return exit_codes.CONFIG
    # pytest runs in a process of its own, so it loads csfoundry's plugin itself (this process has already
    # imported csfoundry). The folder's pytest.ini makes it pytest's root, where the plugin finds csfoundry.toml.
    finished = subprocess.run([sys.executable, "-m", "pytest"] + words)
    return finished.returncode


def skills_command(words):
    """csfoundry skills <folder>: write the skills for AI coding assistants into a folder. Run it again after an
    upgrade: the skills are written over with the installed version's."""
    if len(words) != 1:
        print("Usage: csfoundry skills <folder>")
        return exit_codes.CONFIG
    folder = Path(words[0])
    # Claude Code reads .claude/skills; Codex and GitHub Copilot read .agents/skills.
    for tool_folder in [".claude", ".agents"]:
        shutil.copytree(SKILLS_TEMPLATE, folder / tool_folder / "skills", dirs_exist_ok=True)
    masking.say("Wrote the skills to " + str(folder / ".claude" / "skills") + " (Claude Code) and")
    masking.say(str(folder / ".agents" / "skills") + " (Codex and GitHub Copilot).")
    masking.say("Next: open " + str(folder.resolve()) + " in one of them and type /csfoundry-setup.")
    return exit_codes.PASSED


def judge_about(settings):
    """A few words about the project's judge, like "gpt-4.1-mini", or "none"."""
    if "judge" not in settings:
        return "none"
    return settings["judge"]["deployment"]


def doctor_command(words):
    """csfoundry doctor <folder>: what csfoundry would use, without calling anything or showing any value.
    Exit code 0: every variable is set; 3: some are not; 2: a mistake."""
    if len(words) != 1:
        print("Usage: csfoundry doctor <project folder>")
        return exit_codes.CONFIG
    settings = load_checked(words[0])
    if settings is None:
        return exit_codes.CONFIG
    # On a laptop the values come from the project's .env file; a pipeline's own variables win.
    project.load_env_file(words[0])

    masking.say(versions_line())
    for name in settings["agents"]:
        agent_report(name, settings["agents"][name])
    for table in ["judge", "dataverse"]:
        if table in settings:
            sign_in = settings[table].get("auth", "azure_cli")
            masking.say(table.capitalize() + ": sign-in " + sign_in + ": " + SERVICE_CREDENTIALS[sign_in])
            report_variables(project.service_variables(settings[table]))
    missing = project.not_set(project.variables_of(settings))
    if len(missing) > 0:
        masking.say(str(len(missing)) + " environment variable(s) not set: add them to the project's .env file")
        masking.say("or to the pipeline's variables.")
        return exit_codes.SIGN_IN
    masking.say("Every environment variable the project names is set.")
    return exit_codes.PASSED


def versions_line():
    """The versions of csfoundry, Python and the packages that talk to agents, judges and Entra ID."""
    line = "csfoundry " + csfoundry.__version__ + " · Python " + platform.python_version()
    for package in PACKAGES:
        line = line + " · " + package + " " + version(package)
    return line


def agent_report(name, agent):
    """Print an agent's channel and sign-in, and whether each of its variables is set."""
    method = agent["auth"]
    masking.say("Agent " + name + ": transport " + agent["transport"])
    masking.say("  sign-in " + method + ": " + AUTH_METHODS[method]["uses"])
    if method.startswith("user_"):
        masking.say("  the app registration needs the delegated permission CopilotStudio.Copilots.Invoke")
    if method.startswith("app_"):
        masking.say("  the app registration needs the application permission CopilotStudio.Copilots.Invoke")
    if agent.get("sign_in") in SIGN_IN:
        masking.say("  sign-in cards: " + SIGN_IN[agent["sign_in"]]["uses"])
    report_variables(project.agent_variables(agent))


def report_variables(names):
    """Say for each variable whether it is set, never its value."""
    for name in names:
        if os.environ.get(name):
            masking.say("  " + name + ": set")
        else:
            masking.say("  " + name + ": not set")

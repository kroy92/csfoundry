"""csfoundryevals doctor's report: the versions, each agent's channel and sign-in, the judge's and Dataverse's sign-ins,
and whether each variable is set, never its value. cli.py reads and checks the settings first."""

import os
import platform
from importlib.metadata import version

import csfoundryevals
from csfoundryevals import exit_codes, masking, project
from csfoundryevals.sign_in_methods import AUTH_METHODS, SIGN_IN

PACKAGES = ["azure-ai-evaluation", "microsoft-agents-copilotstudio-client", "msal", "azure-identity"]
# What the judge's or Dataverse's auth signs in with.
SERVICE_CREDENTIALS = {
    "azure_cli": "azure-identity AzureCliCredential (the account of az login)",
    "managed_identity": "azure-identity ManagedIdentityCredential",
    "azure_pipelines": "azure-identity AzurePipelinesCredential",
    "api_key": "an API key",
}


def doctor_report(settings):
    """Print what csfoundryevals would use. Gives back 0 when every variable is set, else 3."""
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
    """The versions of csfoundryevals, Python and the packages that talk to agents, judges and Entra ID."""
    line = "csfoundryevals " + csfoundryevals.__version__ + " · Python " + platform.python_version()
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

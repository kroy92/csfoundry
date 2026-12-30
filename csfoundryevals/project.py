"""Find a csfoundryevals project, read its csfoundryevals.toml, and turn env:NAME settings into values.

A project is a folder with a csfoundryevals.toml file. A project made before csfoundry became csfoundryevals has
csfoundry.toml instead, which works just the same, and the messages then name it. Its IDs, addresses and secrets
are written as env:NAME: the value comes from the environment variable NAME. On a laptop those variables come from
the project's .env file; in a pipeline they come from the pipeline's variables.
"""

import os
import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from dotenv import load_dotenv

from csfoundryevals import masking

SETTINGS_FILE = "csfoundryevals.toml"
# The settings file's name before csfoundry became csfoundryevals. A project that has it still works.
OLD_SETTINGS_FILE = "csfoundry.toml"
# The settings file the run uses, for the messages (read_project sets it).
FOUND = {"settings_file": SETTINGS_FILE}
# pip installs csfoundryevals as a new package, so the old csfoundry package (0.2.0 or older) can stay beside it.
# Its own pytest plugin would then load too, with the same options.
OLD_PACKAGE = "setup: pip still has the old csfoundry package beside csfoundryevals. Run "
OLD_PACKAGE = OLD_PACKAGE + "pip uninstall -y csfoundry csfoundryevals, then install csfoundryevals again."
# Environment variables a sign-in reads by itself, although no setting names them.
READ_BY_ITSELF = {
    "app_azure_pipelines": ["SYSTEM_ACCESSTOKEN"],
    "azure_pipelines": ["SYSTEM_ACCESSTOKEN"],
    "app_workload_identity": ["AZURE_FEDERATED_TOKEN_FILE"],
}


def settings_file_in(folder):
    """The settings file in folder: csfoundryevals.toml, or an old project's csfoundry.toml. None if there is
    neither."""
    for name in [SETTINGS_FILE, OLD_SETTINGS_FILE]:
        if (Path(folder) / name).is_file():
            return name
    return None


def settings_name():
    """The name of the settings file the run uses, for the messages: csfoundryevals.toml, or csfoundry.toml."""
    return FOUND["settings_file"]


def old_package_installed():
    """True when pip still has the old csfoundry package beside csfoundryevals."""
    try:
        version("csfoundry")
    except PackageNotFoundError:
        return False
    return True


def find_project(folder):
    """The folder with csfoundryevals.toml (or the old csfoundry.toml): folder itself or the nearest one above it.
    None if there is none."""
    folder = Path(folder).resolve()
    places = [folder]
    for parent in folder.parents:
        places.append(parent)
    for place in places:
        if settings_file_in(place) is not None:
            return place
    return None


def read_project(folder):
    """Read the settings file in folder. Gives back (settings, problem); problem is "" when the file could be
    read."""
    name = settings_file_in(folder)
    if name is None:
        return None, "There is no " + SETTINGS_FILE + " in " + str(folder) + ". Make a project with csfoundryevals new."
    FOUND["settings_file"] = name
    try:
        with open(Path(folder) / name, "rb") as file:
            return tomllib.load(file), ""
    except tomllib.TOMLDecodeError as error:
        return None, name + ": " + str(error)


def agent_of(settings, name, folder):
    """One agent's settings as a dictionary, with its name and the project's folder added."""
    agent = dict(settings["agents"][name])
    agent["name"] = name
    agent["folder"] = str(folder)
    return agent


def load_env_file(folder):
    """Read the .env file in folder, if there is one. Variables that are already set keep their value."""
    env_file = Path(folder) / ".env"
    if not env_file.is_file():
        return False
    load_dotenv(env_file, override=False)
    return True


def get_value(text):
    """Turn "env:NAME" into the value of environment variable NAME. Any other text is given back as it is."""
    if not text.startswith("env:"):
        return text
    # The messages name the variable, never a value.
    name = text[4:]
    value = os.environ.get(name)
    if value is None:
        raise RuntimeError(
            "setup: the environment variable " + name + " is not set. Add it to the project's .env file "
            "or to the pipeline's variables."
        )
    if value.strip() == "":
        raise RuntimeError("setup: the environment variable " + name + " is empty.")
    return value


def get_secret(text):
    """Like get_value, but the value is also hidden from everything printed or saved from now on."""
    value = get_value(text)
    masking.hide(value, "<secret>")
    return value


def hide_test_users(settings):
    """Hide each agent's test user (its user setting), and the values of the variables in [privacy] hide_names
    (like a test user's display name), from everything printed or saved."""
    for name in settings.get("agents", {}):
        agent = settings["agents"][name]
        # The maker who runs Copilot Studio's own evaluation (csfoundryevals builtin-eval) is hidden too.
        for user in [agent.get("user", ""), agent.get("builtin_eval", {}).get("user", "")]:
            if user.startswith("env:") and os.environ.get(user[4:]):
                masking.hide(os.environ[user[4:]], "<test user>")
    for variable in settings.get("privacy", {}).get("hide_names", []):
        if os.environ.get(variable):
            masking.hide(os.environ[variable], "<test user>")


def env_names(table):
    """The environment variables a table names with env:NAME, in its order."""
    names = []
    for key in table:
        value = table[key]
        if isinstance(value, str) and value.startswith("env:"):
            names.append(value[4:])
    return names


def agent_variables(agent):
    """An agent's variables: the ones it names, and the ones its sign-in reads by itself."""
    return env_names(agent) + READ_BY_ITSELF.get(agent.get("auth", ""), [])


def service_variables(table):
    """The variables of the judge or Dataverse, and the ones its sign-in reads by itself."""
    return env_names(table) + READ_BY_ITSELF.get(table.get("auth", "azure_cli"), [])


def variables_of(settings, agent_names=None, services=None):
    """Every variable the project uses, each once, in the order they are named. With agent_names, only those
    agents' variables, and with services (like ["dataverse"]) only those of Dataverse and Application Insights;
    the judges' always."""
    names = []
    for name in settings.get("agents", {}):
        if agent_names is None or name in agent_names:
            names = names + agent_variables(settings["agents"][name])
    for table in ["judge", "dataverse", "content_safety", "app_insights"]:
        if table not in settings:
            continue
        if services is not None and table in ["dataverse", "app_insights"] and table not in services:
            continue
        names = names + service_variables(settings[table])
    for name in settings.get("judges", {}):
        names = names + service_variables(settings["judges"][name])
    unique = []
    for name in names:
        if name not in unique:
            unique.append(name)
    return unique


def not_set(names):
    """The variables in names that are not set (or set to nothing)."""
    missing = []
    for name in names:
        if not os.environ.get(name):
            missing.append(name)
    return missing

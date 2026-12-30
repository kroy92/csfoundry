"""csfoundryevals' old name, csfoundry, still works: a project made with csfoundry 0.2.0 or older keeps its
csfoundry.toml, its "import csfoundry as cf", the csfoundry command and the CSFOUNDRY_LIVE switch."""

import subprocess
import sys
import tomllib
from importlib.metadata import PackageNotFoundError
from pathlib import Path

import pytest
from plugin_fakes import RECORDING, TEST_TEXT, add_recording, make_project

import csfoundry
import csfoundryevals
from csfoundryevals import check_project, cli, project, pytest_plugin, run, sign_in_user

FOLDER = Path(__file__).resolve().parent.parent
# An old project's test file: the old import, a test that replays its recording, and a test that starts an agent
# the project lacks.
OLD_TEST_TEXT = TEST_TEXT.replace("import csfoundryevals as cf", "import csfoundry as cf")
OLD_TEST_TEXT = OLD_TEST_TEXT + '\n\ndef test_an_agent_the_project_lacks():\n    cf.start("nope")\n'


def test_an_old_project_is_found_read_and_named(tmp_path, monkeypatch):
    # read_project keeps the file's name for the messages; monkeypatch puts the new name back after this test.
    monkeypatch.setitem(project.FOUND, "settings_file", project.SETTINGS_FILE)
    (tmp_path / "csfoundry.toml").write_text("schema = 2\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    assert project.find_project(tmp_path / "tests") == tmp_path.resolve()
    settings, problem = project.read_project(tmp_path)
    assert settings == {"schema": 2}
    assert problem == ""
    assert project.settings_name() == "csfoundry.toml"
    assert "csfoundry.toml: needs schema = 1" in check_project.check_settings(settings)


def test_the_new_settings_file_wins_when_a_folder_has_both(tmp_path):
    (tmp_path / "csfoundry.toml").write_text("schema = 1\n", encoding="utf-8")
    assert project.settings_file_in(tmp_path) == "csfoundry.toml"
    (tmp_path / "csfoundryevals.toml").write_text("schema = 1\n", encoding="utf-8")
    assert project.settings_file_in(tmp_path) == "csfoundryevals.toml"


def test_the_old_import_gives_the_same_steps_checks_and_judges():
    assert csfoundry.__version__ == csfoundryevals.__version__
    assert csfoundry.__all__ == csfoundryevals.__all__
    for name in csfoundryevals.__all__:
        assert getattr(csfoundry, name) is getattr(csfoundryevals, name), name


def test_python_m_csfoundry_runs_the_same_command():
    finished = subprocess.run([sys.executable, "-m", "csfoundry", "--version"], capture_output=True, text=True)
    assert finished.returncode == 0
    assert finished.stdout.strip() == "csfoundryevals " + csfoundryevals.__version__


def test_the_old_live_switch_still_allows_a_live_run(monkeypatch):
    options = {"live": True, "rejudge": False, "record": False, "repeat": 1}
    monkeypatch.delenv("CSFOUNDRYEVALS_LIVE", raising=False)
    monkeypatch.setenv("CSFOUNDRY_LIVE", "1")
    assert run.mode_of(options) == ("live", "")
    monkeypatch.delenv("CSFOUNDRY_LIVE")
    mode, problem = run.mode_of(options)
    assert mode == ""
    assert "it needs CSFOUNDRYEVALS_LIVE=1 as well as --live" in problem


def test_saved_sign_ins_stay_in_the_old_folder(monkeypatch, tmp_path):
    # Sign-ins saved before the rename are in csfoundry's folder, so csfoundryevals keeps using it.
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    path = sign_in_user.cache_path(tmp_path / "hr", "quiz", "learner@contoso.com")
    assert path.parent == tmp_path / "local" / "csfoundry" / "sign-ins"
    # Without LOCALAPPDATA (Linux and macOS), the folder is .csfoundry in the home folder.
    monkeypatch.delenv("LOCALAPPDATA")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    path = sign_in_user.cache_path(tmp_path / "hr", "quiz", "learner@contoso.com")
    assert path.parent == tmp_path / "home" / ".csfoundry" / "sign-ins"


def test_the_skills_command_deletes_only_the_old_skill_folders(tmp_path, capsys):
    for tool_folder in [".claude", ".agents"]:
        skills_folder = tmp_path / tool_folder / "skills"
        (skills_folder / "csfoundry-setup").mkdir(parents=True)
        (skills_folder / "csfoundry-setup" / "SKILL.md").write_text("the old skill", encoding="utf-8")
        (skills_folder / "my-own-skill").mkdir()
    assert cli.main(["skills", str(tmp_path)]) == 0
    assert "Deleted 2 skill folder(s) with the old csfoundry-* names." in capsys.readouterr().out
    for tool_folder in [".claude", ".agents"]:
        skills_folder = tmp_path / tool_folder / "skills"
        assert not (skills_folder / "csfoundry-setup").exists()
        assert (skills_folder / "my-own-skill").is_dir()
        assert (skills_folder / "csfoundryevals-setup" / "SKILL.md").is_file()


def test_the_package_has_both_commands_and_both_names():
    settings = tomllib.loads((FOLDER / "pyproject.toml").read_text(encoding="utf-8"))
    commands = {"csfoundryevals": "csfoundryevals.cli:main", "csfoundry": "csfoundryevals.cli:main"}
    assert settings["project"]["scripts"] == commands
    assert settings["tool"]["setuptools"]["packages"] == ["csfoundryevals", "csfoundry"]


def old_version(name):
    """Stands in for pip's records, where the old csfoundry 0.2.0 is still installed."""
    if name == "csfoundry":
        return "0.2.0"
    raise PackageNotFoundError(name)


def test_a_run_stops_when_pip_still_has_the_old_package(monkeypatch, capsys):
    assert not project.old_package_installed()
    monkeypatch.setattr(project, "version", old_version)
    assert project.old_package_installed()
    # Its own pytest plugin would load too, so the run stops before pytest reads its options.
    with pytest.raises(SystemExit) as stopped:
        pytest_plugin.pytest_addoption(None)
    assert stopped.value.code == 2
    assert "pip uninstall -y csfoundry csfoundryevals" in capsys.readouterr().out


def test_an_old_project_runs_as_before(pytester):
    folder = make_project(pytester, OLD_TEST_TEXT)
    (folder / "csfoundryevals.toml").rename(folder / "csfoundry.toml")
    add_recording(folder, RECORDING)
    result = pytester.runpytest_subprocess()
    assert result.ret == 2
    result.assert_outcomes(passed=1, failed=1)
    # The message names the settings file the project really has.
    result.stdout.fnmatch_lines(["*setup: csfoundry.toml has no agent nope (its agents: helper)*"])

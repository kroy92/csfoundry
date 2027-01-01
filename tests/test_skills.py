"""The skills for AI coding assistants. They ship inside csfoundryevals (csfoundryevals/templates/skills), and
csfoundryevals skills <folder> writes them where Claude Code (.claude/skills), and Codex and GitHub Copilot
(.agents/skills), read them. This repository keeps those two copies too, made with csfoundryevals skills ., and
the maintainers' own skill, which is not shipped."""

import re
from pathlib import Path

import csfoundryevals
from csfoundryevals import cli, judges, rubrics

FOLDER = Path(__file__).resolve().parent.parent
# In the order a team uses them.
SKILLS = ["csfoundryevals-setup", "csfoundryevals-choose-checks", "csfoundryevals-explore"]
SKILLS = SKILLS + ["csfoundryevals-write-tests", "csfoundryevals-run-tests", "csfoundryevals-automate"]
# Maintainers use this one in the source checkout. It is not shipped, so it lives only in this repository's
# .claude/skills and .agents/skills, and both copies are changed the same way by hand.
MAINTAINER_SKILLS = ["csfoundryevals-fix-loop"]
MAINTAINER_FOLDER = FOLDER / ".claude" / "skills"


def every_skill():
    """Each skill as [the folder it is written in, its name]: the shipped ones, then the maintainers'."""
    found = []
    for name in SKILLS:
        found.append([cli.SKILLS_TEMPLATE, name])
    for name in MAINTAINER_SKILLS:
        found.append([MAINTAINER_FOLDER, name])
    return found


def skill_names(skills_folder):
    """The names of the skill folders in a skills folder, in alphabetical order."""
    names = []
    for path in sorted(skills_folder.iterdir()):
        names.append(path.name)
    return names


def skill_text(skills_folder, name):
    """The SKILL.md of one skill."""
    return (skills_folder / name / "SKILL.md").read_text(encoding="utf-8")


def front_matter(text):
    """The lines between the two --- lines at the top of a SKILL.md, as {key: value}."""
    lines = text.splitlines()
    assert lines[0] == "---"
    fields = {}
    for line in lines[1:]:
        if line == "---":
            return fields
        key, value = line.split(": ", 1)
        fields[key] = value
    raise AssertionError("The front matter has no closing ---")


def test_the_package_holds_the_skills():
    assert skill_names(cli.SKILLS_TEMPLATE) == sorted(SKILLS)
    # pyproject.toml's package-data must list them, or an installed csfoundryevals would lack them.
    assert '"templates/skills/*/*"' in (FOLDER / "pyproject.toml").read_text(encoding="utf-8")


def test_each_skill_has_its_name_and_a_description():
    for folder, name in every_skill():
        fields = front_matter(skill_text(folder, name))
        assert fields["name"] == name
        # The tools pick a skill by its description; the Agent Skills format allows 1,024 characters.
        assert 0 < len(fields["description"]) <= 1024


def test_each_skill_hands_over_to_real_skills():
    # Each skill ends by naming the next skills in bold. A misspelt name would send the assistant nowhere.
    for folder, name in every_skill():
        ending = skill_text(folder, name).split("## When you finish")[1]
        parts = ending.split("**")
        assert len(parts) > 1
        for index in range(1, len(parts), 2):
            assert parts[index] in SKILLS


# The rubrics csfoundryevals new writes into every project, which a skill may name like a built-in judge.
READY_MADE_RUBRICS = rubrics.names(rubrics.read_rubrics(cli.TEMPLATE)[0])


def test_every_name_a_skill_uses_is_real():
    # A step, check, judge or command that a skill names but csfoundryevals lacks would send the assistant astray.
    for folder, name in every_skill():
        text = skill_text(folder, name)
        for used in re.findall(r"cf\.([a-z_]+)\(", text):
            assert used in csfoundryevals.__all__, name + " uses cf." + used
        for used in re.findall(r"`(expect_[a-z_]+)", text):
            assert used in csfoundryevals.__all__, name + " names " + used
        for used in re.findall(r'cf\.judge\(chat, "([a-z_]+)"', text):
            assert used in judges.JUDGES or used in READY_MADE_RUBRICS, name + " asks judge " + used
        for used in re.findall(r"csfoundryevals ([a-z]+) <folder>", text):
            assert "csfoundryevals " + used + " <folder>" in cli.HELP_TEXT, name + " runs csfoundryevals " + used


def test_every_judge_in_the_write_skill_is_real():
    # The write skill's table names every judge in backticks, between its "| Kind |" header and step 7.
    table = skill_text(cli.SKILLS_TEMPLATE, "csfoundryevals-write-tests").split("| Kind |")[1].split("7. ")[0]
    named = []
    for line in table.splitlines()[2:]:
        # The table sits inside a numbered step, so its rows start with spaces.
        row = line.strip()
        if row.startswith("|"):
            for word in re.findall(r"`([a-z_0-9]+)`", row.split("|")[2]):
                named.append(word)
    assert sorted(named) == sorted(judges.JUDGES)


def test_every_judge_the_choose_skill_picks_is_real():
    # The choose skill's evidence table names judges and rubrics in its third column, between its "| Shape |"
    # header and step 5. A misspelt one would send the assistant to a judge csfoundryevals lacks.
    table = skill_text(cli.SKILLS_TEMPLATE, "csfoundryevals-choose-checks").split("| Shape |")[1].split("5. ")[0]
    named = []
    for line in table.splitlines()[2:]:
        row = line.strip()
        if row.startswith("|"):
            for word in re.findall(r"`([a-z_0-9]+)`", row.split("|")[3]):
                named.append(word)
    assert len(named) > 20
    for word in named:
        assert word in judges.JUDGES or word in READY_MADE_RUBRICS, "the choose skill picks " + word


def test_csfoundry_skills_writes_them_for_every_tool(tmp_path, capsys):
    folder = tmp_path / "agent-tests"
    assert cli.main(["skills", str(folder)]) == 0
    assert "/csfoundryevals-setup" in capsys.readouterr().out
    for tool_folder in [".claude", ".agents"]:
        for name in SKILLS:
            assert skill_text(folder / tool_folder / "skills", name) == skill_text(cli.SKILLS_TEMPLATE, name)
    # Again, like after an upgrade: the skills are simply written over.
    assert cli.main(["skills", str(folder)]) == 0


def test_csfoundry_skills_needs_one_folder(capsys):
    assert cli.main(["skills"]) == 2
    assert "Usage: csfoundryevals skills <folder>" in capsys.readouterr().out


def test_this_repository_has_the_same_skills():
    # After changing a skill in csfoundryevals/templates/skills, "csfoundryevals skills ." updates these copies.
    for tool_folder in [".claude", ".agents"]:
        skills_folder = FOLDER / tool_folder / "skills"
        assert skill_names(skills_folder) == sorted(SKILLS + MAINTAINER_SKILLS)
        for name in SKILLS:
            assert skill_text(skills_folder, name) == skill_text(cli.SKILLS_TEMPLATE, name)
        # The maintainers' skill is not in the package, and its two copies match.
        for name in MAINTAINER_SKILLS:
            assert skill_text(skills_folder, name) == skill_text(MAINTAINER_FOLDER, name)

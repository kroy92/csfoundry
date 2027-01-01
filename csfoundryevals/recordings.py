"""Recordings: what each test's chats were, saved masked, so pytest can replay the test later without calling
anything. Its judge results and Dataverse reads are saved with them.

A test's recording is recordings/<test file>/<test>.json in the project:
    {"test": "tests/test_policy.py::test_cancel_window",
     "chats": [{"agent": "policy", "seed": 1234, "turns": [turn, ...]}],
     "judged": [judge result, ...], "dataverse": [rows, ...]}
Each turn is {"note": "type 'Hi'", "sent": activity or None, "replies": [activity, ...]}.
"""

import json
import re
from datetime import date
from pathlib import Path

from csfoundryevals import masking


def path_of(folder, test_name):
    """The recording of a test, like recordings/test_policy/test_cancel_window.json in the project folder."""
    file_part, test_part = test_name.split("::", 1)
    # A test's name can hold characters a file name can't, like ":" or "/" in its parameters.
    file_name = re.sub(r"[^A-Za-z0-9_.\[\]-]", "_", test_part) + ".json"
    return Path(folder) / "recordings" / Path(file_part).stem / file_name


def load(path):
    """A test's saved recording, or None when it has none yet."""
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def save(path, record):
    """Save a test's chats, judge results and Dataverse reads as its recording, masked. In a rejudge the record
    holds the test's old recording: then only the judge results are new, and the chats and Dataverse reads are
    saved exactly as they were."""
    if record["recording"] is None:
        chats = []
        for chat in record["chats"]:
            saved_chat = {"agent": chat["agent"]["name"], "seed": chat["seed"], "turns": chat["turns"]}
            saved_chat["locale"] = chat.get("locale", "")
            if len(chat.get("variables", {})) > 0:
                saved_chat["variables"] = chat["variables"]
            chats.append(saved_chat)
        saved = {"test": record["name"], "chats": chats, "judged": record["judged"], "dataverse": record["dataverse"]}
        saved["captured_on"] = date.today().isoformat()
        record["captured_on"] = saved["captured_on"]
        if len(record.get("app_insights", [])) > 0:
            saved["app_insights"] = record["app_insights"]
        saved = masking.mask_data(saved)
    else:
        saved = dict(record["recording"])
        saved["judged"] = masking.mask_data(record["judged"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(saved, file, indent=1, ensure_ascii=False)
        file.write("\n")

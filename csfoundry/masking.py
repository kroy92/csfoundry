"""Hide secrets, test users, tokens, e-mail addresses and IDs before anything is printed or saved."""

import json
import re

# Patterns for things that must never be shown.
# A GUID looks like 1f6c2a4e-8b3d-4c1a-9e2f-0a1b2c3d4e5f.
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
# A sign-in token (JWT) is three parts joined by dots, and the first part always starts with "eyJ".
TOKEN = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# A chat member's id can carry a key after "@", like <id>@AbC123... with 84 letters and digits (seen in the
# transcript an agent attaches when it hands a chat over).
KEY_AFTER_AT = re.compile(r"@[A-Za-z0-9_-]{40,}")

# Keys whose values are dropped completely from saved data: aadObjectId is a user's Entra ID, and sasUrl is
# the secure address on a sign-in card where anyone could post a token for the user.
DROP_KEYS = ["aadObjectId", "sasUrl"]

# Values we were told to hide (secrets, test users' names), each with the label shown instead.
HIDDEN_VALUES = []

# Each different ID gets a short name, <id-1>, <id-2>, ..., so a saved chat still shows which IDs match.
ALIASES = {}
# An ID's short name, like <id-12>. Its number depends on the order a run hid IDs in.
ID_NAME = re.compile(r"<id-[0-9]+>")


def start_fresh():
    """Forget the hidden values and ID names (used at the start of a run and in tests)."""
    HIDDEN_VALUES.clear()
    ALIASES.clear()


def hide(value, label):
    """Remember a value that must never be shown. mask_text will write label instead."""
    if value != "" and [value, label] not in HIDDEN_VALUES:
        HIDDEN_VALUES.append([value, label])


def alias(value):
    """The short name for an ID, for example <id-1>. The same ID always gets the same name."""
    if value not in ALIASES:
        ALIASES[value] = "<id-" + str(len(ALIASES) + 1) + ">"
    return ALIASES[value]


def guid_alias(match):
    # re.sub calls this for every GUID it finds. GUIDs are compared in small letters.
    return alias(match.group(0).lower())


def mask_text(text):
    """Return text with secrets, test users, tokens, e-mail addresses and GUIDs hidden."""
    for value, label in HIDDEN_VALUES:
        text = text.replace(value, label)
    text = TOKEN.sub("<token>", text)
    text = EMAIL.sub("<email>", text)
    text = KEY_AFTER_AT.sub("@<key>", text)
    text = GUID.sub(guid_alias, text)
    return text


def comparable(data):
    """Masked data as text that a replay compares with its recording. An ID's short name depends on the order a run
    hid IDs in, which a replay doesn't repeat, so each hidden ID is just <id> here."""
    text = json.dumps(mask_data(data), sort_keys=True, ensure_ascii=False)
    return ID_NAME.sub("<id>", text)


def mask_data(data):
    """Return a masked copy of data read from JSON (dictionaries, lists, text, numbers)."""
    if isinstance(data, str):
        return mask_text(data)

    if isinstance(data, list):
        masked = []
        for item in data:
            masked.append(mask_data(item))
        return masked

    if isinstance(data, dict):
        masked = {}
        for key in data:
            if key in DROP_KEYS:
                continue
            masked[key] = mask_data(data[key])
        return masked

    # Numbers, True/False and None need no masking.
    return data


def say(text):
    """Print text with everything secret hidden. Use this instead of print."""
    print(mask_text(text))

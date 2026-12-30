"""Files a test attaches to a message, as a chat window sends them: cf.send(chat, text, files=["files/a.txt"]).

Each file goes into the message's attachments with its content as a data: address, the Bot Framework's way to
carry a file inside a message. The Agents SDK sends the message like that. Copilot Studio refuses data: addresses
that come through Direct Line, so directline.py uploads the files instead, as Web Chat does.

A chat's turns and recordings never keep a file: only its name, type, size and sha256 (a fingerprint that changes
when the file changes), so a replay can tell that a test now sends another file.
"""

import base64
import hashlib
from pathlib import Path

from csfoundryevals import run

# The types Copilot Studio reads. A fixed list, not Python's mimetypes: mimetypes reads each computer's own list,
# and a recording made on Windows must replay the same on Linux.
CONTENT_TYPES = {
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".md": "text/markdown",
    ".html": "text/html",
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def attachments_of(files):
    """The attachments for files in the project's folder, like ["files/a.txt"]: each with its type, its name and
    its content as a data: address."""
    attachments = []
    for file in files:
        path = Path(run.RUN["folder"]) / file
        if not path.is_file():
            raise RuntimeError("setup: the file " + file + " is not in the project's folder")
        content_type = content_type_of(path.name)
        content = base64.b64encode(path.read_bytes()).decode("ascii")
        url = "data:" + content_type + ";base64," + content
        attachments.append({"contentType": content_type, "name": path.name, "contentUrl": url})
    return attachments


def content_type_of(name):
    """A file's type from the end of its name, like application/pdf for a.pdf; application/octet-stream when the
    type isn't one Copilot Studio reads."""
    end = Path(name).suffix.lower()
    if end in CONTENT_TYPES:
        return CONTENT_TYPES[end]
    return "application/octet-stream"


def content_of(attachment):
    """An attached file's bytes, back from its data: address."""
    return base64.b64decode(attachment["contentUrl"].split(",", 1)[1])


def without_content(activity):
    """The activity as a chat keeps it: each attached file becomes its name, type, size and sha256. An activity
    without attached files is given back as it is."""
    if activity is None or not activity.get("attachments"):
        return activity
    kept = dict(activity)
    kept["attachments"] = []
    for attachment in activity["attachments"]:
        if not str(attachment.get("contentUrl", "")).startswith("data:"):
            kept["attachments"].append(attachment)
            continue
        content = content_of(attachment)
        fingerprint = hashlib.sha256(content).hexdigest()
        file = {"name": attachment["name"], "contentType": attachment["contentType"], "size": len(content)}
        file["sha256"] = fingerprint
        kept["attachments"].append(file)
    return kept


def names_of(attachments):
    """The attached files' names, like "a.txt, b.pdf"."""
    names = []
    for attachment in attachments:
        names.append(attachment["name"])
    return ", ".join(names)

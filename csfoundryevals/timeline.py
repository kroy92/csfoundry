"""A readable timeline of a chat, made from its trace: one block of lines per turn."""

import json


def timeline_text(trace):
    """The trace as plain text for people to read."""
    lines = []
    for turn in trace["turns"]:
        lines.append(turn_heading(turn))
        for line in tool_lines(trace["tool_calls"], turn["index"]):
            lines.append("  " + line)
        for line in reply_lines(turn):
            lines.append("  " + line)
        for event in trace["events"]:
            if event["turn"] == turn["index"]:
                line = "  " + event["kind"]
                if event["detail"] != "":
                    line = line + ": " + event["detail"]
                lines.append(line)
    return "\n".join(lines) + "\n"


def turn_heading(turn):
    """The first line of a turn: its number, what was done and, when measured, how long the agent took."""
    heading = "Turn " + str(turn["index"]) + ": " + turn["note"]
    if turn["first_reply_ms"] is not None:
        heading = heading + " | first reply after " + seconds(turn["first_reply_ms"])
    if turn["latency_ms"] is not None:
        heading = heading + " | done after " + seconds(turn["latency_ms"])
    return heading


def tool_lines(calls, index):
    """Lines for the tools that started or finished in this turn."""
    lines = []
    for call in calls:
        if call["triggered_turn"] == index:
            arguments = json.dumps(call["arguments"], ensure_ascii=False)
            started = call["short_name"] + " (" + call["type"] + "), arguments " + arguments
            lines.append("tool started: " + started)
        if call["finished_turn"] == index:
            how = call["state"] + " in " + seconds_text(call) + ", cost " + str(call["displayed_cost"])
            lines.append("tool finished: " + call["short_name"] + ", " + how)
    return lines


def reply_lines(turn):
    """Lines for what the agent sent in this turn: messages, cards, quick replies, citations and streaming."""
    lines = []
    for message in turn["messages"]:
        if message["text"] != "":
            lines.append("message: " + shortened(message["text"]))
        for card in message["cards"]:
            lines.append(card_line(card))
    if len(turn["suggested_actions"]) > 0:
        lines.append("quick replies: " + ", ".join(turn["suggested_actions"]))
    for citation in turn["citations"]:
        source = citation["name"] + " " + citation["url"]
        lines.append("citation " + str(citation["position"]) + ": " + source)
    if turn["chunks"] > 0:
        lines.append("streamed in " + str(turn["chunks"]) + " pieces")
    return lines


def card_line(card):
    """One line for a card: its heading, input boxes and buttons, and whether it was only written as text."""
    line = "card: " + shortened(card["heading"])
    if len(card["inputs"]) > 0:
        line = line + " inputs: " + ", ".join(card["inputs"])
    line = line + " [" + ", ".join(card["buttons"]) + "]"
    if card["in_text"]:
        line = line + " (written into the message text)"
    return line


def seconds(milliseconds):
    """Milliseconds as seconds with one decimal place, like "2.9 s"."""
    return str(round(milliseconds / 1000, 1)) + " s"


def seconds_text(call):
    """How long a tool ran, like "77.82 s", or "unknown time"."""
    if call["execution_s"] is None:
        return "unknown time"
    return str(call["execution_s"]) + " s"


def shortened(text):
    """Text on one line, in quotes, cut to 100 characters."""
    # split() breaks on spaces and new lines, so joining with " " puts everything on one line.
    text = " ".join(text.split())
    if len(text) > 100:
        text = text[:97] + "..."
    return '"' + text + '"'

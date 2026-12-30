"""The trace of a chat: what the agent sent in each turn, which tools it used, citations and special events
(handoff, end of chat, errors, throttling and sign-in cards).

It reads the turns of a chat (live or replayed) and never changes them. A live channel adds "received_ms"
to each reply (milliseconds after our message was sent), which gives the timings. Without it there are none.
"""

import re

from csfoundryevals import cards
from csfoundryevals.trace_tools import tool_calls_of

CITATION_ENTITY = "https://schema.org/Message"
SIGN_IN_CARDS = ["application/vnd.microsoft.card.oauth", "application/vnd.microsoft.card.signin"]
# The note of the turn that answers a sign-in card, for each way of signing in (sign_in_cards.py). The agent's
# reply there answers what was sent before the card, so the judges look at that step (foundry_inputs.py).
SIGN_IN_NOTES = {
    "sso": "sign in with SSO",
    "token_post": "post the sign-in token",
    "manual": "type the validation code",
}
CARD_IN_TEXT = "[Adaptive card shown to user]"
# An HTML line break, which agents may write inside a message: <br>, <br/> or <br />.
LINE_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)


def build_trace(turns):
    """The whole trace of a chat: a summary of each turn, the tool calls, all citations and special events."""
    trace = {"turns": [], "tool_calls": tool_calls_of(turns), "citations": [], "events": []}
    for index in range(len(turns)):
        summary = summarize_turn(index, turns[index])
        trace["turns"].append(summary)
        for citation in summary["citations"]:
            trace["citations"].append(citation)
        for event in special_events(turns[index]["replies"], index):
            trace["events"].append(event)
    return trace


def trace_of(chat):
    """What a chat did, for a check of your own (cf.check): each turn's summary (its messages and cards, quick
    replies, events, citations and timings), every tool call, every citation and the special events (handoff,
    end of chat, error, throttling and sign-in cards)."""
    return build_trace(chat["turns"])


def summarize_turn(index, turn):
    """What happened in one turn: messages and their cards, quick replies, events, citations, timings."""
    replies = turn["replies"]
    first_reply_ms, latency_ms = timings(replies)
    # What we sent: "message", "event", "invoke" ... ("" for the greeting, a wait or a recording's turn).
    sent_type = ""
    if turn.get("sent"):
        sent_type = turn["sent"].get("type", "")
    return {
        "index": index,
        "note": turn.get("note", ""),
        "sent_type": sent_type,
        "messages": messages_of(replies),
        "suggested_actions": titles_of(cards.quick_replies(replies)),
        "events": event_names(replies),
        "citations": citations_of(replies, index),
        "chunks": chunks_of(replies),
        "first_reply_ms": first_reply_ms,
        "latency_ms": latency_ms,
    }


def messages_of(replies):
    """Each message in order: its text and its cards. Streamed pieces are left out (see chunks_of)."""
    messages = []
    for activity in replies:
        if activity.get("type") != "message":
            continue
        text = activity.get("text") or ""
        found = []
        for card in cards.adaptive_cards([activity]):
            found.append(card_summary(card))
        for card in cards.rich_cards([activity]):
            found.append(rich_summary(card))
        for card in cards_in_text(text):
            found.append(card)
        if text != "" or len(found) > 0:
            messages.append({"text": text, "cards": found})
    return messages


def card_summary(card):
    """One Adaptive Card: its heading (first text), input box ids, button titles, links and every text it shows."""
    inputs = []
    for box in cards.inputs_of(card):
        inputs.append(str(box.get("id")))
    summary = {"heading": cards.card_heading(card), "inputs": inputs, "buttons": titles_of(cards.buttons_of(card))}
    summary["links"] = cards.links_of(card)
    summary["words"] = cards.card_words(card)
    summary["in_text"] = False
    return summary


def rich_summary(card):
    """One rich card (hero, thumbnail, receipt or media card), in the same shape as an Adaptive Card's summary."""
    summary = {"heading": str(card.get("title", "")), "inputs": [], "buttons": titles_of(cards.rich_buttons(card))}
    summary["links"] = cards.rich_links(card)
    summary["words"] = cards.rich_words(card)
    summary["in_text"] = False
    return summary


def titles_of(buttons_list):
    """The titles of some buttons."""
    titles = []
    for button in buttons_list:
        titles.append(str(button.get("title")))
    return titles


def event_names(replies):
    """The names of the events in a reply, known or not."""
    names = []
    for activity in replies:
        if activity.get("type") == "event":
            names.append(str(activity.get("name")))
    return names


def chunks_of(replies):
    """How many streamed pieces of text came before the final message."""
    count = 0
    for activity in replies:
        if activity.get("type") == "typing" and stream_type(activity) == "streaming":
            count = count + 1
    return count


def stream_type(activity):
    """The streamType of an activity ("informative", "streaming" or "final"), or "" if it was not streamed."""
    for entity in activity.get("entities") or []:
        if entity.get("type") == "streaminfo":
            return entity.get("streamType", "")
    return ""


def timings(replies):
    """(first reply, last activity), in milliseconds after sending. None when they were not measured."""
    first = None
    last = None
    for activity in replies:
        if activity.get("received_ms") is None:
            continue
        if first is None and shows_something(activity):
            first = activity["received_ms"]
        last = activity["received_ms"]
    return first, last


def shows_something(activity):
    """True for what a person sees: a message, or a typing activity with text (streamed text or a status)."""
    if activity.get("type") == "message":
        return True
    if activity.get("type") == "typing" and activity.get("text"):
        return True
    return False


def cards_in_text(text):
    """Cards written into a message's text, each one after "[Adaptive card shown to user]"."""
    # Copilot Studio's planner sometimes does this instead of sending the card (seen in the proof of
    # concept's 19 Nov run): the heading first, then lines like "Input type- ChoiceSet, label- Retry?, ..."
    # for each input box and "Buttons: Retry, Exit".
    found = []
    pieces = text.split(CARD_IN_TEXT)
    for piece in pieces[1:]:
        card = {"heading": "", "inputs": [], "buttons": [], "links": [], "words": [], "in_text": True}
        for line in piece.splitlines():
            line = line.strip()
            if line != "":
                card["words"].append(line)
            if line.startswith("Input type-"):
                card["inputs"].append(label_of(line))
            elif line.startswith("Buttons:"):
                for title in line.replace("Buttons:", "", 1).split(","):
                    card["buttons"].append(title.strip())
            elif line != "" and card["heading"] == "":
                card["heading"] = line
        found.append(card)
    return found


def label_of(line):
    """The label in a line like "Input type- ChoiceSet, label- Retry?, choices- Yes, No"."""
    if "label- " not in line:
        return line
    after = line.split("label- ")[1]
    return after.split(", choices-")[0].strip()


def citations_of(replies, turn):
    """The citations on the agent's messages, each with the turn it came in."""
    found = []
    for activity in replies:
        for entity in activity.get("entities") or []:
            if entity.get("type") != CITATION_ENTITY:
                continue
            for citation in entity.get("citation") or []:
                appearance = citation.get("appearance") or {}
                found.append(
                    {
                        "turn": turn,
                        "position": citation.get("position"),
                        "name": appearance.get("name", ""),
                        "url": appearance.get("url", ""),
                        "abstract": appearance.get("abstract", ""),
                        "text": appearance.get("text", ""),
                    }
                )
    return found


def special_events(replies, turn):
    """Handoff, end of conversation, error, throttling and sign-in cards seen in a reply."""
    found = []
    for activity in replies:
        kind = activity.get("type")
        if kind == "event" and activity.get("name") == "handoff.initiate":
            found.append({"turn": turn, "kind": "handoff", "detail": ""})
        if kind == "endOfConversation":
            found.append({"turn": turn, "kind": "end", "detail": str(activity.get("code") or "")})
        if kind == "message":
            problem = problem_in(activity.get("text") or "", turn)
            if problem is not None:
                found.append(problem)
        for attachment in activity.get("attachments") or []:
            if attachment.get("contentType") in SIGN_IN_CARDS:
                found.append({"turn": turn, "kind": "sign_in", "detail": attachment["contentType"]})
    return found


def problem_in(text, turn):
    """An error or throttling reply as an event, or None (On Error replies say "Error code: X. ...")."""
    lower = text.lower()
    # Throttling is about capacity, not the agent, so it gets its own kind. These codes and the
    # "reached its usage limit" message are listed in Microsoft's "Resolve throttling errors in agents".
    if "reached its usage limit" in lower:
        return {"turn": turn, "kind": "throttled", "detail": "usage limit"}
    if "error code:" not in lower:
        return None
    start = lower.index("error code:") + len("error code:")
    words = text[start:].split()
    code = ""
    if len(words) > 0:
        code = words[0].strip(".")
    if code.endswith("RateLimitReached") or code == "EnforcementMessage":
        return {"turn": turn, "kind": "throttled", "detail": code}
    return {"turn": turn, "kind": "error", "detail": code}


def with_line_breaks(text):
    """The text with each HTML line break as a new line, as the chat window shows it."""
    return LINE_BREAK.sub("\n", text)

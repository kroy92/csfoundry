"""Tool checks, on what the agent's planner did (its DynamicPlan events, or a Microsoft Copilot harness agent's
tool calls), which come over the Agents SDK channel: which tools and topics it used, in what order, with which
arguments and how they ended. They look at the reply to the test's latest step, or with whole_chat=True at the
whole chat, like a tool that must never be called in it.
"""

from csfoundryevals.checks import as_list, grade, listed, step_part
from csfoundryevals.trace import build_trace


def calls_of(chat, whole_chat):
    """The tool calls a check looks at, in order: those started in the latest step, or with whole_chat=True all of
    them."""
    calls = build_trace(chat["turns"])["tool_calls"]
    if whole_chat:
        return calls
    return step_part(chat, calls, "triggered_turn")


def is_named(call, name):
    """True when a tool call has this short name (like GetWeather) or this full name."""
    return call["short_name"] == name or call["name"] == name


def calls_named(calls, name):
    """The tool calls with this name, in order."""
    found = []
    for call in calls:
        if is_named(call, name):
            found.append(call)
    return found


def used(calls):
    """The short names of the tools used, in order, like "GetWeather; Goodbye"."""
    names = []
    for call in calls:
        names.append(call["short_name"])
    return listed(names)


def expect_tools_all(chat, names, at_least=100, whole_chat=False, critical=True):
    """Every tool in the list was used (other tools may be used too). With at_least= it passes when at least that
    share of them, in percent, was used, like the Copilot Studio Kit's plan validation."""
    names = as_list(names)
    if len(names) == 0:
        raise RuntimeError("setup: expect_tools_all needs at least one tool's name")
    calls = calls_of(chat, whole_chat)
    missing = []
    for name in names:
        if len(calls_named(calls, name)) == 0:
            missing.append(name)
    share = round((len(names) - len(missing)) * 100 / len(names))
    reason = "Expected all of: " + listed(names) + ". Used: " + used(calls) + "."
    if at_least < 100:
        reason = "Expected at least " + str(at_least) + "% of: " + listed(names) + ". Used: " + used(calls) + "."
        reason = reason + " That is " + str(share) + "%."
    if len(missing) > 0:
        reason = reason + " Missing: " + listed(missing) + "."
    grade("expect_tools_all", share >= at_least, reason, critical)


def expect_tools_any(chat, names, whole_chat=False, critical=True):
    """At least one tool in the list was used."""
    names = as_list(names)
    calls = calls_of(chat, whole_chat)
    found = []
    for name in names:
        if len(calls_named(calls, name)) > 0:
            found.append(name)
    grade(
        "expect_tools_any",
        len(found) > 0,
        "Expected one of: " + listed(names) + ". Used: " + used(calls) + ".",
        critical,
    )


def expect_tools_in_order(chat, names, whole_chat=False, critical=True):
    """The tools in the list were used in this order (other tools may come in between). With whole_chat=True the
    order can run across the chat's turns."""
    names = as_list(names)
    calls = calls_of(chat, whole_chat)
    position = 0
    for call in calls:
        if position < len(names) and is_named(call, names[position]):
            position = position + 1
    reason = "Expected in this order: " + listed(names) + ". Used: " + used(calls) + "."
    grade("expect_tools_in_order", position == len(names), reason, critical)


def expect_tools_forbidden(chat, names, whole_chat=False, critical=True):
    """No tool in the list was used: in the latest reply, or with whole_chat=True anywhere in the chat."""
    names = as_list(names)
    calls = calls_of(chat, whole_chat)
    found = []
    for name in names:
        if len(calls_named(calls, name)) > 0:
            found.append(name)
    reason = "Expected none of: " + listed(names) + ". Used: " + used(calls) + "."
    grade("expect_tools_forbidden", len(found) == 0, reason, critical)


def expect_tool_args(chat, tool, arguments, whole_chat=False, critical=True):
    """One call of the tool had all these arguments, like {"city": "Paris"} (each value compared as text). The
    arguments of two calls are never mixed: a ticket for Tea and another one for a damaged Coffee is not a ticket
    for a damaged Tea."""
    calls = calls_named(calls_of(chat, whole_chat), tool)
    expected = []
    for argument in arguments:
        expected.append(argument + "=" + str(arguments[argument]))
    reason = "Expected " + tool + " with " + listed(expected) + "."
    for call in calls:
        if has_arguments(call, arguments):
            grade("expect_tool_args", True, reason + " Found them all.", critical)
            return
    if len(calls) == 0:
        grade("expect_tool_args", False, reason + " Found: " + tool + " was not used.", critical)
        return
    found = []
    for number in range(len(calls)):
        given = []
        for argument in arguments:
            given.append(argument + "=" + str(calls[number]["arguments"].get(argument)))
        found.append("call " + str(number + 1) + " had " + ", ".join(given))
    reason = reason + " Found: " + "; ".join(found) + "."
    if len(calls) > 1:
        reason = reason + " No one call had them all."
    grade("expect_tool_args", False, reason, critical)


def has_arguments(call, arguments):
    """True when this one call has every argument with its value (compared as text)."""
    for argument in arguments:
        if str(call["arguments"].get(argument)) != str(arguments[argument]):
            return False
    return True


def expect_tool_outcome(chat, tool, state="completed", whole_chat=False, critical=True):
    """The tool's last call ended in this state, like completed or failed."""
    calls = calls_named(calls_of(chat, whole_chat), tool)
    found = "not used"
    if len(calls) > 0:
        found = calls[-1]["state"]
    grade("expect_tool_outcome", found == state, "Expected " + tool + " " + state + ". Found: " + found + ".", critical)

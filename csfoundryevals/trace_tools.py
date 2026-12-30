"""Tool calls: join what the agent says about each tool call into one record.

A standard harness agent's planner sends DynamicPlan* events. A Microsoft Copilot harness agent sends no
planner events; it describes each tool call in a toolCall entity on its progress (typing) activities, first
with the status "started", then "completed". A step can start in one turn and finish many turns later
(the quiz topic starts in turn 1 and finishes in turn 15).
"""

TOOL_EVENTS = ["DynamicPlanStepTriggered", "DynamicPlanStepBindUpdate", "DynamicPlanStepFinished"]


def tool_calls_of(turns):
    """Every tool or topic the agent started, in order, with its arguments and how it finished."""
    calls = []
    calls_by_step = {}
    for index in range(len(turns)):
        for activity in turns[index]["replies"]:
            name = activity.get("name")
            if activity.get("type") == "event" and name in TOOL_EVENTS:
                value = activity.get("value") or {}
                step = value.get("stepId")
                if name == "DynamicPlanStepTriggered":
                    call = new_call(len(calls) + 1, value, index)
                    calls.append(call)
                    calls_by_step[step] = call
                elif step in calls_by_step:
                    update_call(calls_by_step[step], name, value, index)
            for entity in activity.get("entities") or []:
                if entity.get("type") != "toolCall":
                    continue
                step = entity.get("toolCallId")
                if step not in calls_by_step:
                    call = entity_call(len(calls) + 1, entity, index)
                    calls.append(call)
                    calls_by_step[step] = call
                update_entity_call(calls_by_step[step], entity, index)
    return calls


def available_tools_of(turns):
    """The tools the planner could choose from (its plans' toolDefinitions), each one once."""
    tools = []
    names = []
    for turn in turns:
        for activity in turn["replies"]:
            if activity.get("type") != "event" or activity.get("name") != "DynamicPlanReceived":
                continue
            value = activity.get("value") or {}
            for definition in value.get("toolDefinitions") or []:
                name = definition.get("schemaName", "")
                if name not in names:
                    names.append(name)
                    tools.append({"name": name, "description": definition.get("description", "")})
    return tools


def new_call(order, value, turn):
    """A tool call, as the DynamicPlanStepTriggered event starts it."""
    name = value.get("taskDialogId", "")
    return {
        "order": order,
        "name": name,
        "short_name": name.split(".")[-1],
        "type": value.get("type", ""),
        "step": value.get("stepId", ""),
        "thought": value.get("thought", ""),
        "arguments": {},
        "state": value.get("state", ""),
        "observation": None,
        "execution_s": None,
        "displayed_cost": None,
        "triggered_turn": turn,
        "finished_turn": None,
    }


def update_call(call, name, value, turn):
    """Add what a later event says: the arguments the tool was given, or how it finished."""
    if name == "DynamicPlanStepBindUpdate":
        call["arguments"] = value.get("arguments") or {}
    if name == "DynamicPlanStepFinished":
        call["state"] = value.get("state", "")
        call["observation"] = value.get("observation")
        call["execution_s"] = seconds_of(value.get("executionTime", ""))
        call["displayed_cost"] = value.get("displayedCost")
        call["finished_turn"] = turn


def entity_call(order, entity, turn):
    """A tool call, as the first toolCall entity of a Copilot harness agent starts it."""
    call = new_call(order, {}, turn)
    # Knowledge searches like web_search have no component of their own, so only their tool name.
    call["name"] = entity.get("componentSchemaName", entity.get("toolName", ""))
    call["short_name"] = entity.get("toolName", "")
    call["type"] = entity.get("toolCategory", "")
    call["step"] = entity.get("toolCallId", "")
    return call


def update_entity_call(call, entity, turn):
    """Add what a toolCall entity says: the arguments, the status and, once it finished, the result."""
    call["arguments"] = entity.get("filledParameters") or {}
    call["state"] = entity.get("status", "")
    if "durationMs" in entity:
        call["observation"] = entity.get("result")
        call["execution_s"] = round(entity["durationMs"] / 1000, 2)
        call["finished_turn"] = turn


def seconds_of(time_span):
    """The seconds in a time span like "00:01:17.8212356" (hours:minutes:seconds), rounded to 2 places."""
    if not time_span:
        return None
    hours, minutes, seconds = time_span.split(":")
    return round(int(hours) * 3600 + int(minutes) * 60 + float(seconds), 2)

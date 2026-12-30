"""Tests that change data, and checks of what a chat saved in Dataverse, like the ticket an agent opened. The
checks only read (GET), like cf.read_rows, and follow csevals' rules for side effects:

    def test_a_damaged_order_gets_a_ticket():
        cf.writes("opens a support ticket")
        chat = cf.start("orders")
        cf.send(chat, "Order 1001 arrived damaged. Please open a ticket for it.")
        tickets = "cse_tickets?$filter=createdon ge {chat_started} and createdon le {chat_finished}"
        cf.expect_rows(chat, tickets, at_least=1, at_most=1, not_null=["cse_details"])

- cf.writes marks a test that changes data. A live run lets only [limits] max_write_tests_per_run such tests run
  (none unless the project says), and only with agents that have writes_allowed = true.
- A query keeps to the chat's own rows: the ones saved between {chat_started} and {chat_finished} (when the check
  reads, plus a minute for the clocks), or a row an earlier check saved: save_as="ticket" gives {ticket.<column>}.
  It can also use {test_user} and {test_user_id}: the agent's test user, and that user's id in Dataverse
  (systemuserid, looked up once per run).
- A live run keeps the rows each check read, and the test's recording saves them (masked); a replay grades the
  recorded rows again.
"""

import re
import time

from csfoundryevals import checks, dataverse, project, run, shared

# A value in a query, like {chat_started} or {ticket.cse_ticketid}.
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_.]*)\}")
# The values every query can use. A row an earlier check saved adds {<save_as>.<column>}.
VALUES = ["chat_started", "chat_finished", "test_user", "test_user_id"]
# How long expect_rows with wait_s waits between two reads of its rows.
WAIT_STEP_S = 10
# {chat_finished} is a minute after the check reads: room for a save that ends just then, and for Dataverse's clock.
ROOM_S = 60


def writes(why):
    """Mark a test that changes data, like a ticket the agent opens; why says what it changes. Call it before
    cf.start. A live run lets only [limits] max_write_tests_per_run such tests run (none unless the project says),
    and only with agents that have writes_allowed = true."""
    record = run.current()
    if len(record["chats"]) > 0:
        raise RuntimeError("setup: call cf.writes before cf.start, so the agent is checked before the chat opens")
    record["writes"] = why
    if not run.is_live():
        return
    most = run.RUN["settings"].get("limits", {}).get("max_write_tests_per_run", 0)
    # In a parallel run (pytest -n) the workers share this count (shared.py).
    if not shared.add("write_tests", 1, most):
        message = "setup: this test changes data (" + why + "), but the run has reached [limits]"
        raise RuntimeError(message + " max_write_tests_per_run = " + str(most))


def expect_rows(chat, query, at_least=1, at_most=None, not_null=None, wait_s=0, save_as="", critical=True):
    """The rows a Dataverse query finds for this chat: at least at_least of them, at most at_most (None: any
    number), each with a value in the not_null columns. With wait_s, read again every 10 seconds until that holds
    or the time is up, for what is saved after the agent answers. save_as="ticket" keeps the first row for later
    queries, as {ticket.<column>}. Gives back the rows."""
    if not_null is None:
        not_null = []
    if not query_ready("expect_rows", query):
        return []
    rows = read(chat, query)
    kept = run.current()["dataverse"][-1]
    waited = 0
    while run.is_live() and waited < wait_s and not rows_pass(rows, at_least, at_most, not_null):
        time.sleep(WAIT_STEP_S)
        waited = waited + WAIT_STEP_S
        rows = dataverse.get_rows(filled(chat, query))
        # The test keeps the last read, so a replay grades the rows the live run graded.
        kept["rows"] = rows
        kept["waited_s"] = waited

    expected = "Expected " + count_words(at_least, at_most) + " in " + dataverse.table_of(query)
    if len(not_null) > 0:
        expected = expected + ", each with " + ", ".join(not_null)
    reason = expected + ". Found " + rows_text(len(rows)) + "."
    empty = empty_values(rows, not_null)
    if len(empty) > 0:
        reason = reason + " Empty: " + ", ".join(empty) + "."
    if kept.get("waited_s", 0) > 0:
        reason = reason + " (Read again for " + str(kept["waited_s"]) + " s.)"
    checks.grade("expect_rows", rows_pass(rows, at_least, at_most, not_null), reason, critical)

    if save_as != "":
        # Later queries can use the first row's columns. When no row came, the checks that use it can't apply.
        run.current()["saved"][save_as] = None
        if len(rows) > 0:
            run.current()["saved"][save_as] = rows[0]
    return rows


def expect_no_rows(chat, query, critical=True):
    """A Dataverse query finds no row for this chat, like no ticket for a question that needs none. Gives back the
    rows it found."""
    if not query_ready("expect_no_rows", query):
        return []
    rows = read(chat, query)
    reason = "Expected no row in " + dataverse.table_of(query) + ". Found " + rows_text(len(rows)) + "."
    checks.grade("expect_no_rows", len(rows) == 0, reason, critical)
    return rows


def expect_balanced(chat, query, column, values, max_run, critical=True):
    """The rows a Dataverse query finds spread a column's values evenly: each of values about equally often, and
    never more than max_run the same in a row (the proof of concept's shuffled answer keys). Rows with other
    values, like "NA", are skipped. Gives back the rows."""
    if not query_ready("expect_balanced", query):
        return []
    rows = read(chat, query)
    key = values_in(rows, column, values)
    expected = "Expected " + column + " spread evenly over " + joined(values, ", ")
    expected = expected + ", at most " + str(max_run) + " the same in a row."
    problem = balance_problem(key, values, max_run)
    if problem == "":
        checks.grade("expect_balanced", True, expected + " Found " + joined(key, " ") + ".", critical)
    else:
        checks.grade("expect_balanced", False, expected + " " + problem, critical)
    return rows


def query_ready(check, query):
    """Whether a check's query can be read. A mistake in it stops the test; a value an earlier check could not
    save (it found no row) makes the check not applicable."""
    names = PLACEHOLDER.findall(query)
    keeps_to_chat = "chat_started" in names and "chat_finished" in names
    missing = []
    for name in names:
        if "." in name:
            keeps_to_chat = True
            if saved_value(check, name) is None:
                missing.append("{" + name + "}")
        elif name not in VALUES:
            known = "{" + "}, {".join(VALUES) + "}"
            raise RuntimeError("setup: " + check + ": a query can use " + known + ", but not {" + name + "}")
    # Otherwise the check could pass on rows that another test or an earlier run saved.
    if not keeps_to_chat:
        message = "setup: " + check + ": the query must keep to this chat's rows: use {chat_started} and"
        raise RuntimeError(message + " {chat_finished}, or a value of a row an earlier check saved (save_as)")
    if len(missing) > 0:
        reason = "Expected " + ", ".join(missing) + " from the row an earlier check saved. Found none (no row came,"
        checks.not_applicable(check, reason + " or that column was empty), so this could not be checked.")
        return False
    return True


def saved_value(check, name):
    """The value of a saved row's column, like {ticket.cse_ticketid}; None when that check found no row."""
    save_as, column = name.split(".", 1)
    saved = run.current()["saved"]
    if save_as not in saved:
        raise RuntimeError("setup: " + check + ": {" + name + "} needs an earlier check with save_as='" + save_as + "'")
    if saved[save_as] is None:
        return None
    return saved[save_as].get(column)


def read(chat, query):
    """The rows a check's query finds: live from Dataverse, with its values put in; in a replay, from the
    recording. The recording keeps the query as written, since its values change from run to run."""
    if run.is_live():
        return dataverse.read_query(filled(chat, query), query)
    return dataverse.read_query(query, query)


def filled(chat, query):
    """The query with its values put in, like {chat_started} as 2026-12-23T10:15:00Z."""
    for name in PLACEHOLDER.findall(query):
        if "." in name:
            # query_ready has checked the saved row, so no check name is needed for its setup message.
            value = saved_value("", name)
        elif name == "chat_started":
            value = time_text(chat["started"])
        elif name == "chat_finished":
            value = time_text(time.time() + ROOM_S)
        elif name == "test_user":
            value = user_of(chat)
        else:
            value = user_id_of(chat)
        query = query.replace("{" + name + "}", str(value))
    return query


def time_text(seconds):
    """A time as Dataverse filters take it, in UTC, like 2026-12-23T10:15:00Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def user_of(chat):
    """The agent's test user, from its user setting, for {test_user}."""
    agent = chat["agent"]
    if "user" not in agent:
        message = "setup: {test_user} needs an agent with a test user (user = ...), and "
        raise RuntimeError(message + agent["name"] + " has none")
    return project.get_value(agent["user"])


def user_id_of(chat):
    """The test user's id in Dataverse (systemuserid), for {test_user_id}. It is looked up once per run."""
    user = user_of(chat)
    if user not in run.RUN["user_ids"]:
        rows = dataverse.get_rows("systemusers?$select=systemuserid&$filter=domainname eq '" + user + "'")
        if len(rows) != 1:
            # The run's setup needs fixing: the test user is missing in Dataverse, or found twice.
            message = "setup: expected the test user once in Dataverse's systemusers. Found "
            raise RuntimeError(message + rows_text(len(rows)))
        run.RUN["user_ids"][user] = rows[0]["systemuserid"]
    return run.RUN["user_ids"][user]


def rows_pass(rows, at_least, at_most, not_null):
    """Whether rows meet expect_rows' rules: how many, and no empty value in the not_null columns."""
    if len(rows) < at_least:
        return False
    if at_most is not None and len(rows) > at_most:
        return False
    return len(empty_values(rows, not_null)) == 0


def empty_values(rows, not_null):
    """The not_null columns that are empty, with their row, like "cse_details in row 2"."""
    empty = []
    for number in range(len(rows)):
        for column in not_null:
            if rows[number].get(column) is None:
                empty.append(column + " in row " + str(number + 1))
    return empty


def count_words(at_least, at_most):
    """How many rows are expected, in words: "at least 1 row", "1 row" or "1 to 3 rows"."""
    if at_most is None:
        return "at least " + rows_text(at_least)
    if at_most == at_least:
        return rows_text(at_least)
    return str(at_least) + " to " + rows_text(at_most)


def rows_text(count):
    """A number of rows in words: "1 row", "3 rows"."""
    if count == 1:
        return "1 row"
    return str(count) + " rows"


def joined(values, between):
    """Values of any kind (texts, or numbers like a choice column's) as one text."""
    texts = []
    for value in values:
        texts.append(str(value))
    return between.join(texts)


def values_in(rows, column, values):
    """The column's values that are in the list, row by row (others, like "NA", are skipped)."""
    found = []
    for row in rows:
        if row.get(column) in values:
            found.append(row[column])
    return found


def balance_problem(key, values, max_run):
    """What was found when the values are not spread evenly (like "Found A A A B: ..."), or "" when they are."""
    if len(key) == 0:
        return "Found none of them."
    # Each value about equally often. Example: 10 answers over 4 letters gives each letter 2 or 3 times.
    fewest = len(key) // len(values)
    most = fewest
    if len(key) % len(values) != 0:
        most = fewest + 1
    problems = []
    for value in values:
        count = key.count(value)
        if count < fewest or count > most:
            problems.append(
                str(value) + " " + str(count) + " times (expected " + str(fewest) + " to " + str(most) + ")"
            )
    # Never the same value more than max_run times in a row.
    longest = longest_run(key)
    if longest > max_run:
        problems.append(str(longest) + " the same in a row")
    if len(problems) == 0:
        return ""
    return "Found " + joined(key, " ") + ": " + ", ".join(problems) + "."


def longest_run(key):
    """The most times the same value comes in a row."""
    longest = 0
    count = 0
    previous = None
    for value in key:
        if value == previous:
            count = count + 1
        else:
            count = 1
        previous = value
        if count > longest:
            longest = count
    return longest

"""Read rows from the project's Dataverse with GET requests only: csfoundryevals never creates, changes or deletes
anything there. A test uses it to check what a chat saved, like a quiz result:

    rows = cf.read_rows("cr123_results?$filter=cr123_score ge 8&$top=1")
    assert len(rows) == 1

In a live run the rows are kept with the test, with the query as the test wrote it, and its recording saves them
(masked); a replay reads them back for the same query. The checks of what a chat saved (side_effects.py) read
through here too.
"""

import requests

from csfoundryevals import masking, project, run, sign_in_app
from csfoundryevals.chat import RECORD_AGAIN
from csfoundryevals.exit_codes import kind_of, problem_of_status

# Every query goes to this path of the Dataverse Web API.
WEB_API = "/api/data/v9.2/"


def read_rows(query):
    """Read rows from a Dataverse table with one GET request. A query looks like "accounts?$top=1"."""
    return read_query(query, query)


def read_query(query, written):
    """Read rows for a query whose values may have been put in. written is the query as the test wrote it, like
    with {chat_started}: the recording keeps it, and a replay compares it, since the values change from run to
    run."""
    record = run.current()
    if not run.is_live():
        return recorded_rows(record, written)
    rows = get_rows(query)
    record["dataverse"].append({"table": table_of(query), "query": written, "rows": rows})
    return rows


def get_rows(query):
    """One GET request to the project's Dataverse, in a live run. Gives back the rows it found."""
    table = run.RUN["settings"].get("dataverse")
    if table is None:
        raise RuntimeError("setup: reading Dataverse needs a [dataverse] table in " + project.settings_name())
    return rows_from(table, query)


def rows_from(table, query):
    """One GET request to the Dataverse that a [dataverse] table names. Gives back the rows it found."""
    url = project.get_value(table["url"]).rstrip("/")
    token = sign_in_app.service_token(table, url + "/.default")
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    try:
        response = requests.get(url + WEB_API + query, headers=headers, timeout=60)
    except requests.RequestException as error:
        raise RuntimeError("connection: could not reach Dataverse") from error
    if response.status_code != 200:
        # The kind of problem comes from the status, like "sign-in" for 403. Dataverse's own words say the rest.
        kind = kind_of(problem_of_status(response.status_code))
        message = kind + ": Dataverse answered " + str(response.status_code) + " when reading " + table_of(query)
        raise RuntimeError(message + ": " + response.text[:300])
    return response.json()["value"]


def table_of(query):
    """The table a query reads, like "accounts" in "accounts?$top=1"."""
    return query.split("?")[0]


def recorded_rows(record, query):
    """In a replay: the rows the recording kept for this read, which must be of the same table and, when the
    recording kept it, the same query."""
    number = len(record["dataverse"])
    recording = record["recording"]
    if recording is None or number == len(recording["dataverse"]):
        raise RuntimeError("setup: Dataverse read " + str(number + 1) + " is not in the recording" + RECORD_AGAIN)
    recorded = recording["dataverse"][number]
    if recorded["table"] != table_of(query):
        message = "setup: Dataverse read " + str(number + 1) + " is of " + table_of(query)
        raise RuntimeError(message + ", but the recording read " + recorded["table"] + RECORD_AGAIN)
    # Recordings made before the query was kept have only its table, and replay as before.
    asked = masking.mask_data(query)
    if "query" in recorded and masking.comparable(recorded["query"]) != masking.comparable(query):
        message = "setup: Dataverse read " + str(number + 1) + " asks " + asked + ", but the recording asked "
        raise RuntimeError(message + recorded["query"] + RECORD_AGAIN)
    record["dataverse"].append(recorded)
    return recorded["rows"]

"""The sign-in step: answer the sign-in card of an agent set to "Authenticate manually". The agent sends its card
over Direct Line and over the Agents SDK alike.

The agent's sign_in setting says how:
- sso: the card's tokenExchangeResource asks for a token to the agent's Token exchange URL (sso_scope). csfoundryevals
  takes the test user's token from the saved sign-in (csfoundryevals signin) and sends it in the invoke
  signin/tokenExchange, as Microsoft's SSO sample does. Then the agent goes on without showing the card.
- token_post: for a generic OAuth provider. The token in sso_token is posted to the card's secure address
  (tokenPostResource.sasUrl), and the agent goes on. Direct Line only: its answer is read without sending.
- manual: a person opens the card's sign-in link, signs in and types the validation code. Only with a person at
  the keyboard (pytest -s), never unattended.
A replay signs nothing in: the recorded turns are played back.
"""

import sys

import requests

from csfoundryevals import masking, project, run, sign_in_user
from csfoundryevals.chat import begin_step, latest_replies, send_turn, wait_turn
from csfoundryevals.trace import SIGN_IN_CARDS, SIGN_IN_NOTES


def sign_in(chat, only_if_asked=False, timeout_s=None):
    """Answer the sign-in card in the agent's latest reply, the way the agent's sign_in setting says. With
    only_if_asked a reply without a card is fine: over the Agents SDK an agent remembers a sign-in."""
    card = sign_in_card(latest_replies(chat))
    if card is None:
        if only_if_asked:
            return
        raise AssertionError("sign_in: expected a sign-in card in the agent's latest reply, but there was none")
    mode = chat["agent"].get("sign_in", "")
    begin_step(chat)
    if mode == "sso":
        exchange_token(chat, card, timeout_s)
    elif mode == "token_post":
        post_token(chat, card, timeout_s)
    elif mode == "manual":
        sign_in_by_hand(chat, card, timeout_s)
    else:
        message = "setup: agent " + chat["agent"]["name"] + " has no sign_in setting (sso, token_post or manual)"
        raise RuntimeError(message + ", so its sign-in card can't be answered")


def sign_in_card(replies):
    """The content of the last sign-in card in the replies, or None."""
    found = None
    for activity in replies:
        for attachment in activity.get("attachments") or []:
            if attachment.get("contentType") in SIGN_IN_CARDS:
                found = attachment.get("content", {})
    return found


def exchange_token(chat, card, timeout_s):
    """SSO: send the test user's token to the agent in the invoke signin/tokenExchange."""
    resource = card.get("tokenExchangeResource")
    if resource is None:
        raise AssertionError("sign_in: the sign-in card has no tokenExchangeResource, so SSO can't answer it")
    value = {"id": resource.get("id"), "connectionName": card.get("connectionName"), "token": ""}
    if run.is_live():
        agent = chat["agent"]
        scope = project.get_value(agent["sso_scope"])
        # The token goes only to the agent's own Token exchange URL, never to another address a card names.
        if resource.get("uri") != scope:
            raise RuntimeError("sign-in: the card asks for a token to another address than sso_scope, so none is sent")
        # Only the saved sign-in: a run never asks anyone to sign in (csfoundryevals signin does that once).
        value["token"] = sign_in_user.get_token(agent, scope, False)
        masking.hide(value["token"], "<token>")
    activity = {"type": "invoke", "name": "signin/tokenExchange", "value": value}
    failed = "sign-in: the SSO token exchange did not work: "
    try:
        replies = send_turn(chat, SIGN_IN_NOTES["sso"], activity, timeout_s)
    except RuntimeError as error:
        # Over Direct Line a failed exchange comes back as an error answer to the invoke.
        raise RuntimeError(failed + str(error)) from error
    refusal = exchange_refusal(replies)
    if refusal != "":
        raise RuntimeError(failed + refusal)


def exchange_refusal(replies):
    """Over the Agents SDK, why the agent refused the token exchange, or "" if it did not."""
    # The agent says so in an invokeResponse activity with an error status, like 412.
    for reply in replies:
        answer = reply.get("value") or {}
        if reply.get("type") == "invokeResponse" and answer.get("status", 200) >= 400:
            words = "the agent answered " + str(answer["status"])
            detail = (answer.get("body") or {}).get("failureDetail", "")
            if detail != "":
                words = words + ": " + detail
            return words
    return ""


def post_token(chat, card, timeout_s):
    """A generic OAuth provider: post the token to the card's secure address, then read the agent's answer."""
    if run.is_live():
        # A recording never keeps the secure address (masking drops it), so only a live run reads it.
        address = (card.get("tokenPostResource") or {}).get("sasUrl")
        if address is None:
            raise AssertionError("sign_in: the sign-in card has no tokenPostResource, so no token can be posted")
        token = project.get_secret(chat["agent"]["sso_token"])
        try:
            response = requests.post(address, json={"token": token}, timeout=30)
        except requests.RequestException as error:
            # Not the error's own words: they could show the secure address, which is a secret.
            raise RuntimeError("connection: could not reach the sign-in card's secure address") from error
        if response.status_code >= 300:
            raise RuntimeError("sign-in: the posted token was refused (" + str(response.status_code) + ")")
    # Nothing was sent in the chat, so the agent's answer is read the way wait_for_text reads it.
    wait_turn(chat, SIGN_IN_NOTES["token_post"], "", timeout_s)


def sign_in_by_hand(chat, card, timeout_s):
    """A person signs in with the card's link and types the validation code, which is sent as a message."""
    code = "<validation code>"  # what a recording keeps instead of the code
    if run.is_live():
        # pytest keeps the keyboard to itself unless it runs with -s, and a pipeline has none: then isatty() is False.
        if not sys.stdin.isatty():
            raise RuntimeError("sign-in: manual sign-in needs a person at the keyboard (run pytest with -s)")
        # print, not masking.say: the person needs the link exactly as it is. It is shown here and never saved.
        print("Sign in as the agent's test user: " + sign_in_link(card), flush=True)
        code = input("Then type the validation code the page shows: ").strip()
        masking.hide(code, "<validation code>")
    send_turn(chat, SIGN_IN_NOTES["manual"], {"type": "message", "text": code}, timeout_s)


def sign_in_link(card):
    """The address behind the card's sign-in button."""
    for button in card.get("buttons") or []:
        if button.get("type") == "signin" or button.get("type") == "openUrl":
            return button.get("value", "")
    raise AssertionError("sign_in: the sign-in card has no sign-in button")

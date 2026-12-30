"""Tests for masking: nothing secret may be printed or saved."""

import base64

from csfoundryevals import masking

GUID_1 = "1f6c2a4e-8b3d-4c1a-9e2f-0a1b2c3d4e5f"
GUID_2 = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def made_up_part(text):
    """One part of a made-up sign-in token: the text in base64url, as in a real token."""
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


# A made-up token with the same shape as a real one, header.payload.signature, made here from plain text: a
# token-shaped text in the file would be flagged by the repositories' secret scanners.
FAKE_TOKEN = made_up_part('{"alg":"RS256"}') + "." + made_up_part('{"sub":"test"}') + "." + made_up_part("signature")


def setup_function():
    # pytest runs this before each test, so every test starts with nothing remembered.
    masking.start_fresh()


def test_each_guid_gets_its_own_short_name():
    text = masking.mask_text("user " + GUID_1 + " in chat " + GUID_2 + " and again " + GUID_1.upper())
    assert text == "user <id-1> in chat <id-2> and again <id-1>"


def test_tokens_emails_and_keys_are_hidden():
    text = masking.mask_text("token " + FAKE_TOKEN + " from pat@example.com, id 7@" + "A" * 50)
    assert text == "token <token> from <email>, id 7@<key>"


def test_hidden_values_get_their_label():
    masking.hide("s3cret-value", "<secret>")
    masking.hide("Test User One", "<test user>")
    assert masking.mask_text("Test User One used s3cret-value") == "<test user> used <secret>"


def test_mask_data_masks_every_text_and_drops_private_keys():
    data = {"text": "mail pat@example.com", "aadObjectId": GUID_1, "items": [GUID_2, 3, None]}
    assert masking.mask_data(data) == {"text": "mail <email>", "items": ["<id-1>", 3, None]}


def test_say_prints_masked_text(capsys):
    masking.say("ask pat@example.com")
    assert capsys.readouterr().out == "ask <email>\n"

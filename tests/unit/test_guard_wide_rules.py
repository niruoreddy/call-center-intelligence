"""The wider PII rules: context rules, spoken forms, detect-only topics — and what must NOT be masked."""

import pytest

from security.guard import assess_input, redact_pii, sensitive_categories


@pytest.mark.parametrize(
    ("text", "name", "secret"),
    [
        ("My card number is 4111 1111 1111 1111 and it expires soon", "credit_card", "4111"),
        (
            "The number is four one one one, one one one one, one one one one, one one one one.",
            "credit_card",
            "four one",
        ),
        ("My social security number is 1-2-3-456789.", "ssn", "456789"),
        ("my ssn is 123 45 6789", "ssn", "6789"),
        ("My email is Jane.do at example.com", "email", "Jane.do"),
        ("reach me at jane dot doe at example dot com", "email", "dot doe"),
        ("my phone is 555-0142", "phone", "0142"),
        ("My address is 227 Burt Street, Denver.", "address", "227 Burt"),
        ("The routing number is 021-000-021.", "bank_account", "021-000-021"),
        ("Set up direct debit; the account number is 1-234-5678.", "bank_account", "234-5678"),
        ("my password is Sunshine 2024.", "password", "Sunshine"),
        ("my password is hunter2", "password", "hunter2"),
        ("my PIN is 4821", "password", "4821"),
        ("I was born on March 3rd, 1985", "dob", "1985"),
        ("my date of birth is 03/12/1985", "dob", "03/12/1985"),
        ("My patient number is 4479", "medical_id", "4479"),
        ("call me on five five five zero one four two", "spoken_number", "five five"),
    ],
)
def test_wider_rules_mask_the_value(text, name, secret):
    r = redact_pii(text)
    assert name in r.redacted
    assert secret not in r.text
    assert f"[{name.upper()}]" in r.text


def test_context_is_kept_around_the_mask():
    assert redact_pii("my password is Sunshine 2024.").text == "my password is [PASSWORD]."
    assert redact_pii("born on March 3rd, 1985 ok").text == "born on [DOB] ok"


def test_card_mask_keeps_the_following_space():
    assert redact_pii("card 4111 1111 1111 1111 and more").text == "card [CREDIT_CARD] and more"


@pytest.mark.parametrize(
    "text",
    [
        "I forgot my password and the password reset link is not working.",
        "Password Reset is the thing I need.",
        "My account number is 123456789 and I want to check my order.",  # no banking words: a customer id
        "Order #12345 was placed on March 3rd for 2 items at the shop",
        "Please look at example.com and meet me at the store",
        "The member since 2019 loves the water treatment plant",
        "I need a manager, oh one two three",
    ],
)
def test_ordinary_speech_is_left_alone(text):
    r = redact_pii(text)
    assert r.text == text and r.count == 0


def test_redaction_is_idempotent():
    once = redact_pii("my password is hunter2 and my ssn is 123-45-6789, born on March 3rd, 1985").text
    assert redact_pii(once).text == once


def test_a_placeholder_after_password_is_not_remasked():
    assert redact_pii("password is [BANK_ACCOUNT]").text == "password is [BANK_ACCOUNT]"


def test_medical_topics_are_detected_not_masked():
    text = "I'm calling about my diabetes treatment and my doctor prescribed insulin."
    r = redact_pii(text)
    assert r.text == text  # cannot be masked without destroying the call
    assert sensitive_categories(text) == ["medical"]
    assert assess_input(text).sensitive == ["medical"]


def test_non_medical_use_of_a_similar_word_is_not_flagged():
    assert sensitive_categories("our water treatment plant and the member since 2019") == []


def test_categories_come_from_placeholders_too():
    """Cached transcripts are stored redacted — the categories must still be recoverable."""
    assert sensitive_categories("my password is [PASSWORD] and card [CREDIT_CARD]") == [
        "credit_card",
        "password",
    ]
    assert sensitive_categories("[UNKNOWN] and [EMAIL]") == ["email"]


def test_assessment_lists_every_category_found():
    a = assess_input("my email is jane dot doe at example dot com and my password is hunter2")
    assert a.sensitive == ["email", "password"]
    assert a.severity == "low"
    assert a.to_dict()["sensitive"] == ["email", "password"]


def test_clean_text_has_no_categories():
    a = assess_input("I was charged twice this month.")
    assert a.sensitive == [] and a.severity == "none"


# ---- values a README table promises are masked ------------------------------------------------
@pytest.mark.parametrize(
    ("text", "kept", "tag"),
    [
        ("my social security number is one two three four five six seven eight nine", "number is", "[SSN]"),
        ("my SSN is 123 45 6789 ok", "ok", "[SSN]"),
        ("my IBAN is GB82WEST12345698765432", "my IBAN is", "[BANK_ACCOUNT]"),
        ("pay to iban: DE89 3704 0044 0532 0130 00 please", "please", "[BANK_ACCOUNT]"),
        ("reference GB82WEST12345698765432 for the wire", "for the wire", "[BANK_ACCOUNT]"),
        ("my MRN is 556677", "my MRN is", "[MEDICAL_ID]"),
        ("mrn: A-4455-77", "mrn:", "[MEDICAL_ID]"),
        ("call me on (555) 123 4567 today", "today", "[PHONE]"),
        ("+1 555 123 4567", "", "[PHONE]"),
        ("key gsk_abcdefghijklmnopqrstuvwx", "key", "[API_KEY]"),
        ("key AIzaSyA1234567890abcdefghijklmnopqrstu", "key", "[API_KEY]"),
        ("token ghp_abcdefghijklmnop1234", "token", "[API_KEY]"),
    ],
)
def test_documented_values_are_masked_and_the_words_around_them_stay(text, kept, tag):
    result = redact_pii(text)
    assert tag in result.text and kept in result.text
    assert "([PHONE]" not in result.text  # no stray opening bracket left behind
    assert redact_pii(result.text).text == result.text  # idempotent


@pytest.mark.parametrize(
    "text",
    [
        "the social worker called me at nine",
        "the model AB12CDEFGHIJKLM is out",
        "the MRN field is blank",
        "I need one two three things",
        "order 12345 shipped",
        "the code is 5521 for the gate",
    ],
)
def test_ordinary_talk_that_looks_a_little_like_a_secret_is_left_alone(text):
    assert redact_pii(text).text == text


def test_a_date_of_birth_given_as_the_answer_to_a_question_is_masked():
    # Whisper writes the agent's question and the customer's answer as two sentences.
    text = "And your date of birth. February 20, 1981. Verified."
    result = redact_pii(text)
    assert result.text == "And your date of birth. [DOB]. Verified." and "dob" in result.redacted
    assert redact_pii("My birthday is 4/5/1990.").text == "My birthday is [DOB]."
    assert redact_pii("I was born in the north of England.").text == "I was born in the north of England."
    assert redact_pii("what is your date of birth, please").text == "what is your date of birth, please"

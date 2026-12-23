"""A value in one turn is masked when the words that say what it is were in the turn before."""

from workflow.redaction import redact_in_context, redact_segments


def _seg(text, start=0.0, speaker="", words=None):
    return {"start": start, "end": start + 2, "text": text, "speaker": speaker, "words": words or []}


def test_the_answer_to_a_question_is_masked_using_the_question_before_it():
    turns = ["And your date of birth.", "February 20, 1981.", "Verified."]
    assert redact_in_context(turns) == ["And your date of birth.", "[DOB].", "Verified."]


def test_one_turn_at_a_time_would_have_missed_it():
    from workflow.redaction import redact_text

    assert redact_text("February 20, 1981.") == "February 20, 1981."


def test_the_cue_may_be_two_turns_back():
    turns = ["What is your password?", "Sorry, say again?", "my password is Sunshine2024"]
    assert "Sunshine2024" not in " ".join(redact_in_context(turns))


def test_ordinary_turns_are_unchanged_and_the_count_is_kept():
    turns = ["Thanks for calling.", "I was charged twice.", "", "Let me fix that."]
    assert redact_in_context(turns) == turns


def test_a_turn_is_never_changed_by_a_later_turn():
    assert redact_in_context(["February 20, 1981.", "And your date of birth."]) == [
        "February 20, 1981.",
        "And your date of birth.",
    ]


def test_a_value_that_straddles_two_turns_falls_back_to_masking_the_turn_alone():
    turns = ["my card is 4111 1111", "1111 1111 thanks", "4111 1111 1111 1111"]
    out = redact_in_context(turns)
    assert len(out) == 3 and out[2] == "[CREDIT_CARD]"


def test_segments_keep_timing_and_speaker_and_mask_across_turns():
    words = [{"start": 0.0, "end": 0.5, "word": "1981.", "probability": 0.9}]
    segs = [
        _seg("And your date of birth.", 0.0, "Customer"),
        _seg("February 20, 1981.", 3.0, "Agent", words),
        _seg(
            "Verified.",
            6.0,
            "Customer",
            [{"start": 6.0, "end": 6.5, "word": "Verified.", "probability": 0.9}],
        ),
    ]
    out = redact_segments(segs)
    assert [s["text"] for s in out] == ["And your date of birth.", "[DOB].", "Verified."]
    assert [s["speaker"] for s in out] == ["Customer", "Agent", "Customer"]
    assert out[1]["start"] == 3.0 and out[1]["end"] == 5.0
    assert out[1]["words"] == []  # a turn with a mask loses its per-word detail
    assert out[2]["words"][0]["word"] == "Verified."  # a clean turn keeps it


def test_segments_accept_plain_strings_and_none():
    assert redact_segments(None) == []
    assert redact_segments(["call me on 555-123-4567"])[0]["text"] == "call me on [PHONE]"

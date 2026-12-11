"""Phase 6b: the eight question kinds, without a database."""

from decimal import Decimal

import pytest

from school_api.modules.exams import questions as q

TEN = Decimal("10.00")

CHOICE = {"options": [{"id": "a", "text": "۲"}, {"id": "b", "text": "۳"}], "correct": "b"}


def test_choice_keys_are_checked_and_never_shown_while_answering() -> None:
    data = q.clean_data("single_choice", "۱+۲؟", CHOICE)
    assert q.public_data("single_choice", data, ["b", "a"]) == {
        "options": [{"id": "b", "text": "۳"}, {"id": "a", "text": "۲"}]
    }
    assert q.score("single_choice", data, {"choice": "b"}, TEN) == TEN
    assert q.score("single_choice", data, {"choice": "a"}, TEN) == Decimal("0.00")
    assert q.score("single_choice", data, None, TEN) == Decimal("0.00")
    with pytest.raises(q.QuestionError):
        q.clean_data("single_choice", "x", {**CHOICE, "correct": "z"})
    with pytest.raises(q.QuestionError):  # the same option twice
        q.clean_data(
            "single_choice",
            "x",
            {"options": [{"id": "a", "text": "ي"}, {"id": "b", "text": "ی"}], "correct": "a"},
        )
    with pytest.raises(q.QuestionError):
        q.clean_response("single_choice", data, {"choice": "z"})


def test_multi_choice_all_or_nothing_or_partial() -> None:
    opts = [{"id": i, "text": t} for i, t in (("a", "۱"), ("b", "۲"), ("c", "۳"), ("d", "۴"))]
    strict = q.clean_data("multi_choice", "عددهای زوج", {"options": opts, "correct": ["b", "d"]})
    assert q.score("multi_choice", strict, {"choices": ["b", "d"]}, TEN) == TEN
    assert q.score("multi_choice", strict, {"choices": ["b"]}, TEN) == Decimal("0.00")
    partial = q.clean_data(
        "multi_choice", "عددهای زوج", {"options": opts, "correct": ["b", "d"], "partial": True}
    )
    assert q.score("multi_choice", partial, {"choices": ["b"]}, TEN) == Decimal("5.00")
    # A wrong pick cancels a right one; never below zero.
    assert q.score("multi_choice", partial, {"choices": ["b", "a"]}, TEN) == Decimal("0.00")
    assert q.score("multi_choice", partial, {"choices": ["a", "c"]}, TEN) == Decimal("0.00")


def test_true_false_and_short_answer_with_persian_normalisation() -> None:
    tf = q.clean_data("true_false", "زمین گرد است.", {"correct": True})
    assert q.score("true_false", tf, {"value": True}, TEN) == TEN
    assert q.score("true_false", tf, {"value": False}, TEN) == Decimal("0.00")
    short = q.clean_data("short_answer", "پایتخت ایران؟", {"accepted": ["تهران"]})
    assert q.score("short_answer", short, {"text": "  تهران "}, TEN) == TEN
    num = q.clean_data("short_answer", "۶ در ۲؟", {"accepted": ["12"]})
    assert q.score("short_answer", num, {"text": "۱۲"}, TEN) == TEN
    kaf = q.clean_data("short_answer", "?", {"accepted": ["کتاب یک"]})
    assert q.score("short_answer", kaf, {"text": "كتاب يك"}, TEN) == TEN  # Arabic kaf and yeh
    assert q.score("short_answer", kaf, {"text": ""}, TEN) == Decimal("0.00")


def test_fill_blank_needs_one_marker_per_blank_and_scores_per_blank() -> None:
    with pytest.raises(q.QuestionError):
        q.clean_data(
            "fill_blank",
            "آب در ___ درجه می‌جوشد",
            {"blanks": [{"accepted": ["100"]}, {"accepted": ["x"]}]},
        )
    data = q.clean_data(
        "fill_blank",
        "آب در ___ درجه می‌جوشد و در ___ درجه یخ می‌زند",
        {"blanks": [{"accepted": ["100", "صد"]}, {"accepted": ["0", "صفر"]}]},
    )
    assert q.public_data("fill_blank", data, None) == {"blanks": 2}
    assert q.score("fill_blank", data, {"blanks": ["صد", "۰"]}, TEN) == TEN
    assert q.score("fill_blank", data, {"blanks": ["۱۰۰", "۴"]}, TEN) == Decimal("5.00")
    with pytest.raises(q.QuestionError):
        q.clean_response("fill_blank", data, {"blanks": ["100"]})


def test_matching_hides_the_pairing_behind_per_attempt_tokens() -> None:
    data = q.clean_data(
        "matching",
        "وصل کنید",
        {
            "pairs": [
                {"id": "1", "left": "ایران", "right": "تهران"},
                {"id": "2", "left": "ترکیه", "right": "آنکارا"},
                {"id": "3", "left": "عراق", "right": "بغداد"},
            ]
        },
    )
    order = ["3", "1", "2"]
    shown = q.public_data("matching", data, order)
    assert [r["id"] for r in shown["right"]] == ["r1", "r2", "r3"]
    assert [r["text"] for r in shown["right"]] == ["بغداد", "تهران", "آنکارا"]
    # ایران -> تهران (r2), ترکیه -> آنکارا (r3), عراق -> بغداد (r1)
    sent = {"matches": {"1": "r2", "2": "r3", "3": "r1"}}
    stored = q.clean_response("matching", data, sent, order)
    assert stored == {"matches": {"1": "1", "2": "2", "3": "3"}}
    assert q.score("matching", data, stored, Decimal("9")) == Decimal("9.00")
    assert q.public_response("matching", data, stored, order) == sent
    half = q.clean_response("matching", data, {"matches": {"1": "r2", "2": "r1"}}, order)
    assert q.score("matching", data, half, Decimal("9")) == Decimal("3.00")
    with pytest.raises(q.QuestionError):
        q.clean_response("matching", data, {"matches": {"1": "1"}}, order)


def test_essay_waits_for_a_person_and_image_questions_are_choices() -> None:
    essay = q.clean_data("essay", "درباره چرخه آب بنویسید.", {"max_words": 200})
    assert q.score("essay", essay, {"text": "..."}, TEN) is None
    assert q.is_correct("essay", essay, {"text": "..."}) is None
    with pytest.raises(q.QuestionError):
        q.clean_data("essay", "x", {"max_words": 0})
    img = q.clean_data("image", "این شکل کدام است؟", CHOICE)
    assert q.score("image", img, {"choice": "b"}, TEN) == TEN
    with pytest.raises(q.QuestionError):
        q.clean_data("unknown", "x", {})

"""The eight question kinds: what a question stores, what a learner sees, what an answer
looks like, and how an answer is scored. Pure functions, no database.

Stored `data` (the answer key included) per kind:
- single_choice, image: {"options": [{"id", "text"}], "correct": "<option id>"}
- multi_choice: {"options": [...], "correct": ["<id>", ...], "partial": bool}
- true_false: {"correct": true | false}
- fill_blank: {"blanks": [{"accepted": ["...", ...]}]}; the prompt marks each blank "___"
- matching: {"pairs": [{"id", "left", "right"}]}; a learner matches each left to a right
- short_answer: {"accepted": ["...", ...]}
- essay: {"max_words": int | null}; graded by a person

Responses (what a learner sends):
- single_choice, image: {"choice": "<id>"}; multi_choice: {"choices": [ids]}
- true_false: {"value": bool}; fill_blank: {"blanks": [str]}
- matching: {"matches": {"<left id>": "<right id>"}}; short_answer, essay: {"text": str}

Scores are Decimals with two places, never above the question's points. Text answers are
compared after normalisation (Unicode NFKC, Persian and Arabic digits and letters folded,
spaces collapsed, case folded), so "۱۲" equals "12" and "ي" equals "ی".
"""

import random
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

MAX_OPTIONS = 8
MAX_PAIRS = 10
MAX_BLANKS = 10
MAX_ACCEPTED = 10
MAX_TEXT = 500
MAX_ESSAY = 20_000
BLANK = "___"

CHOICE_KINDS = ("single_choice", "image")
AUTO_KINDS = (
    "single_choice",
    "image",
    "multi_choice",
    "true_false",
    "fill_blank",
    "matching",
    "short_answer",
)


class QuestionError(ValueError):
    """The question (or answer) does not have the shape its kind needs."""

    def __init__(self, message: str, field: str = "data") -> None:
        super().__init__(message)
        self.field = field


_FOLD = str.maketrans(
    {
        **{chr(0x06F0 + i): str(i) for i in range(10)},  # Persian digits
        **{chr(0x0660 + i): str(i) for i in range(10)},  # Arabic-Indic digits
        "\u064a": "\u06cc",  # Arabic yeh -> Persian yeh
        "\u0649": "\u06cc",  # alef maksura -> Persian yeh
        "\u0643": "\u06a9",  # Arabic kaf -> Persian keheh
        "\u0629": "\u0647",  # teh marbuta -> heh
        "\u200c": " ",  # zero-width non-joiner
        "\u200e": "",
        "\u200f": "",
        "\u0640": "",  # tatweel
    }
)


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).translate(_FOLD)
    return re.sub(r"\s+", " ", folded).strip().casefold()


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _text(value: Any, field: str, limit: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip():
        raise QuestionError("Text is required", field)
    if len(value) > limit:
        raise QuestionError(f"At most {limit} characters", field)
    return value.strip()


def _ids_unique(items: list[dict[str, Any]], field: str) -> list[str]:
    ids = [str(i.get("id", "")).strip() for i in items]
    if any(not i or len(i) > 20 for i in ids) or len(set(ids)) != len(ids):
        raise QuestionError("Every item needs its own short id", field)
    return ids


def _options(data: dict[str, Any]) -> list[dict[str, str]]:
    raw = data.get("options")
    if not isinstance(raw, list) or not 2 <= len(raw) <= MAX_OPTIONS:
        raise QuestionError(f"Give 2 to {MAX_OPTIONS} options", "data.options")
    if not all(isinstance(o, dict) for o in raw):
        raise QuestionError("Options must be objects", "data.options")
    ids = _ids_unique(raw, "data.options")
    texts = [_text(o.get("text"), "data.options") for o in raw]
    if len({normalize(t) for t in texts}) != len(texts):
        raise QuestionError("Two options say the same thing", "data.options")
    return [{"id": i, "text": t} for i, t in zip(ids, texts, strict=True)]


def _accepted(raw: Any, field: str) -> list[str]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_ACCEPTED:
        raise QuestionError(f"Give 1 to {MAX_ACCEPTED} accepted answers", field)
    return [_text(a, field) for a in raw]


def clean_data(kind: str, prompt: str, data: Any) -> dict[str, Any]:
    """Validate and normalise a question's data for its kind; raises QuestionError."""
    if not isinstance(data, dict):
        raise QuestionError("Question data must be an object")
    if kind in CHOICE_KINDS:
        options = _options(data)
        correct = data.get("correct")
        if correct not in {o["id"] for o in options}:
            raise QuestionError("Mark the correct option", "data.correct")
        return {"options": options, "correct": correct}
    if kind == "multi_choice":
        options = _options(data)
        correct = data.get("correct")
        ids = {o["id"] for o in options}
        if (
            not isinstance(correct, list)
            or not correct
            or not set(correct) <= ids
            or len(set(correct)) != len(correct)
        ):
            raise QuestionError("Mark at least one correct option", "data.correct")
        return {
            "options": options,
            "correct": sorted(correct),
            "partial": bool(data.get("partial")),
        }
    if kind == "true_false":
        if not isinstance(data.get("correct"), bool):
            raise QuestionError("Say whether the statement is true", "data.correct")
        return {"correct": data["correct"]}
    if kind == "fill_blank":
        blanks = data.get("blanks")
        if not isinstance(blanks, list) or not 1 <= len(blanks) <= MAX_BLANKS:
            raise QuestionError(f"Give 1 to {MAX_BLANKS} blanks", "data.blanks")
        if prompt.count(BLANK) != len(blanks):
            raise QuestionError(
                f"The text must mark each blank with {BLANK} (one per blank)", "prompt"
            )
        return {
            "blanks": [
                {
                    "accepted": _accepted(
                        b.get("accepted") if isinstance(b, dict) else None, "data.blanks"
                    )
                }
                for b in blanks
            ]
        }
    if kind == "matching":
        pairs = data.get("pairs")
        if not isinstance(pairs, list) or not 2 <= len(pairs) <= MAX_PAIRS:
            raise QuestionError(f"Give 2 to {MAX_PAIRS} pairs", "data.pairs")
        if not all(isinstance(p, dict) for p in pairs):
            raise QuestionError("Pairs must be objects", "data.pairs")
        pair_ids = _ids_unique(pairs, "data.pairs")
        out = [
            {
                "id": i,
                "left": _text(p.get("left"), "data.pairs"),
                "right": _text(p.get("right"), "data.pairs"),
            }
            for i, p in zip(pair_ids, pairs, strict=True)
        ]
        if len({normalize(p["right"]) for p in out}) != len(out):
            raise QuestionError("Two right-hand items say the same thing", "data.pairs")
        return {"pairs": out}
    if kind == "short_answer":
        return {"accepted": _accepted(data.get("accepted"), "data.accepted")}
    if kind == "essay":
        mw = data.get("max_words")
        if mw is not None and (
            not isinstance(mw, int) or isinstance(mw, bool) or not 1 <= mw <= 5000
        ):
            raise QuestionError("A word limit is 1 to 5000", "data.max_words")
        return {"max_words": mw}
    raise QuestionError("Unknown question kind", "kind")


def item_ids(kind: str, data: dict[str, Any]) -> list[str]:
    """The ids whose order a learner sees shuffled: options, or right-hand match items."""
    if kind in CHOICE_KINDS or kind == "multi_choice":
        return [o["id"] for o in data["options"]]
    if kind == "matching":
        return [p["id"] for p in data["pairs"]]
    return []


def shuffled(ids: list[str], rng: random.Random) -> list[str]:
    out = list(ids)
    rng.shuffle(out)
    return out


def public_data(kind: str, data: dict[str, Any], order: list[str] | None) -> dict[str, Any]:
    """What a learner may see while answering: never the key."""
    if kind in CHOICE_KINDS or kind == "multi_choice":
        by_id = {o["id"]: o for o in data["options"]}
        ids = order if order and set(order) == set(by_id) else list(by_id)
        out: dict[str, Any] = {"options": [by_id[i] for i in ids]}
        if kind == "multi_choice":
            out["choose_many"] = True
        return out
    if kind == "matching":
        pairs = data["pairs"]
        rights = {p["id"]: p["right"] for p in pairs}
        ids = order if order and set(order) == set(rights) else list(rights)
        # Right-hand items get per-attempt tokens: their real ids equal the left ids.
        return {
            "left": [{"id": p["id"], "text": p["left"]} for p in pairs],
            "right": [{"id": f"r{k + 1}", "text": rights[i]} for k, i in enumerate(ids)],
        }
    if kind == "fill_blank":
        return {"blanks": len(data["blanks"])}
    if kind == "essay":
        return {"max_words": data.get("max_words")}
    return {}


def answer_key(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    """The key as shown once results (with answers) are released."""
    if kind in CHOICE_KINDS or kind == "true_false":
        return {"correct": data["correct"]}
    if kind == "multi_choice":
        return {"correct": data["correct"]}
    if kind == "fill_blank":
        return {"blanks": [b["accepted"] for b in data["blanks"]]}
    if kind == "matching":
        return {"matches": {p["id"]: p["id"] for p in data["pairs"]}}
    if kind == "short_answer":
        return {"accepted": data["accepted"]}
    return {}


def right_tokens(data: dict[str, Any], order: list[str] | None) -> dict[str, str]:
    ids = [p["id"] for p in data["pairs"]]
    seen = order if order and set(order) == set(ids) else ids
    return {f"r{k + 1}": i for k, i in enumerate(seen)}


def public_response(
    kind: str, data: dict[str, Any], response: dict[str, Any] | None, order: list[str] | None
) -> dict[str, Any] | None:
    """A stored answer as the learner sent it (matching uses the attempt's tokens)."""
    if response is None or kind != "matching":
        return response
    back = {v: k for k, v in right_tokens(data, order).items()}
    return {
        "matches": {left: back[r] for left, r in response.get("matches", {}).items() if r in back}
    }


def clean_response(
    kind: str, data: dict[str, Any], response: Any, order: list[str] | None = None
) -> dict[str, Any] | None:
    """Validate a learner's answer; None clears it. Raises QuestionError.

    Matching answers name right-hand items by the attempt's tokens; they are stored by id.
    """
    if response is None:
        return None
    if not isinstance(response, dict):
        raise QuestionError("An answer must be an object", "response")
    if kind in CHOICE_KINDS:
        choice = response.get("choice")
        if choice is None:
            return None
        if choice not in {o["id"] for o in data["options"]}:
            raise QuestionError("Unknown option", "response.choice")
        return {"choice": choice}
    if kind == "multi_choice":
        choices = response.get("choices")
        ids = {o["id"] for o in data["options"]}
        if not isinstance(choices, list) or not set(choices) <= ids:
            raise QuestionError("Unknown option", "response.choices")
        return {"choices": sorted(set(choices))}
    if kind == "true_false":
        value = response.get("value")
        if value is None:
            return None
        if not isinstance(value, bool):
            raise QuestionError("Answer true or false", "response.value")
        return {"value": value}
    if kind == "fill_blank":
        blanks = response.get("blanks")
        n = len(data["blanks"])
        if not isinstance(blanks, list) or len(blanks) != n:
            raise QuestionError(f"Give {n} blanks", "response.blanks")
        if not all(isinstance(b, str) and len(b) <= MAX_TEXT for b in blanks):
            raise QuestionError("Each blank is short text", "response.blanks")
        return {"blanks": blanks}
    if kind == "matching":
        matches = response.get("matches")
        ids = {p["id"] for p in data["pairs"]}
        tokens = right_tokens(data, order)
        if (
            not isinstance(matches, dict)
            or not set(matches) <= ids
            or not all(isinstance(v, str) and v in tokens for v in matches.values())
        ):
            raise QuestionError("Match items from this question", "response.matches")
        return {"matches": {left: tokens[r] for left, r in matches.items()}}
    if kind in ("short_answer", "essay"):
        text = response.get("text")
        limit = MAX_ESSAY if kind == "essay" else MAX_TEXT
        if not isinstance(text, str) or len(text) > limit:
            raise QuestionError(f"Text of at most {limit} characters", "response.text")
        return {"text": text}
    raise QuestionError("Unknown question kind", "kind")


def score(
    kind: str, data: dict[str, Any], response: dict[str, Any] | None, points: Decimal
) -> Decimal | None:
    """Points for an answer by the key, or None when a person must grade it (essay)."""
    if kind == "essay":
        return None
    if response is None:
        return Decimal("0.00")
    fraction = Decimal(0)
    if kind in CHOICE_KINDS:
        fraction = Decimal(1 if response.get("choice") == data["correct"] else 0)
    elif kind == "true_false":
        fraction = Decimal(1 if response.get("value") is data["correct"] else 0)
    elif kind == "multi_choice":
        chosen, correct = set(response.get("choices", [])), set(data["correct"])
        if data.get("partial"):
            hits, wrong = len(chosen & correct), len(chosen - correct)
            fraction = Decimal(max(0, hits - wrong)) / Decimal(len(correct))
        else:
            fraction = Decimal(1 if chosen == correct else 0)
    elif kind == "fill_blank":
        blanks = data["blanks"]
        given = response.get("blanks", [])
        right = sum(
            1
            for b, g in zip(blanks, given, strict=False)
            if normalize(g) in {normalize(a) for a in b["accepted"]}
        )
        fraction = Decimal(right) / Decimal(len(blanks))
    elif kind == "matching":
        pairs = data["pairs"]
        matches = response.get("matches", {})
        right = sum(1 for p in pairs if matches.get(p["id"]) == p["id"])
        fraction = Decimal(right) / Decimal(len(pairs))
    elif kind == "short_answer":
        text = normalize(response.get("text", ""))
        fraction = Decimal(1 if text and text in {normalize(a) for a in data["accepted"]} else 0)
    return _q2(points * fraction)


def is_correct(kind: str, data: dict[str, Any], response: dict[str, Any] | None) -> bool | None:
    """Full marks by the key (for analytics); None for essays."""
    pts = score(kind, data, response, Decimal(1))
    return None if pts is None else pts == Decimal("1.00")

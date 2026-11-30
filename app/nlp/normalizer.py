"""Arabic & Egyptian/Gulf dialect text normalization and tokenization utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Arabic diacritics (tashkeel) and tatweel
_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_REPEATED_CHARS_RE = re.compile(r"(.)\1{2,}")
_ARABIC_PUNCT_RE = re.compile(r"[،؛؟«»ـ…\"'`~!@#$%^&*()_+=\-\[\]{};:,.<>/?\\|]+")
_WHITESPACE_RE = re.compile(r"\s+")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_MENTION_RE = re.compile(r"@\w+")

# Common emoji range matcher (covers standard emoticons, dingbats, symbols)
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U00002600-\U000027BF"
    "\U0001FA00-\U0001FAFF"
    "]",
    flags=re.UNICODE,
)

# Egyptian/Levantine circumfix negation patterns like معجبنيش / موصلش / منصحش / متستاهلش
_CIRCUMFIX_NEG_RE = re.compile(r"^(?:ما|م)([\u0621-\u064A]{3,})ش$")

_CHAR_TRANSLATION = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
        "ؤ": "و",
        "ئ": "ي",
        "گ": "ك",
        "پ": "ب",
        "چ": "ج",
        "ڤ": "ف",
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
    }
)

ARABIC_STOPWORDS = frozenset(
    {
        "من",
        "في",
        "علي",
        "الي",
        "عن",
        "مع",
        "هذا",
        "هذه",
        "ده",
        "دي",
        "دول",
        "اللي",
        "الذي",
        "التي",
        "كان",
        "كانت",
        "يكون",
        "هو",
        "هي",
        "هم",
        "انا",
        "انت",
        "انتي",
        "احنا",
        "نحن",
        "بس",
        "يعني",
        "عشان",
        "علشان",
        "لو",
        "او",
        "و",
        "ف",
        "ب",
        "ل",
        "يا",
        "ان",
        "انه",
        "انها",
        "كل",
        "بعد",
        "قبل",
        "عند",
        "عندي",
        "فيه",
        "فيها",
        "جدا",
        "اوي",
        "خالص",
        "كده",
        "كدا",
        "ايه",
        "ليه",
        "ازاي",
        "فين",
        "امتي",
        "بقي",
        "برضو",
        "برده",
        "لسه",
        "خلاص",
        "والله",
        "ياريت",
        "حد",
        "حاجه",
        "شئ",
        "شي",
        "تم",
        "مره",
        "مرات",
    }
)


@dataclass(frozen=True)
class NormalizedResult:
    """Structured output from Arabic text normalization."""

    original: str
    normalized: str
    tokens: list[str]
    emojis: list[str]
    has_elongation: bool
    has_exclamation: bool
    has_question: bool


def normalize_arabic(text: str) -> str:
    """Normalize Arabic/dialect text for consistent matching and ML feature extraction."""
    if not text:
        return ""

    cleaned = _URL_RE.sub(" ", text)
    cleaned = _MENTION_RE.sub(" ", cleaned)
    # Separate emojis with spaces so they become standalone tokens
    cleaned = _EMOJI_RE.sub(lambda m: f" {m.group(0)} ", cleaned)
    cleaned = _DIACRITICS_RE.sub("", cleaned)
    cleaned = cleaned.translate(_CHAR_TRANSLATION)
    cleaned = _REPEATED_CHARS_RE.sub(r"\1", cleaned)
    cleaned = _ARABIC_PUNCT_RE.sub(" ", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip().lower()
    return cleaned


def strip_common_prefix(token: str) -> str:
    """Conservatively strip common Arabic proclitics when safe."""
    if len(token) > 4 and token.startswith(("وال", "بال", "كال", "فال")):
        return token[3:]
    if len(token) > 3 and token.startswith(("ال", "لل")):
        return token[2:]
    return token


def unpack_circumfix_negation(token: str) -> tuple[bool, str]:
    """Detect Egyptian/Levantine circumfix negation (e.g., معجبنيش -> True, عجبني)."""
    match = _CIRCUMFIX_NEG_RE.match(token)
    if match:
        return True, match.group(1)
    return False, token


def analyze_surface(text: str) -> NormalizedResult:
    """Produce normalized text, tokens, emojis, and stylistic emphasis flags."""
    emojis = _EMOJI_RE.findall(text or "")
    has_elongation = bool(_REPEATED_CHARS_RE.search(text or ""))
    has_exclamation = "!" in (text or "")
    has_question = ("؟" in (text or "")) or ("?" in (text or ""))
    normalized = normalize_arabic(text)
    tokens = [tok for tok in normalized.split(" ") if tok]
    return NormalizedResult(
        original=text,
        normalized=normalized,
        tokens=tokens,
        emojis=emojis,
        has_elongation=has_elongation,
        has_exclamation=has_exclamation,
        has_question=has_question,
    )

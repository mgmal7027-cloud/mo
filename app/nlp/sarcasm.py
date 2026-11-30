"""Sarcasm & multi-dialect (Egyptian, Gulf, Levantine, Maghrebi) detection helpers."""

from __future__ import annotations

import re

# Sarcasm cues: ironic praise paired with failure, delay, or complaint
_SARCASM_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(برافو|شاطرين|عاش|يا سلام|ما شاء الله|تسلم ايدكم|شكرا).*?(اتاخر|اتاخرت|متاخر|اسبوع|يومين|ساعتين|بايظ|مكسور|تجاهل|مبيردوش|محدش بيرد|نصب|فاشل)"),
        "مدح ساخر مقترن بتأخير أو عطل",
    ),
    (
        re.compile(r"(احلي|اجمل|اروع|افضل).*?(مقلب|خساره|زباله|قرف|خيبه امل)"),
        "تهكم باستخدام صيغة تفضيل مع وصف سلبي",
    ),
    (
        re.compile(r"(مبروك|تحفه|جميل|هايل).*?(فلوس على الفاضي|فلوسي اترمت|مش شغال|عطلان|باظ)"),
        "مدح ظاهري يليه شكوى صريحة",
    ),
    (
        re.compile(r"(كتر خيركم|شكرا اوي|يعطيكم العافيه).*?(قفلتوا|لغيتوا|رفضتوا|طنش|تطنيش|غلط)"),
        "شكر ساخر على رفض أو تجاهل",
    ),
]

_GULF_MARKERS = frozenset(
    {"وايد", "زين", "زينه", "خايس", "خايسه", "يهبل", "ماشي", "وش", "ليش", "مره", "ابدا", "تكفى", "فديت", "يستاهل"}
)
_LEVANTINE_MARKERS = frozenset(
    {"كتير", "منيح", "منيحه", "هيك", "شو", "بدي", "مو", "عنجد", "بيجنن", "مرتب", "زباله", "مقرف"}
)
_MAGHREBI_MARKERS = frozenset(
    {"بزاف", "مزيان", "مزيانه", "زوين", "زوينه", "خايب", "خايبه", "عيان", "عيانه", "واعر", "شحال", "علاش"}
)
_EGYPTIAN_MARKERS = frozenset(
    {"اوي", "جدا", "تحفه", "جامد", "فشخ", "مش", "مفيش", "معجبنيش", "موصلش", "اوردر", "خالص", "ازاي", "عشان", "ده", "دي"}
)


def detect_sarcasm(normalized_text: str) -> tuple[bool, str | None]:
    """Detect likely sarcastic praise in Arabic customer feedback."""
    if not normalized_text:
        return False, None
    for pattern, reason in _SARCASM_PATTERNS:
        if pattern.search(normalized_text):
            return True, reason
    return False, None


def detect_dialect(normalized_text: str, was_arabizi: bool = False) -> str:
    """Identify the dominant Arabic dialect or Franco-Arabic style."""
    if was_arabizi:
        return "فرنكوأراب (Arabizi)"

    tokens = set(normalized_text.split())
    scores = {
        "مصري": len(tokens & _EGYPTIAN_MARKERS),
        "خليجي": len(tokens & _GULF_MARKERS),
        "شامي": len(tokens & _LEVANTINE_MARKERS),
        "مغاربي": len(tokens & _MAGHREBI_MARKERS),
    }
    best_dialect, best_count = max(scores.items(), key=lambda x: x[1])
    if best_count == 0:
        return "عربية عامة / فصحى"
    return best_dialect

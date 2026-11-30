"""Franco-Arabic (Arabizi) detection and conversion into normalized Arabic text."""

from __future__ import annotations

import re

# Common Franco-Arabic / Arabizi e-commerce & sentiment vocabulary
ARABIZI_PHRASE_MAP: dict[str, str] = {
    "msh we7esh": "مش وحش",
    "mesh we7esh": "مش وحش",
    "msh 7elw": "مش حلو",
    "mesh 7elw": "مش حلو",
    "msh kwayes": "مش كويس",
    "msh shghal": "مش شغال",
    "msh shaghal": "مش شغال",
    "zay el fol": "زي الفل",
    "zay elfol": "زي الفل",
    "meya meya": "ميه ميه",
    "100 100": "ميه ميه",
    "a5er mara": "اخر مره",
    "akher mara": "اخر مره",
    "mafeesh e7tiram": "مفيش احترام",
    "mafish e7tiram": "مفيش احترام",
    "m7dsh byrod": "محدش بيرد",
    "ma7adesh byrod": "محدش بيرد",
    "teslam eedak": "تسلم ايدك",
    "teslam edkom": "تسلم ايدكم",
}

ARABIZI_WORD_MAP: dict[str, str] = {
    # Negation & connectors
    "msh": "مش",
    "mesh": "مش",
    "mfish": "مفيش",
    "mafeesh": "مفيش",
    "mafish": "مفيش",
    "la": "لا",
    "la2": "لا",
    "bas": "بس",
    "bs": "بس",
    "bardo": "برضو",
    "bardoo": "برضو",
    "kaman": "كمان",
    "gedan": "جدا",
    "geddan": "جدا",
    "gdn": "جدا",
    "awi": "اوي",
    "awy": "اوي",
    "2wi": "اوي",
    "2wy": "اوي",
    "khales": "خالص",
    "5ales": "خالص",
    "bgd": "بجد",
    "begad": "بجد",
    "wlahi": "والله",
    "wallahi": "والله",
    "el": "ال",
    "da": "ده",
    "de": "دي",
    "di": "دي",
    "fash5": "فشخ",
    "fashkh": "فشخ",
    # Positive words
    "to7fa": "تحفه",
    "tohfa": "تحفه",
    "7elw": "حلو",
    "helw": "حلو",
    "7elwa": "حلوه",
    "helwa": "حلوه",
    "kwayes": "كويس",
    "kwayesa": "كويسه",
    "kwaysa": "كويسه",
    "kways": "كويس",
    "gamed": "جامد",
    "gamda": "جامده",
    "momtaz": "ممتاز",
    "momtaza": "ممتازه",
    "raw3a": "روعه",
    "gamil": "جميل",
    "gamila": "جميله",
    "tamam": "تمام",
    "tmm": "تمام",
    "shukran": "شكرا",
    "shokran": "شكرا",
    "asli": "اصلي",
    "asly": "اصلي",
    "saree3": "سريع",
    "sari3": "سريع",
    "mo7taram": "محترم",
    "mohtaram": "محترم",
    "nedeef": "نضيف",
    "nedifa": "نضيفه",
    "sheek": "شيك",
    "yestahel": "يستاهل",
    "testahel": "تستاهل",
    "3agabni": "عجبني",
    "7abito": "حبيته",
    "mabsoot": "مبسوط",
    "perfect": "ممتاز",
    "amazing": "رائع",
    "great": "ممتاز",
    "good": "كويس",
    "fast": "سريع",
    "nice": "حلو",
    # Negative words
    "we7esh": "وحش",
    "we7sha": "وحشه",
    "wehesh": "وحش",
    "zeft": "زفت",
    "zft": "زفت",
    "zebala": "زباله",
    "zbala": "زباله",
    "2araf": "قرف",
    "araf": "قرف",
    "mo2ref": "مقرف",
    "fashel": "فاشل",
    "fashla": "فاشله",
    "bayez": "بايظ",
    "bayza": "بايظه",
    "baz": "باظ",
    "bazet": "باظت",
    "maksoor": "مكسور",
    "metkasar": "متكسر",
    "ghali": "غالي",
    "8ali": "غالي",
    "ghalya": "غاليه",
    "8alya": "غاليه",
    "bat2": "بطيء",
    "batee2": "بطيء",
    "bati2": "بطيء",
    "eta5ar": "اتاخر",
    "et2a5ar": "اتاخر",
    "et2akhar": "اتاخر",
    "ta5eer": "تاخير",
    "ta2kheer": "تاخير",
    "nasb": "نصب",
    "nasaben": "نصابين",
    "nasabeen": "نصابين",
    "ma2lab": "مقلب",
    "maqlab": "مقلب",
    "5osara": "خساره",
    "khosara": "خساره",
    "nedemt": "ندمت",
    "ma3agabnish": "معجبنيش",
    "ma3gbnesh": "معجبنيش",
    "mawasalsh": "موصلش",
    "bad": "سيئ",
    "terrible": "زفت",
    "worst": "اسوا",
    "slow": "بطيء",
    "late": "متاخر",
    "broken": "مكسور",
    "scam": "نصب",
    "expensive": "غالي",
    # Domain nouns
    "order": "اوردر",
    "elorder": "الاوردر",
    "el-order": "الاوردر",
    "delivery": "توصيل",
    "shipping": "شحن",
    "product": "منتج",
    "elproduct": "المنتج",
    "5ama": "خامه",
    "khama": "خامه",
    "el5ama": "الخامه",
    "se3r": "سعر",
    "else3r": "السعر",
    "flous": "فلوس",
    "floos": "فلوس",
    "mandoob": "مندوب",
    "elmandoob": "المندوب",
    "app": "تطبيق",
    "elapp": "التطبيق",
    "application": "ابلكيشن",
    "support": "دعم",
    "service": "خدمه",
    "quality": "جوده",
    "price": "سعر",
    "packaging": "تغليف",
    "ta8leef": "تغليف",
    "taghleef": "تغليف",
    "wasal": "وصل",
    "beyhaneg": "بيهنج",
    "behaneg": "بيهنج",
    "bey3ala2": "بيعلق",
}

_LATIN_TOKEN_RE = re.compile(r"[a-zA-Z0-9']+")
_ARABIZI_DIGIT_HINT_RE = re.compile(r"[a-zA-Z]+[2356789][a-zA-Z]*|[2356789][a-zA-Z]+")


def _phonetic_fallback(word: str) -> str:
    """Fallback transliteration for unknown Arabizi words using digit-letter rules."""
    if not _ARABIZI_DIGIT_HINT_RE.search(word):
        return word
    mapping = {
        "2": "ا",
        "3": "ع",
        "5": "خ",
        "6": "ط",
        "7": "ح",
        "8": "غ",
        "9": "ق",
        "sh": "ش",
        "kh": "خ",
        "th": "ث",
        "gh": "غ",
        "a": "ا",
        "e": "ي",
        "i": "ي",
        "o": "و",
        "u": "و",
        "b": "ب",
        "t": "ت",
        "g": "ج",
        "d": "د",
        "r": "ر",
        "z": "ز",
        "s": "س",
        "f": "ف",
        "k": "ك",
        "l": "ل",
        "m": "م",
        "n": "ن",
        "h": "ه",
        "w": "و",
        "y": "ي",
    }
    out = word.lower()
    for k in ("sh", "kh", "th", "gh"):
        out = out.replace(k, mapping[k])
    return "".join(mapping.get(ch, ch) for ch in out)


def convert_arabizi_if_present(text: str) -> tuple[str, bool]:
    """Detect Franco-Arabic/English review tokens and convert them into Arabic equivalents."""
    if not text:
        return "", False

    latin_tokens = _LATIN_TOKEN_RE.findall(text)
    if not latin_tokens:
        return text, False

    lowered = text.lower()
    converted = lowered
    replaced_any = False

    # 1. Replace multi-word Arabizi phrases first
    for phrase, ar_phrase in ARABIZI_PHRASE_MAP.items():
        if phrase in converted:
            converted = converted.replace(phrase, ar_phrase)
            replaced_any = True

    # 2. Replace individual Arabizi / English feedback tokens
    def _replace_tok(match: re.Match[str]) -> str:
        nonlocal replaced_any
        raw = match.group(0)
        low = raw.lower()
        if low in ARABIZI_WORD_MAP:
            replaced_any = True
            return ARABIZI_WORD_MAP[low]
        # Handle common "el..." definite article prefix in Arabizi (e.g., elkhama -> الخامه)
        if low.startswith("el") and len(low) > 4 and low[2:] in ARABIZI_WORD_MAP:
            replaced_any = True
            return "ال" + ARABIZI_WORD_MAP[low[2:]]
        fallback = _phonetic_fallback(low)
        if fallback != low:
            replaced_any = True
        return fallback

    converted = _LATIN_TOKEN_RE.sub(_replace_tok, converted)
    # Attach Arabic definite article "ال" directly to the following Arabic word
    converted = re.sub(r"(?:^|\s)ال\s+([\u0621-\u064A])", r" ال\1", converted).strip()
    return (converted if replaced_any else text), replaced_any

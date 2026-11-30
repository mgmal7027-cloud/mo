"""Hybrid Egyptian & Multi-Dialect Arabic NLP engine (ABSA, Sarcasm, Arabizi, Benchmarking)."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion

from .arabizi import convert_arabizi_if_present
from .dataset import TRAINING_DATA
from .lexicon import (
    CATEGORY_KEYWORDS,
    EMOJI_SENTIMENTS,
    INTENSIFIERS,
    NEGATION_WORDS,
    NEGATIVE_WORDS,
    PHRASE_SENTIMENTS,
    POSITIVE_WORDS,
)
from .normalizer import (
    ARABIC_STOPWORDS,
    analyze_surface,
    normalize_arabic,
    strip_common_prefix,
    unpack_circumfix_negation,
)
from .sarcasm import detect_dialect, detect_sarcasm

SENTIMENT_LABELS = ["إيجابي", "سلبي", "محايد"]
CATEGORY_LABELS = [
    "الشحن والتوصيل",
    "جودة المنتج",
    "السعر والقيمة",
    "خدمة العملاء",
    "تجربة التطبيق والموقع",
    "رأي عام",
]

DEFAULT_DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "custom_feedback.json"

_CLAUSE_SPLIT_RE = re.compile(
    r"(?:\s+(?:بس|لكن|ولكن|مع ان|رغم ان|الا ان|غير ان)\s+|[,،؛\n]+)"
)


@dataclass
class TokenHighlight:
    """Word-level explanation for why a comment received its score."""

    token: str
    impact: str  # "positive" | "negative" | "negation" | "intensifier"
    weight: float


def _softmax_probs(scores: dict[str, float]) -> dict[str, float]:
    max_val = max(scores.values())
    exps = {k: math.exp(v - max_val) for k, v in scores.items()}
    total = sum(exps.values()) or 1.0
    return {k: round(v / total, 4) for k, v in exps.items()}


def _suggest_reply(sentiment: str, category: str, is_sarcastic: bool = False) -> str:
    """Generate an actionable Egyptian/Arabic customer service reply template."""
    if is_sarcastic or sentiment == "سلبي":
        templates = {
            "الشحن والتوصيل": "بنعتذر لحضرتك جداً عن التأخير أو أي مشكلة حصلت في التوصيل. ممكن تبعتلنا رقم الطلب في رسالة خاصة عشان نتابعه فوراً ونعوضك؟",
            "جودة المنتج": "حقك علينا وبنعتذر عن تجربة المنتج غير المرضية. الجودة أولوية عندنا، ابعتلنا رقم الطلب وصورة للمنتج وهنرتب استبدال أو استرجاع فوري.",
            "السعر والقيمة": "نقدّر ملاحظتك جداً! بنسعى دايماً نقدم أفضل قيمة مقابل السعر، وهننقل رأيك لفريق التسعير. تقدر تتابع عروضنا الأسبوعية الجاية.",
            "خدمة العملاء": "بنعتذر جداً عن أي تقصير في الرد أو التعامل. ده مش مستوانا المعتاد، وهنتواصل معاك فوراً لحل مشكلتك ومتابعة الشكوى.",
            "تجربة التطبيق والموقع": "آسفين جداً على المشكلة التقنية اللي واجهتك! فريقنا التقني هيراجع المشكلة فوراً، وممكن تبعتلنا نوع الموبايل أو لقطة شاشة في الخاص.",
            "رأي عام": "بنعتذر لحضرتك على التجربة السيئة. رأيك يهمنا جداً، يا ريت تتواصل معانا بالتفاصيل عشان نقدر نحل المشكلة ونرضيك.",
        }
        return templates.get(category, templates["رأي عام"])

    if sentiment == "إيجابي":
        templates = {
            "الشحن والتوصيل": "سعداء جداً إن الطلب وصلك بسرعة وبأحسن حالة! شكراً لثقتك فينا ونورتنا.",
            "جودة المنتج": "الحمد لله إن المنتج وجودته عجبوك! تسلم على كلامك الحلو ومستنيينك دايماً.",
            "السعر والقيمة": "مبسوطين إن السعر والعرض عجبوك! دايماً بنحاول نوفر أحسن جودة بأفضل سعر.",
            "خدمة العملاء": "شكراً لذوقك! خدمة العملاء دايماً في خدمتك ونتشرف بيك في أي وقت.",
            "تجربة التطبيق والموقع": "سعداء إن التطبيق كان سهل وسلس معاك! لو عندك أي اقتراح لتطويره يسعدنا نسمعه.",
            "رأي عام": "شكراً جداً على رأيك الجميل وثقتك فينا! كلامك بيدينا دافع كبير نقدم الأحسن دايماً.",
        }
        return templates.get(category, templates["رأي عام"])

    return "أهلاً بحضرتك! شكراً لتواصلك معانا، لو عندك أي استفسار أو محتاج مساعدة فريقنا جاهز يرد عليك فوراً."


def _build_executive_summary(
    summary: dict[str, Any],
    category_breakdown: list[dict[str, Any]],
    top_neg: list[dict[str, Any]],
) -> str:
    """Generate an Arabic executive insight summary from batch analytics."""
    total = summary["total"]
    if total == 0:
        return "لا توجد بيانات كافية لإنشاء ملخص."

    pos_pct = summary["positive_pct"]
    neg_pct = summary["negative_pct"]
    urgent = summary["urgent_count"]
    sarcastic = summary.get("sarcastic_count", 0)

    worst_cat = None
    if category_breakdown:
        candidates = [c for c in category_breakdown if c["negative"] > 0]
        if candidates:
            worst_cat = max(candidates, key=lambda c: (c["negative"], c["negative_rate"]))

    parts = [
        f"تم تحليل {total} تعليقاً: {pos_pct}% إيجابي و {neg_pct}% سلبي (مؤشر رضا العملاء: {summary['satisfaction_index']})."
    ]
    if worst_cat:
        parts.append(
            f"أكبر مصدر للشكاوى هو «{worst_cat['category']}» بنسبة سلبية {worst_cat['negative_rate']}% ({worst_cat['negative']} شكوى)."
        )
    if urgent > 0:
        parts.append(f"يوجد {urgent} شكوى عاجلة تتطلب تدخل فوري من خدمة العملاء.")
    if sarcastic > 0:
        parts.append(f"تم رصد {sarcastic} تعليقاً يتضمن سخرية أو تهكماً تم تصنيفها كسلبية تلقائياً.")
    if top_neg:
        kws = "، ".join(k["word"] for k in top_neg[:4])
        parts.append(f"أبرز الكلمات المرتبطة بالشكاوى: {kws}.")
    return " ".join(parts)


class ArabicSentimentAnalyzer:
    """Hybrid ML + Dialect Lexicon analyzer with ABSA, Arabizi, Sarcasm & Benchmarking."""

    def __init__(self, custom_data_path: Path | None = None) -> None:
        self.custom_data_path = custom_data_path or DEFAULT_DATA_FILE
        self._lock = Lock()
        self._custom_records: list[tuple[str, str, str]] = []
        self._load_custom_records()
        self._train_models()

    def _load_custom_records(self) -> None:
        if not self.custom_data_path.exists():
            return
        try:
            raw = json.loads(self.custom_data_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                self._custom_records = [
                    (str(item["text"]), str(item["sentiment"]), str(item["category"]))
                    for item in raw
                    if item.get("text")
                    and item.get("sentiment") in SENTIMENT_LABELS
                    and item.get("category") in CATEGORY_LABELS
                ]
        except (OSError, ValueError, KeyError):
            self._custom_records = []

    def _save_custom_records(self) -> None:
        self.custom_data_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {"text": t, "sentiment": s, "category": c}
            for t, s, c in self._custom_records
        ]
        self.custom_data_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _build_vectorizer(self) -> FeatureUnion:
        return FeatureUnion(
            [
                (
                    "word_tfidf",
                    TfidfVectorizer(
                        ngram_range=(1, 2),
                        min_df=1,
                        sublinear_tf=True,
                        token_pattern=r"(?u)\b\w+\b|[\U0001F300-\U0001FAFF\u2600-\u27BF]",
                    ),
                ),
                (
                    "char_tfidf",
                    TfidfVectorizer(
                        analyzer="char_wb",
                        ngram_range=(3, 5),
                        min_df=1,
                        sublinear_tf=True,
                    ),
                ),
            ]
        )

    def _train_models(self) -> None:
        all_records = list(TRAINING_DATA) + list(self._custom_records)
        texts = [normalize_arabic(r[0]) for r in all_records]
        sentiments = [r[1] for r in all_records]
        categories = [r[2] for r in all_records]

        self.sentiment_vectorizer = self._build_vectorizer()
        X_sent = self.sentiment_vectorizer.fit_transform(texts)
        self.sentiment_clf = LogisticRegression(
            C=2.4,
            max_iter=1000,
            class_weight="balanced",
        )
        self.sentiment_clf.fit(X_sent, sentiments)

        self.category_vectorizer = self._build_vectorizer()
        X_cat = self.category_vectorizer.fit_transform(texts)
        self.category_clf = LogisticRegression(
            C=2.0,
            max_iter=1000,
            class_weight="balanced",
        )
        self.category_clf.fit(X_cat, categories)
        self.training_size = len(all_records)

    def _score_lexicon(self, text: str) -> dict[str, Any]:
        """Compute explainable dialect lexicon score with negation, circumfix, and sarcasm."""
        surface = analyze_surface(text)
        tokens = surface.tokens
        norm_text = surface.normalized

        raw_score = 0.0
        highlights: list[TokenHighlight] = []
        matched_phrases: list[str] = []

        for phrase, weight in PHRASE_SENTIMENTS.items():
            if phrase in norm_text:
                raw_score += weight
                matched_phrases.append(phrase)
                highlights.append(
                    TokenHighlight(
                        token=phrase,
                        impact="positive" if weight > 0 else "negative",
                        weight=round(weight, 2),
                    )
                )

        negation_window = 0
        pending_intensifier = 1.0

        for tok in tokens:
            if tok in EMOJI_SENTIMENTS:
                w = EMOJI_SENTIMENTS[tok]
                raw_score += w
                if w != 0:
                    highlights.append(
                        TokenHighlight(
                            token=tok,
                            impact="positive" if w > 0 else "negative",
                            weight=round(w, 2),
                        )
                    )
                continue

            if tok in NEGATION_WORDS:
                negation_window = 3
                highlights.append(
                    TokenHighlight(token=tok, impact="negation", weight=0.0)
                )
                continue

            if tok in INTENSIFIERS:
                pending_intensifier = INTENSIFIERS[tok]
                highlights.append(
                    TokenHighlight(token=tok, impact="intensifier", weight=0.0)
                )
                continue

            is_circumfix, inner_stem = unpack_circumfix_negation(tok)
            candidate_forms = [tok, strip_common_prefix(tok)]
            if is_circumfix:
                candidate_forms.extend([inner_stem, strip_common_prefix(inner_stem)])

            word_weight = 0.0
            for form in candidate_forms:
                if form in POSITIVE_WORDS:
                    word_weight = POSITIVE_WORDS[form]
                    break
                if form in NEGATIVE_WORDS:
                    word_weight = NEGATIVE_WORDS[form]
                    break

            if word_weight != 0.0:
                if is_circumfix or negation_window > 0:
                    word_weight = -word_weight * 0.65
                    negation_window = 0

                word_weight *= pending_intensifier
                pending_intensifier = 1.0
                raw_score += word_weight
                highlights.append(
                    TokenHighlight(
                        token=tok,
                        impact="positive" if word_weight > 0 else "negative",
                        weight=round(word_weight, 2),
                    )
                )
            else:
                if negation_window > 0:
                    negation_window -= 1
                pending_intensifier = 1.0

        is_sarcastic, sarcasm_reason = detect_sarcasm(norm_text)
        if is_sarcastic:
            # Flip ironic positive bias into clear negative signal
            raw_score = min(raw_score, 0.0) - 2.4

        if raw_score != 0.0 and (surface.has_elongation or surface.has_exclamation):
            raw_score *= 1.12

        pos_logit = max(0.0, raw_score) * 1.1
        neg_logit = max(0.0, -raw_score) * 1.1
        neu_logit = max(0.25, 1.55 - abs(raw_score) * 0.85)
        if surface.has_question and abs(raw_score) < 1.0 and not is_sarcastic:
            neu_logit += 0.9

        lex_probs = _softmax_probs(
            {
                "إيجابي": pos_logit,
                "سلبي": neg_logit,
                "محايد": neu_logit,
            }
        )

        return {
            "surface": surface,
            "raw_score": round(raw_score, 3),
            "lex_probs": lex_probs,
            "highlights": highlights,
            "matched_phrases": matched_phrases,
            "is_sarcastic": is_sarcastic,
            "sarcasm_reason": sarcasm_reason,
        }

    def _detect_category(
        self, normalized_text: str, tokens: list[str]
    ) -> tuple[str, dict[str, float]]:
        X_cat = self.category_vectorizer.transform([normalized_text])
        raw_probs = self.category_clf.predict_proba(X_cat)[0]
        cat_probs = {
            cls: float(prob)
            for cls, prob in zip(self.category_clf.classes_, raw_probs)
        }

        token_variants = set(tokens)
        for tok in tokens:
            token_variants.add(strip_common_prefix(tok))

        for category, keywords in CATEGORY_KEYWORDS.items():
            hits = len(token_variants & keywords)
            if hits > 0:
                cat_probs[category] = cat_probs.get(category, 0.0) + hits * 0.28

        total = sum(cat_probs.values()) or 1.0
        cat_probs = {k: round(v / total, 4) for k, v in cat_probs.items()}
        best_category = max(cat_probs.items(), key=lambda x: x[1])[0]
        return best_category, cat_probs

    def _score_core(self, processed_text: str) -> dict[str, Any]:
        """Core single-clause/text sentiment & category scorer."""
        lex_info = self._score_lexicon(processed_text)
        surface = lex_info["surface"]

        if not surface.normalized:
            raise ValueError("لم يتم العثور على نص عربي أو رموز صالحة للتحليل.")

        X_sent = self.sentiment_vectorizer.transform([surface.normalized])
        ml_raw = self.sentiment_clf.predict_proba(X_sent)[0]
        ml_probs = {
            cls: float(prob)
            for cls, prob in zip(self.sentiment_clf.classes_, ml_raw)
        }

        lex_probs = lex_info["lex_probs"]
        has_strong_lex = (
            abs(lex_info["raw_score"]) >= 1.2
            or bool(lex_info["matched_phrases"])
            or lex_info["is_sarcastic"]
        )

        lex_weight = 0.65 if lex_info["is_sarcastic"] else (0.52 if has_strong_lex else 0.35)
        ml_weight = 1.0 - lex_weight

        combined_probs: dict[str, float] = {}
        for label in SENTIMENT_LABELS:
            combined_probs[label] = round(
                ml_weight * ml_probs.get(label, 0.0)
                + lex_weight * lex_probs.get(label, 0.0),
                4,
            )

        prob_sum = sum(combined_probs.values()) or 1.0
        combined_probs = {k: round(v / prob_sum, 4) for k, v in combined_probs.items()}

        predicted_sentiment = max(combined_probs.items(), key=lambda x: x[1])[0]
        if lex_info["is_sarcastic"]:
            predicted_sentiment = "سلبي"
            if combined_probs["سلبي"] < 0.7:
                combined_probs = {"إيجابي": 0.1, "سلبي": 0.82, "محايد": 0.08}

        confidence = round(combined_probs[predicted_sentiment] * 100, 1)
        category, category_probs = self._detect_category(surface.normalized, surface.tokens)

        return {
            "surface": surface,
            "lex_info": lex_info,
            "sentiment": predicted_sentiment,
            "confidence": confidence,
            "probabilities": {k: round(v * 100, 1) for k, v in combined_probs.items()},
            "category": category,
            "category_probabilities": {
                k: round(v * 100, 1) for k, v in category_probs.items()
            },
        }

    def _extract_aspects(self, processed_text: str) -> list[dict[str, Any]]:
        """Aspect-Based Sentiment Analysis (ABSA) across contrast/conjunction clauses."""
        raw_clauses = [
            c.strip() for c in _CLAUSE_SPLIT_RE.split(processed_text) if c and len(c.strip()) >= 3
        ]
        if len(raw_clauses) <= 1:
            return []

        aspects_by_cat: dict[str, dict[str, Any]] = {}
        for clause in raw_clauses:
            try:
                scored = self._score_core(clause)
            except ValueError:
                continue
            cat = scored["category"]
            aspects_by_cat[cat] = {
                "aspect": cat,
                "sentiment": scored["sentiment"],
                "confidence": scored["confidence"],
                "snippet": clause,
            }

        aspects = list(aspects_by_cat.values())
        return aspects if len(aspects) >= 2 else []

    def analyze_one(self, text: str, date: str | None = None) -> dict[str, Any]:
        """Analyze a single Arabic/Arabizi review with ABSA, sarcasm, dialect & reply."""
        clean_input = (text or "").strip()
        if not clean_input:
            raise ValueError("النص فارغ، من فضلك أدخل تعليقاً لتحليله.")

        converted_text, was_arabizi = convert_arabizi_if_present(clean_input)
        core = self._score_core(converted_text)
        surface = core["surface"]
        lex_info = core["lex_info"]

        predicted_sentiment = core["sentiment"]
        category = core["category"]
        dialect = detect_dialect(surface.normalized, was_arabizi=was_arabizi)
        aspects = self._extract_aspects(converted_text)

        urgency = "منخفضة"
        if predicted_sentiment == "سلبي":
            if (
                lex_info["raw_score"] <= -2.4
                or core["probabilities"]["سلبي"] >= 72.0
                or lex_info["is_sarcastic"]
            ):
                urgency = "عاجلة"
            else:
                urgency = "متوسطة"

        seen_hl: set[tuple[str, str]] = set()
        unique_highlights = []
        for hl in lex_info["highlights"]:
            key = (hl.token, hl.impact)
            if key not in seen_hl:
                seen_hl.add(key)
                unique_highlights.append(
                    {"token": hl.token, "impact": hl.impact, "weight": hl.weight}
                )

        return {
            "text": clean_input,
            "converted_arabizi": converted_text if was_arabizi else None,
            "was_arabizi": was_arabizi,
            "dialect": dialect,
            "is_sarcastic": lex_info["is_sarcastic"],
            "sarcasm_reason": lex_info["sarcasm_reason"],
            "normalized_text": surface.normalized,
            "sentiment": predicted_sentiment,
            "confidence": core["confidence"],
            "probabilities": core["probabilities"],
            "category": category,
            "category_probabilities": core["category_probabilities"],
            "aspects": aspects,
            "urgency": urgency,
            "lexicon_score": lex_info["raw_score"],
            "highlights": unique_highlights,
            "matched_phrases": lex_info["matched_phrases"],
            "emojis": surface.emojis,
            "date": date,
            "suggested_reply": _suggest_reply(
                predicted_sentiment, category, is_sarcastic=lex_info["is_sarcastic"]
            ),
        }

    def analyze_batch(
        self,
        texts: list[str],
        dates: list[str | None] | None = None,
    ) -> dict[str, Any]:
        """Analyze multiple comments with aspect breakdown, time-series trends & summary."""
        results: list[dict[str, Any]] = []
        sentiment_counts: Counter[str] = Counter()
        dialect_counts: Counter[str] = Counter()
        urgency_counts: Counter[str] = Counter()
        negative_keywords: Counter[str] = Counter()
        positive_keywords: Counter[str] = Counter()
        trend_buckets: dict[str, Counter[str]] = defaultdict(Counter)
        sarcastic_count = 0
        arabizi_count = 0

        for idx, raw in enumerate(texts):
            cleaned = (raw or "").strip()
            if not cleaned:
                continue
            date_val = dates[idx] if dates and idx < len(dates) else None
            try:
                item = self.analyze_one(cleaned, date=date_val)
            except ValueError:
                continue
            results.append(item)
            sentiment_counts[item["sentiment"]] += 1
            dialect_counts[item["dialect"]] += 1
            urgency_counts[item["urgency"]] += 1
            if item["is_sarcastic"]:
                sarcastic_count += 1
            if item["was_arabizi"]:
                arabizi_count += 1

            if date_val:
                date_key = str(date_val).strip()[:10]
                if date_key:
                    trend_buckets[date_key][item["sentiment"]] += 1

            for tok in item["normalized_text"].split():
                if (
                    len(tok) >= 3
                    and tok not in ARABIC_STOPWORDS
                    and tok not in NEGATION_WORDS
                    and tok not in INTENSIFIERS
                ):
                    if item["sentiment"] == "سلبي":
                        negative_keywords[tok] += 1
                    elif item["sentiment"] == "إيجابي":
                        positive_keywords[tok] += 1

        total = len(results)
        pos = sentiment_counts.get("إيجابي", 0)
        neg = sentiment_counts.get("سلبي", 0)
        neu = sentiment_counts.get("محايد", 0)
        nps_proxy = round(((pos - neg) / total) * 100, 1) if total else 0.0

        category_breakdown = []
        for cat in CATEGORY_LABELS:
            cat_items = [r for r in results if r["category"] == cat]
            if not cat_items:
                continue
            c_pos = sum(1 for r in cat_items if r["sentiment"] == "إيجابي")
            c_neg = sum(1 for r in cat_items if r["sentiment"] == "سلبي")
            c_neu = sum(1 for r in cat_items if r["sentiment"] == "محايد")
            category_breakdown.append(
                {
                    "category": cat,
                    "total": len(cat_items),
                    "positive": c_pos,
                    "negative": c_neg,
                    "neutral": c_neu,
                    "negative_rate": round((c_neg / len(cat_items)) * 100, 1),
                }
            )
        category_breakdown.sort(key=lambda x: x["total"], reverse=True)

        time_series = [
            {
                "date": dt,
                "positive": counts.get("إيجابي", 0),
                "negative": counts.get("سلبي", 0),
                "neutral": counts.get("محايد", 0),
                "total": sum(counts.values()),
            }
            for dt, counts in sorted(trend_buckets.items())
        ]

        summary = {
            "total": total,
            "positive": pos,
            "negative": neg,
            "neutral": neu,
            "positive_pct": round((pos / total) * 100, 1) if total else 0.0,
            "negative_pct": round((neg / total) * 100, 1) if total else 0.0,
            "neutral_pct": round((neu / total) * 100, 1) if total else 0.0,
            "satisfaction_index": nps_proxy,
            "urgent_count": urgency_counts.get("عاجلة", 0),
            "sarcastic_count": sarcastic_count,
            "arabizi_count": arabizi_count,
        }
        top_neg = [{"word": w, "count": c} for w, c in negative_keywords.most_common(10)]
        top_pos = [{"word": w, "count": c} for w, c in positive_keywords.most_common(10)]

        return {
            "summary": summary,
            "executive_summary": _build_executive_summary(
                summary, category_breakdown, top_neg
            ),
            "category_breakdown": category_breakdown,
            "dialect_breakdown": [
                {"dialect": d, "count": c} for d, c in dialect_counts.most_common()
            ],
            "time_series": time_series,
            "top_negative_keywords": top_neg,
            "top_positive_keywords": top_pos,
            "results": results,
        }

    def compare_brands(
        self,
        brand_a_name: str,
        texts_a: list[str],
        brand_b_name: str,
        texts_b: list[str],
    ) -> dict[str, Any]:
        """Benchmark two brands across overall satisfaction and each feedback category."""
        report_a = self.analyze_batch(texts_a)
        report_b = self.analyze_batch(texts_b)

        cat_map_a = {c["category"]: c for c in report_a["category_breakdown"]}
        cat_map_b = {c["category"]: c for c in report_b["category_breakdown"]}

        category_comparison = []
        for cat in CATEGORY_LABELS:
            a_item = cat_map_a.get(cat)
            b_item = cat_map_b.get(cat)
            if not a_item and not b_item:
                continue
            a_pos_rate = (
                round((a_item["positive"] / a_item["total"]) * 100, 1)
                if a_item
                else 0.0
            )
            b_pos_rate = (
                round((b_item["positive"] / b_item["total"]) * 100, 1)
                if b_item
                else 0.0
            )
            category_comparison.append(
                {
                    "category": cat,
                    "brand_a_positive_rate": a_pos_rate,
                    "brand_a_total": a_item["total"] if a_item else 0,
                    "brand_b_positive_rate": b_pos_rate,
                    "brand_b_total": b_item["total"] if b_item else 0,
                }
            )

        idx_a = report_a["summary"]["satisfaction_index"]
        idx_b = report_b["summary"]["satisfaction_index"]
        if idx_a > idx_b:
            winner = brand_a_name
        elif idx_b > idx_a:
            winner = brand_b_name
        else:
            winner = "تعادل"

        return {
            "brand_a": {"name": brand_a_name, "report": report_a},
            "brand_b": {"name": brand_b_name, "report": report_b},
            "category_comparison": category_comparison,
            "winner": winner,
        }

    def add_feedback_and_retrain(
        self, text: str, sentiment: str, category: str
    ) -> dict[str, Any]:
        """Store user-corrected sample and retrain the classifier in-place."""
        clean_text = (text or "").strip()
        if not clean_text:
            raise ValueError("النص لا يمكن أن يكون فارغاً.")
        if sentiment not in SENTIMENT_LABELS:
            raise ValueError(f"تصنيف المشاعر غير صحيح: {sentiment}")
        if category not in CATEGORY_LABELS:
            raise ValueError(f"تصنيف الفئة غير صحيح: {category}")

        with self._lock:
            self._custom_records.append((clean_text, sentiment, category))
            self._save_custom_records()
            self._train_models()

        return {
            "status": "retrained",
            "training_size": self.training_size,
            "custom_samples": len(self._custom_records),
        }

    def get_status(self) -> dict[str, Any]:
        """Return model metadata and supported labels."""
        return {
            "engine": "Hybrid Multi-Dialect NLP (ABSA + Arabizi + Sarcasm + TF-IDF Ensemble)",
            "training_size": self.training_size,
            "custom_samples": len(self._custom_records),
            "sentiments": SENTIMENT_LABELS,
            "categories": CATEGORY_LABELS,
        }


_ANALYZER_INSTANCE: ArabicSentimentAnalyzer | None = None
_INSTANCE_LOCK = Lock()


def get_analyzer() -> ArabicSentimentAnalyzer:
    """Singleton accessor for the shared analyzer instance."""
    global _ANALYZER_INSTANCE
    if _ANALYZER_INSTANCE is None:
        with _INSTANCE_LOCK:
            if _ANALYZER_INSTANCE is None:
                _ANALYZER_INSTANCE = ArabicSentimentAnalyzer()
    return _ANALYZER_INSTANCE

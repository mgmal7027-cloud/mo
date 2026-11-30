"""Comprehensive tests for Rased v2 (ABSA, Arabizi, Sarcasm, Excel, DB, Tickets, Webhooks)."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

import app.db as db_module
from app.db import Database
from app.main import app
from app.nlp.analyzer import ArabicSentimentAnalyzer
from app.nlp.arabizi import convert_arabizi_if_present
from app.nlp.normalizer import normalize_arabic, unpack_circumfix_negation


def test_arabic_normalization_and_elongation() -> None:
    text = "المنتج تحفههههه جدددداً وأصلي إيه الجمال ده 😍"
    norm = normalize_arabic(text)
    assert "تحفه" in norm
    assert "جدا" in norm
    assert "واصلي" in norm
    assert "ايه" in norm
    assert "😍" in norm


def test_circumfix_negation_unpacking() -> None:
    is_neg, stem = unpack_circumfix_negation("معجبنيش")
    assert is_neg is True
    assert stem == "عجبني"


def test_arabizi_conversion_and_analysis(tmp_path: Path) -> None:
    converted, was_arabizi = convert_arabizi_if_present("el product to7fa gdn")
    assert was_arabizi is True
    assert "المنتج" in converted
    assert "تحفه" in converted

    analyzer = ArabicSentimentAnalyzer(custom_data_path=tmp_path / "custom.json")
    res = analyzer.analyze_one("el product to7fa gdn bas el delivery bat2 awy")
    assert res["was_arabizi"] is True
    assert len(res["aspects"]) >= 2
    aspect_map = {a["aspect"]: a["sentiment"] for a in res["aspects"]}
    assert aspect_map.get("جودة المنتج") == "إيجابي"
    assert aspect_map.get("الشحن والتوصيل") == "سلبي"


def test_sarcasm_and_multidialect(tmp_path: Path) -> None:
    analyzer = ArabicSentimentAnalyzer(custom_data_path=tmp_path / "custom.json")

    sarc = analyzer.analyze_one("لا برافو عليكم بجد الاوردر اتاخر اسبوعين بس ومحدش بيرد!")
    assert sarc["is_sarcastic"] is True
    assert sarc["sentiment"] == "سلبي"
    assert sarc["urgency"] == "عاجلة"

    gulf = analyzer.analyze_one("المنتج وايد زين ويهبل والتوصيل سريع مره")
    assert gulf["sentiment"] == "إيجابي"
    assert gulf["dialect"] == "خليجي"

    maghrebi = analyzer.analyze_one("الخدمة مزيانة بزاف والتوصيل واعر")
    assert maghrebi["sentiment"] == "إيجابي"
    assert maghrebi["dialect"] == "مغاربي"


def test_absa_and_competitor_benchmark(tmp_path: Path) -> None:
    analyzer = ArabicSentimentAnalyzer(custom_data_path=tmp_path / "custom.json")

    absa = analyzer.analyze_one(
        "الأكل طعمه يجنن وخامة ممتازة بس التوصيل اتاخر جدا والمندوب اسلوبه وحش"
    )
    assert len(absa["aspects"]) >= 2

    comp = analyzer.compare_brands(
        "متجرنا",
        ["التوصيل سريع جدا", "الخامة تحفة بجد"],
        "المنافس",
        ["الاوردر اتاخر اسبوع", "المنتج بايظ وزبالة"],
    )
    assert comp["winner"] == "متجرنا"
    assert comp["brand_a"]["report"]["summary"]["positive"] == 2
    assert comp["brand_b"]["report"]["summary"]["negative"] == 2


def test_api_excel_timeseries_tickets_and_webhook(tmp_path: Path, monkeypatch) -> None:
    test_db = Database(db_path=tmp_path / "test_rased.db")
    monkeypatch.setattr(db_module, "_DB_INSTANCE", test_db)

    client = TestClient(app)

    # 1. Create workspace
    ws_res = client.post("/api/workspaces", json={"name": "فرع المعادي", "industry": "مطاعم"})
    assert ws_res.status_code == 200
    ws_id = ws_res.json()["workspace"]["id"]

    # 2. Upload Excel (.xlsx) with date column for time-series
    df = pd.DataFrame(
        {
            "التعليق": [
                "التوصيل سريع جدا والمندوب محترم 😍",
                "الاوردر اتاخر جدا والحاجة بايظة 😡",
                "السعر مناسب والجودة كويسة",
            ],
            "التاريخ": ["2026-11-01", "2026-11-01", "2026-11-02"],
        }
    )
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    buf.seek(0)

    up = client.post(
        "/api/upload-file",
        data={"workspace_id": str(ws_id), "preset": "auto"},
        files={
            "file": (
                "reviews.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up.status_code == 200
    up_data = up.json()
    assert up_data["summary"]["total"] == 3
    assert len(up_data["time_series"]) == 2
    assert up_data["executive_summary"]

    # 3. Check history saved
    hist = client.get(f"/api/history?workspace_id={ws_id}")
    assert hist.status_code == 200
    assert len(hist.json()["runs"]) == 1

    # 4. Check urgent ticket auto-created & update its status
    tickets = client.get(f"/api/tickets?workspace_id={ws_id}").json()["tickets"]
    assert len(tickets) >= 1
    tid = tickets[0]["id"]
    upd = client.patch(
        f"/api/tickets/{tid}",
        json={"status": "قيد المعالجة", "assignee": "أحمد", "notes": "تم التواصل مع العميل"},
    )
    assert upd.status_code == 200
    assert upd.json()["ticket"]["status"] == "قيد المعالجة"

    # 5. API Key + Webhook analysis
    key_res = client.post("/api/keys", json={"workspace_id": ws_id, "label": "Shopify"})
    api_key = key_res.json()["key"]["api_key"]

    bad_hook = client.post("/api/v1/webhook/analyze", json={"text": "ممتاز"})
    assert bad_hook.status_code == 401

    ok_hook = client.post(
        "/api/v1/webhook/analyze",
        headers={"X-API-Key": api_key},
        json={"text": "الاوردر موصلش والخدمة زفت 😡"},
    )
    assert ok_hook.status_code == 200
    assert ok_hook.json()["sentiment"] == "سلبي"
    assert ok_hook.json()["workspace_id"] == ws_id

    # 6. Semicolon CSV in Windows-1256 (cp1256) Arabic encoding
    cp1256_csv = "التعليق;التاريخ\nالتوصيل ممتاز جدا;2026-11-10\nالمنتج بايظ خالص;2026-11-11\n".encode("cp1256")
    cp_res = client.post(
        "/api/upload-file",
        data={"workspace_id": str(ws_id)},
        files={"file": ("arabic_win.csv", cp1256_csv, "text/csv")},
    )
    assert cp_res.status_code == 200
    assert cp_res.json()["summary"]["total"] == 2
    assert len(cp_res.json()["time_series"]) == 2

    # 7. Single-column CSV without commas
    single_col_csv = "التعليق\nالخامة تحفة\nالسعر غالي اوي\n".encode("utf-8-sig")
    sc_res = client.post(
        "/api/upload-file",
        data={"workspace_id": str(ws_id)},
        files={"file": ("one_col.csv", single_col_csv, "text/csv")},
    )
    assert sc_res.status_code == 200
    assert sc_res.json()["summary"]["total"] == 2

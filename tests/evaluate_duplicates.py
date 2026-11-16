
"""CouponHub 作業 3：12 組語意重複偵測 Before / After 實驗。"""

import argparse
import csv
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.database import create_offers_table
from src.tools import check_duplicate
from src.duplicate_agent import assess_duplicate

RESULT_CSV = ROOT / "docs" / "hw3_experiment_results.csv"
TRACE_FILE = ROOT / "logs" / "hw3_experiment_traces.jsonl"


def offer(merchant, title, description, terms="一般消費者適用", *,
          category="美食", channel="門市",
          start="2026-11-01", end="2026-11-30"):
    return {
        "merchant": merchant,
        "title": title,
        "category": category,
        "channel": channel,
        "description": description,
        "valid_from": start,
        "valid_until": end,
        "terms": terms,
        "source_url": "https://example.com/test-only",
    }


# 每組依序為：編號、情境、人工正確答案、舊優惠、新優惠。
# 全部都是虛構優惠，僅供實驗使用。
CASES = [
    ("T01", "完全相同的優惠", "duplicate",
     offer("測試速食A", "滿150元送蛋捲券", "單筆滿150元送蛋捲冰淇淋券"),
     offer("測試速食A", "滿150元送蛋捲券", "單筆滿150元送蛋捲冰淇淋券")),

    ("T02", "相同滿額贈品、不同措辭", "duplicate",
     offer("測試速食A", "滿150元送蛋捲券",
           "單筆消費滿150元，贈蛋捲冰淇淋兌換券一張"),
     offer("測試速食A", "消費達標贈冰淇淋券",
           "結帳滿新台幣150元即可獲得一張蛋捲冰淇淋券")),

    ("T03", "九折與折扣10%", "duplicate",
     offer("測試商城B", "全館九折", "指定商品結帳享九折",
           category="商城", channel="網路"),
     offer("測試商城B", "結帳折10%", "指定商品結帳享10%折扣",
           category="商城", channel="網路")),

    ("T04", "買一送一與第二件免費", "duplicate",
     offer("測試飲品C", "指定飲品買一送一", "同款飲品買一送一"),
     offer("測試飲品C", "第二杯免費",
           "購買同款飲品兩杯，第二杯不收費")),

    ("T05", "App週末折扣文案改寫", "duplicate",
     offer("測試商店D", "週末App滿300折60",
           "週末使用App單筆消費滿300元折60元",
           category="購物", channel="App", terms="僅週六週日"),
     offer("測試商店D", "週末手機結帳省60元",
           "週六或週日於App單筆滿300元現折60元",
           category="購物", channel="App", terms="僅週六週日")),

    ("T06", "同一優惠、會員條款順序不同", "duplicate",
     offer("測試餐廳E", "會員套餐省30元",
           "會員購買指定套餐現折30元", terms="會員限定；僅限內用"),
     offer("測試餐廳E", "套餐會員折價活動",
           "指定套餐會員享減價30元", terms="僅限內用；會員限定")),

    ("T07", "同標題但滿150與滿250", "distinct",
     offer("測試速食F", "滿額贈冰淇淋券",
           "單筆滿150元贈冰淇淋券"),
     offer("測試速食F", "滿額贈冰淇淋券",
           "單筆滿250元贈冰淇淋券")),

    ("T08", "相同內容、不同商家", "distinct",
     offer("測試商家G", "滿100元折10元", "單筆滿100元折10元"),
     offer("測試商家H", "滿100元折10元", "單筆滿100元折10元")),

    ("T09", "相同內容、門市與外送通路不同", "distinct",
     offer("測試速食I", "套餐減20元", "指定套餐折20元",
           channel="門市"),
     offer("測試速食I", "套餐減20元", "指定套餐折20元",
           channel="外送")),

    ("T10", "相同內容但活動期間不重疊", "distinct",
     offer("測試商店J", "限期折價", "指定商品折50元",
           category="購物", start="2026-10-01", end="2026-10-15"),
     offer("測試商店J", "限期折價", "指定商品折50元",
           category="購物", start="2026-12-01", end="2026-12-15")),

    ("T11", "同標題但新舊會員資格不同", "distinct",
     offer("測試商城K", "會員折價活動", "結帳折100元",
           terms="僅限首次註冊的新會員",
           category="商城", channel="網路"),
     offer("測試商城K", "會員折價活動", "結帳折100元",
           terms="僅限既有舊會員",
           category="商城", channel="網路")),

    ("T12", "同一商家但贈品與現折不同", "distinct",
     offer("測試餐廳L", "消費贈甜點券",
           "消費滿200元贈一張蛋糕券"),
     offer("測試餐廳L", "消費現折50元",
           "消費滿200元直接折抵50元")),
]


def prepare_db(db_path, old_offer):
    """為每個測試建立獨立 SQLite，不讀寫正式資料庫。"""
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute(
                "CREATE TABLE categories (name TEXT PRIMARY KEY)"
            )
            conn.executemany(
                "INSERT INTO categories(name) VALUES (?)",
                [("美食",), ("購物",), ("商城",), ("外送",)]
            )
            create_offers_table(conn, "offers")

            conn.execute("""
                INSERT INTO offers (
                    merchant, title, category, channel,
                    description, valid_from, valid_until,
                    terms, source_url, review_status
                )
                VALUES (
                    :merchant, :title, :category, :channel,
                    :description, :valid_from, :valid_until,
                    :terms, :source_url, 'approved'
                )
            """, old_offer)


def metrics(rows, column):
    """計算 Accuracy、Precision、Recall、F1。"""
    tp = sum(
        r["truth"] == "duplicate" and r[column] == "duplicate"
        for r in rows
    )
    fp = sum(
        r["truth"] == "distinct" and r[column] == "duplicate"
        for r in rows
    )
    positives = sum(
        r["truth"] == "duplicate" for r in rows
    )
    correct = sum(
        r["truth"] == r[column] for r in rows
    )
    uncertain = sum(
        r[column] == "uncertain" for r in rows
    )

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / positives if positives else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    return (
        f"Accuracy={correct}/{len(rows)} "
        f"({correct / len(rows):.1%}); "
        f"Precision={precision:.1%}; "
        f"Recall={recall:.1%}; "
        f"F1={f1:.1%}; uncertain={uncertain}"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--baseline-only",
        action="store_true",
        help="僅測試作業 2 的精確重複檢查"
    )
    args = parser.parse_args()

    llm = None

    if not args.baseline_only:
        base_url = os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        ).rstrip("/")

        # 先確認 Ollama 服務有啟動
        try:
            with urlopen(base_url + "/api/tags", timeout=5) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
        except Exception as error:
            raise SystemExit(
                f"無法連線 Ollama ({base_url})：{error}"
            )

        from langchain_ollama import ChatOllama

        llm = ChatOllama(
            model="llama3.2:latest",
            temperature=0,
            base_url=base_url,
        )

        TRACE_FILE.parent.mkdir(parents=True, exist_ok=True)
        TRACE_FILE.write_text("", encoding="utf-8")

    rows = []

    with tempfile.TemporaryDirectory(
        prefix="couponhub_hw3_"
    ) as temp_dir:

        for ident, scenario, truth, existing, incoming in CASES:
            test_db = Path(temp_dir) / f"{ident}.db"
            prepare_db(test_db, existing)

            # Before：呼叫作業 2 的原始檢查函式
            start = time.perf_counter()

            with patch("src.tools.DB_PATH", test_db):
                old_match = check_duplicate(
                    merchant=incoming["merchant"],
                    title=incoming["title"],
                    category=incoming["category"],
                    channel=incoming["channel"],
                    valid_from=incoming["valid_from"],
                    valid_until=incoming["valid_until"],
                )

            before_ms = round(
                (time.perf_counter() - start) * 1000, 2
            )
            before = "duplicate" if old_match else "distinct"

            after = "not_run"
            after_ms = ""
            reason = ""
            raw_llm_decision = ""

            if not args.baseline_only:
                # After：真正呼叫 Ollama + Python Guardrail
                start = time.perf_counter()

                result = assess_duplicate(
                    incoming,
                    db_path=test_db,
                    llm=llm,
                    trace_path=TRACE_FILE,
                )

                after_ms = round(
                    (time.perf_counter() - start) * 1000, 2
                )

                after = result["decision"]
                reason = result["reason"]

                # 保留原始 LLM 判斷，與 Guardrail 結果區分
                raw_llm_decision = ";".join(
                    str(c.get("llm_decision", c.get("decision", "")))
                    for c in result.get("comparisons", [])
                )

            row = {
                "id": ident,
                "scenario": scenario,
                "truth": truth,
                "before": before,
                "before_correct": before == truth,
                "after": after,
                "after_correct": (
                    after == truth if not args.baseline_only else ""
                ),
                "before_ms": before_ms,
                "after_ms": after_ms,
                "raw_llm_decision": raw_llm_decision,
                "after_reason": reason,
            }

            rows.append(row)

            if args.baseline_only:
                print(
                    f"{ident} {scenario} | 標準={truth} "
                    f"| Before={before} "
                    f"| {'正確' if before == truth else '錯誤'}",
                    flush=True,
                )
            else:
                print(
                    f"{ident} {scenario} | 標準={truth} "
                    f"| Before={before} | After={after} "
                    f"| {'正確' if after == truth else '錯誤/待確認'}",
                    flush=True,
                )
                if after == "uncertain":
                    print("  待確認原因：", reason, flush=True)

    print("\nBefore:", metrics(rows, "before"))

    if not args.baseline_only:
        print("After: ", metrics(rows, "after"))

        RESULT_CSV.parent.mkdir(parents=True, exist_ok=True)

        with RESULT_CSV.open(
            "w", newline="", encoding="utf-8-sig"
        ) as file:
            writer = csv.DictWriter(
                file, fieldnames=list(rows[0])
            )
            writer.writeheader()
            writer.writerows(rows)

        print("實驗結果 CSV：", RESULT_CSV)
        print("實驗 Trace：", TRACE_FILE)
        print(
            "注意：uncertain 在 Accuracy 中視為未正確分類。"
        )

    print("所有測試優惠只寫入臨時 SQLite，已自動清除。")


if __name__ == "__main__":
    main()

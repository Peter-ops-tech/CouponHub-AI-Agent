
"""CouponHub 作業 3：額外 8 組獨立驗證案例。"""

import csv
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from langchain_ollama import ChatOllama

from evaluate_duplicates import offer, prepare_db, metrics
from src.tools import check_duplicate
from src.duplicate_agent import assess_duplicate

ROOT = Path(__file__).resolve().parents[1]

CASES = [
    (
        "H01", "買一送一的不同描述", "duplicate",
        offer("測試飲料M", "指定拿鐵買一送一",
              "購買同款拿鐵一杯，免費再送一杯"),
        offer("測試飲料M", "第二杯不收費",
              "指定拿鐵購買兩杯，只需支付其中一杯的費用"),
    ),
    (
        "H02", "會員套餐折價文案改寫", "duplicate",
        offer("測試餐廳N", "會員套餐立減25元",
              "會員購買指定套餐可現折25元"),
        offer("測試餐廳N", "會員套餐優惠",
              "購買指定會員套餐可折抵新台幣25元"),
    ),
    (
        "H03", "中文數字與阿拉伯數字", "duplicate",
        offer("測試商店O", "滿400元折50元",
              "單筆消費滿400元折50元"),
        offer("測試商店O", "消費達標折價",
              "單筆消費達四百元，即可折抵五十元"),
    ),
    (
        "H04", "免費加料的不同描述", "duplicate",
        offer("測試飲料P", "珍珠免費加料",
              "指定飲品可免費加一份珍珠"),
        offer("測試飲料P", "飲料加珍珠免加價",
              "購買指定飲品加一份珍珠不額外收費"),
    ),
    (
        "H05", "免運與運費折抵30元", "distinct",
        offer("測試商城Q", "運費優惠",
              "訂單符合條件即享運費全免",
              category="商城", channel="網路"),
        offer("測試商城Q", "運費優惠",
              "訂單符合條件可折抵運費30元",
              category="商城", channel="網路"),
    ),
    (
        "H06", "八折與九折不同", "distinct",
        offer("測試商店R", "指定商品折扣",
              "指定商品結帳享8折",
              category="購物"),
        offer("測試商店R", "指定商品折扣",
              "指定商品結帳享9折",
              category="購物"),
    ),
    (
        "H07", "新加入與既有會員", "distinct",
        offer("測試商城S", "會員優惠",
              "結帳折抵80元",
              terms="只限新加入會員",
              category="商城", channel="網路"),
        offer("測試商城S", "會員優惠",
              "結帳折抵80元",
              terms="只限既有會員",
              category="商城", channel="網路"),
    ),
    (
        "H08", "午餐與晚餐適用時段不同", "distinct",
        offer("測試餐廳T", "指定套餐折扣",
              "指定套餐折抵40元",
              terms="僅限11:00至14:00使用"),
        offer("測試餐廳T", "指定套餐折扣",
              "指定套餐折抵40元",
              terms="僅限17:00至20:00使用"),
    ),
]


def main():
    llm = ChatOllama(
        model="llama3.2:latest",
        temperature=0,
        base_url=os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        ),
    )

    output = ROOT / "docs" / "hw3_holdout_results.csv"
    trace = ROOT / "logs" / "hw3_holdout_traces.jsonl"
    rows = []

    with tempfile.TemporaryDirectory() as temporary:
        for test_id, scenario, truth, existing, incoming in CASES:
            db = Path(temporary) / f"{test_id}.db"
            prepare_db(db, existing)

            start = time.perf_counter()
            with patch("src.tools.DB_PATH", db):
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

            start = time.perf_counter()
            result = assess_duplicate(
                incoming,
                db_path=db,
                llm=llm,
                trace_path=trace,
            )
            after_ms = round(
                (time.perf_counter() - start) * 1000, 2
            )

            after = result["decision"]

            rows.append({
                "id": test_id,
                "scenario": scenario,
                "truth": truth,
                "before": before,
                "after": after,
                "before_correct": before == truth,
                "after_correct": after == truth,
                "before_ms": before_ms,
                "after_ms": after_ms,
                "reason": result["reason"],
            })

            print(
                f"{test_id} {scenario} | "
                f"標準={truth} | "
                f"Before={before} | "
                f"After={after} | "
                f"{'正確' if after == truth else '錯誤/待確認'}",
                flush=True,
            )

    print("\n=== 額外驗證結果 ===")
    print("Before:", metrics(rows, "before"))
    print("After: ", metrics(rows, "after"))

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=list(rows[0])
        )
        writer.writeheader()
        writer.writerows(rows)

    print("\n結果已儲存：", output)
    print("測試 Trace：", trace)
    print("測試 SQLite 已自動刪除，正式資料庫不受影響。")


if __name__ == "__main__":
    main()

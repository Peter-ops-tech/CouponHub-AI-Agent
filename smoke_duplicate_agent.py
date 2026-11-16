
"""CouponHub 作業 3：使用暫存資料庫測試 Ollama 語意判斷。"""

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from src.database import create_offers_table
from src.duplicate_agent import assess_duplicate


def make_offer(merchant, title, description):
    return {
        "merchant": merchant,
        "title": title,
        "category": "美食",
        "channel": "門市",
        "description": description,
        "valid_from": "2026-11-01",
        "valid_until": "2026-11-30",
        "terms": "僅限門市；每筆限兌換一次",
        "source_url": "https://example.com/test",
    }


# 兩組人工標註案例
cases = [
    (
        "同一優惠、不同敘述",
        make_offer(
            "測試速食店A",
            "滿150元贈冰淇淋券",
            "單筆消費滿150元，贈送蛋捲冰淇淋兌換券一張",
        ),
        make_offer(
            "測試速食店A",
            "消費達150送甜點券",
            "單筆結帳達新台幣150元，可領取一張蛋捲冰淇淋兌換券",
        ),
        "duplicate",
    ),
    (
        "同樣贈品、門檻不同",
        make_offer(
            "測試速食店B",
            "滿150元贈冰淇淋券",
            "單筆消費滿150元，贈送蛋捲冰淇淋兌換券一張",
        ),
        make_offer(
            "測試速食店B",
            "滿250元贈冰淇淋券",
            "單筆消費滿250元，贈送蛋捲冰淇淋兌換券一張",
        ),
        "distinct",
    ),
]


# 所有資料只會建立在暫存目錄中
with tempfile.TemporaryDirectory() as temporary:
    base = Path(temporary)

    for index, (name, existing, incoming, expected) in enumerate(
        cases, start=1
    ):
        test_db = base / f"test_{index}.db"

        # 建立與 CouponHub 相同結構的測試資料表
        with closing(sqlite3.connect(test_db)) as conn:
            with conn:
                conn.execute(
                    "CREATE TABLE categories (name TEXT PRIMARY KEY)"
                )
                conn.execute(
                    "INSERT INTO categories VALUES ('美食')"
                )
                create_offers_table(conn, "offers")

                # 插入一筆已存在的測試優惠
                conn.execute("""
                    INSERT INTO offers (
                        merchant, title, category, channel,
                        description, valid_from, valid_until,
                        terms, source_url, review_status
                    ) VALUES (
                        :merchant, :title, :category, :channel,
                        :description, :valid_from, :valid_until,
                        :terms, :source_url, 'approved'
                    )
                """, existing)

        # 執行真正的 AI 語意重複檢查
        result = assess_duplicate(
            incoming,
            db_path=test_db,
            trace_path=base / "duplicate_traces.jsonl",
        )

        print(f"\n案例 {index}：{name}")
        print("預期結果：", expected)
        print("AI 判斷：", result["decision"])

        for detail in result["comparisons"]:
            print("判斷理由：", detail["reason"])

        if result["decision"] == expected:
            print("結果：符合預期")
        else:
            print("結果：需要檢查")

print("\n測試完成，暫存資料已自動刪除。")

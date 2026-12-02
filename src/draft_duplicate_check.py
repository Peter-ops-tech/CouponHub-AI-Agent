
"""CouponHub 期末：公開來源草稿的批次重複檢查。

使用臨時 SQLite，比較同一批資料中的優惠。
不修改正式資料庫，不自動核准或發布。
"""
import sys
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from src.database import create_offers_table
from src.duplicate_agent import assess_duplicate
from src.review_drafts import build_review_draft
from src.source_reader import fetch_public_offers


def prepare_sandbox(db_path):
    """建立獨立測試資料庫。"""
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            conn.execute(
                "CREATE TABLE categories (name TEXT PRIMARY KEY)"
            )
            conn.execute(
                "INSERT INTO categories(name) VALUES ('待分類')"
            )
            create_offers_table(conn, "offers")


def convert_for_comparison(draft):
    """轉換成既有 duplicate_agent 可讀取的欄位。"""
    merchant = str(draft.get("merchant") or "").strip()
    description = str(draft.get("description") or "").strip()

    return {
        "merchant": merchant,
        "title": f"[待命名] {merchant}",
        "category": draft.get("category") or "待分類",
        "channel": draft.get("channel") or "待確認",
        "description": description,
        "valid_from": draft.get("valid_from"),
        "valid_until": draft.get("valid_until"),
        "terms": (
            str(draft.get("terms") or "")
            + "；特約優惠適用身分需人工確認"
        ),
        "source_url": draft.get("source_url") or "",
    }


def insert_sandbox_offer(db_path, offer):
    """只寫入臨時資料庫，供後續草稿比較。"""
    with closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute("""
                INSERT INTO offers (
                    merchant, title, category, channel,
                    description, valid_from, valid_until,
                    terms, source_url, review_status
                )
                VALUES (
                    :merchant, :title, :category, :channel,
                    :description, :valid_from, :valid_until,
                    :terms, :source_url, 'pending'
                )
            """, offer)


def main():
    data = fetch_public_offers()

    print("=== CouponHub 草稿重複檢查 ===")
    print("來源資料筆數：", data["count"])

    with tempfile.TemporaryDirectory(
        prefix="couponhub_hw4_"
    ) as temporary:

        db_path = Path(temporary) / "comparison.db"
        trace_path = Path(temporary) / "duplicate_trace.jsonl"

        prepare_sandbox(db_path)
        # 期末整合測試：只在臨時資料庫預先放入一筆優惠
        if "--demo-duplicate" in sys.argv and data["records"]:
            first_draft = build_review_draft(data["records"][0])
            seed_offer = convert_for_comparison(first_draft)

            insert_sandbox_offer(db_path, seed_offer)

            print("\n[測試模式] 已在臨時 SQLite 放入第一筆優惠")
            print("接下來將測試 AI 是否能辨識重複資料")

        for index, raw in enumerate(data["records"], 1):
            draft = build_review_draft(raw)
            offer = convert_for_comparison(draft)

            if not offer["merchant"] or not offer["description"]:
                print(f"\n第 {index} 筆：必要欄位不足，跳過比較。")
                continue

            with closing(sqlite3.connect(db_path)) as conn:
                count = conn.execute("""
                    SELECT COUNT(*)
                    FROM offers
                    WHERE merchant = ?
                """, (offer["merchant"],)).fetchone()[0]

            print(f"\n第 {index} 筆：{offer['merchant']}")
            print("日期狀態：", draft["date_status"])

            if count == 0:
                print("重複檢查：尚無同商家候選")
                print("判斷：not_checked（不能認定不重複）")
            else:
                result = assess_duplicate(
                    offer,
                    db_path=db_path,
                    trace_path=trace_path,
                )

                print("AI / 規則判斷：", result["decision"])
                print("原因：", result["reason"])

                if result["decision"] != "distinct":
                    print("提醒：需要管理員核對。")

            insert_sandbox_offer(db_path, offer)

            print("正式資料庫：未修改")

    print("\n批次檢查完成。")
    print("臨時 SQLite 已自動刪除。")
    print("沒有任何優惠被正式發布。")


if __name__ == "__main__":
    main()

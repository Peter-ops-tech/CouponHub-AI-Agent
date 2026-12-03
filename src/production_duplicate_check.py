
"""CouponHub：正式 SQLite 唯讀重複候選查詢。"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from src.database import DB_PATH


def find_production_candidates(draft, db_path=None, limit=20):
    """從正式資料庫尋找相同商家的既有優惠。"""

    if not isinstance(draft, dict):
        raise ValueError("draft 必須是字典")

    merchant = str(draft.get("merchant") or "").strip()

    if not merchant:
        raise ValueError("缺少商家名稱")

    if not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit 必須介於 1 到 100")

    path = Path(
        db_path if db_path is not None else DB_PATH
    ).expanduser().resolve()

    if not path.is_file():
        raise FileNotFoundError(f"找不到資料庫：{path}")

    # 以唯讀模式開啟 SQLite
    readonly_uri = path.as_uri() + "?mode=ro"

    with closing(
        sqlite3.connect(
            readonly_uri,
            uri=True,
            timeout=5,
        )
    ) as conn:

        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")

        rows = conn.execute(
            """
            SELECT
                id,
                merchant,
                title,
                category,
                channel,
                description,
                valid_from,
                valid_until,
                terms,
                source_url,
                review_status
            FROM offers
            WHERE merchant = ?
              AND review_status IN ('pending', 'approved')
            ORDER BY id DESC
            LIMIT ?
            """,
            (merchant, limit + 1),
        ).fetchall()

    truncated = len(rows) > limit
    candidates = [dict(row) for row in rows[:limit]]

    return {
        "merchant": merchant,
        "status": (
            "candidates_found"
            if candidates
            else "no_same_merchant"
        ),
        "candidate_count": len(candidates),
        "candidates": candidates,
        "truncated": truncated,
        "database_mode": "read_only",
        "needs_manual_review": True,
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--merchant",
        default="中國信託產物保險股份有限公司",
        help="要檢查的商家名稱",
    )

    args = parser.parse_args()

    print("=== CouponHub 正式 SQLite 唯讀查重 ===")

    try:
        result = find_production_candidates(
            {"merchant": args.merchant}
        )

        print("商家：", result["merchant"])
        print("查詢狀態：", result["status"])
        print("候選數量：", result["candidate_count"])
        print("資料庫模式：", result["database_mode"])

        if result["candidates"]:
            print("\n找到可能重複的優惠：")

            for item in result["candidates"]:
                print(
                    f"ID {item['id']}｜"
                    f"{item['title']}｜"
                    f"{item['review_status']}"
                )

            print("\n這些候選仍需要語意比對。")

        else:
            print("\n沒有找到相同商家的優惠。")
            print("不代表已完全排除重複。")

        if result["truncated"]:
            print("\n注意：候選數量超過查詢上限。")

        print("\n正式 SQLite：未修改。")

    except Exception as error:
        print(
            f"查詢失敗：{type(error).__name__}: {error}"
        )


if __name__ == "__main__":
    main()

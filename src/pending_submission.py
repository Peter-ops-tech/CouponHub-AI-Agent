
"""CouponHub：經管理員確認後，提交 pending；含隔離資料庫測試。"""

import sqlite3
import tempfile
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

from src.database import DB_PATH, create_offers_table


FIELDS = (
    "merchant", "title", "category", "channel", "description",
    "valid_from", "valid_until", "terms", "source_url",
)


def submit_pending(offer, *, confirmed=False, db_path=None):
    """已人工確認時才寫入 pending；同商家候選需先另行查重。"""

    if not confirmed:
        raise ValueError("必須先由管理員確認優惠來源、條款及日期。")

    if not isinstance(offer, dict):
        raise ValueError("優惠資料必須為字典。")

    values = {
        key: str(offer.get(key) or "").strip()
        for key in FIELDS
    }

    missing = [key for key in FIELDS if not values[key]]

    if missing:
        raise ValueError(
            "必要欄位不得空白：" + ", ".join(missing)
        )

    try:
        start = date.fromisoformat(values["valid_from"])
        end = date.fromisoformat(values["valid_until"])

        if (
            start.isoformat() != values["valid_from"]
            or end.isoformat() != values["valid_until"]
        ):
            raise ValueError

    except ValueError:
        raise ValueError(
            "日期格式必須為 YYYY-MM-DD。"
        ) from None

    if start > end:
        raise ValueError("優惠結束日期不可早於開始日期。")

    if end < date.today():
        raise ValueError("已過期的優惠不能送審。")

    parsed_url = urlparse(values["source_url"])

    if (
        parsed_url.scheme != "https"
        or not parsed_url.hostname
    ):
        raise ValueError(
            "來源網址必須為完整 HTTPS 網址。"
        )

    path = Path(
        db_path if db_path is not None else DB_PATH
    ).expanduser().resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"資料庫不存在：{path}"
        )

    with closing(
        sqlite3.connect(path, timeout=10)
    ) as conn:

        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE")

        try:
            # 必須使用已存在、已啟用的分類
            category = conn.execute(
                """
                SELECT name
                FROM categories
                WHERE name = ?
                  AND is_active = 1
                """,
                (values["category"],),
            ).fetchone()

            if category is None:
                raise ValueError(
                    "分類不存在或已停用，"
                    "請先選擇有效分類。"
                )

            # 保守保護：有同商家候選，先不要寫入
            same_merchant = conn.execute(
                """
                SELECT id
                FROM offers
                WHERE merchant = ?
                  AND review_status IN ('pending', 'approved')
                ORDER BY id DESC
                LIMIT 1
                """,
                (values["merchant"],),
            ).fetchone()

            if same_merchant:
                raise ValueError(
                    f"商家已有候選優惠 ID {same_merchant[0]}，"
                    "需先完成語意查重與人工判斷，"
                    "暫不送審。"
                )

            # 確認資料正確後，才建立 pending 紀錄
            cursor = conn.execute(
                """
                INSERT INTO offers (
                    merchant, title, category, channel,
                    description, valid_from, valid_until,
                    terms, source_url, review_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                """,
                tuple(values[key] for key in FIELDS),
            )

            offer_id = cursor.lastrowid

            conn.commit()

            return offer_id

        except Exception:
            conn.rollback()
            raise


def main():
    """只在臨時 SQLite 進行測試，不碰正式資料庫。"""

    with tempfile.TemporaryDirectory(
        prefix="couponhub_pending_test_"
    ) as temp:

        path = Path(temp) / "sandbox.db"

        # 建立與正式 offers 相同結構的測試資料表
        with closing(sqlite3.connect(path)) as conn:

            conn.execute("PRAGMA foreign_keys = ON")

            with conn:
                conn.execute(
                    """
                    CREATE TABLE categories (
                        name TEXT PRIMARY KEY,
                        sort_order INTEGER NOT NULL DEFAULT 0,
                        is_active INTEGER NOT NULL DEFAULT 1
                    )
                    """
                )

                conn.execute(
                    "INSERT INTO categories(name) VALUES ('美食')"
                )

                create_offers_table(conn, "offers")

        today = date.today()

        # 虛構資料只存在隔離測試資料庫
        offer = {
            "merchant": "測試商家（隔離資料庫）",
            "title": "測試優惠（不得正式發布）",
            "category": "美食",
            "channel": "測試通路",
            "description": "只用於驗證待審核送審流程",
            "valid_from": today.isoformat(),
            "valid_until": (
                today + timedelta(days=30)
            ).isoformat(),
            "terms": "僅供隔離測試，不是真實優惠",
            "source_url": "https://example.com/test-only",
        }

        # 測試一：沒有人工確認，必須拒絕
        try:
            submit_pending(offer, db_path=path)

            raise AssertionError("未確認卻允許寫入")

        except ValueError as error:
            print("未確認阻擋：成功｜", error)

        # 測試二：確認後，只能存為 pending
        offer_id = submit_pending(
            offer,
            confirmed=True,
            db_path=path,
        )

        with closing(sqlite3.connect(path)) as conn:
            row = conn.execute(
                """
                SELECT review_status
                FROM offers
                WHERE id = ?
                """,
                (offer_id,),
            ).fetchone()

            assert row and row[0] == "pending"

        print(
            "確認後寫入 pending：成功｜ID",
            offer_id,
        )

        # 測試三：再次新增相同商家，必須阻擋
        try:
            submit_pending(
                offer,
                confirmed=True,
                db_path=path,
            )

            raise AssertionError(
                "未阻擋相同商家再次送審"
            )

        except ValueError as error:
            print("候選查重阻擋：成功｜", error)

    print(
        "隔離 SQLite 已刪除；"
        "正式 couponhub.db 未修改。"
    )


if __name__ == "__main__":
    main()

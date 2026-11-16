
"""CouponHub 作業 3：獨立 SQLite 管理後台測試環境。"""

import runpy
import sqlite3
from contextlib import closing
from pathlib import Path

import src.database as database
import src.tools as tools
import src.duplicate_agent as duplicate_agent

ROOT = Path(__file__).resolve().parent

# 專用測試資料庫，絕不使用正式 couponhub.db
TEST_DB = ROOT / "data" / "hw3_admin_sandbox.db"
PRODUCTION_DB = ROOT / "data" / "couponhub.db"

if TEST_DB.resolve() == PRODUCTION_DB.resolve():
    raise RuntimeError("測試資料庫不可與正式資料庫相同！")

# 所有資料庫模組暫時改用測試資料庫
# 僅影響目前這個 Python 執行程序
database.DB_PATH = TEST_DB
tools.DB_PATH = TEST_DB
duplicate_agent.DB_PATH = TEST_DB

# 測試 Trace 也與正式紀錄分開
duplicate_agent.TRACE_PATH = (
    ROOT / "logs" / "hw3_admin_sandbox_traces.jsonl"
)

# 建立測試資料庫及必要資料表
database.init_db()

with closing(sqlite3.connect(TEST_DB)) as conn:
    with conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM offers"
        ).fetchone()[0]

        # 只有空白測試資料庫才建立測試優惠
        if total == 0:
            test_offers = [
                (
                    "作業3測試商家",
                    "滿150元贈蛋捲冰淇淋券",
                    "美食",
                    "門市",
                    "單筆消費滿150元，"
                    "贈送蛋捲冰淇淋兌換券一張",
                    "2026-11-01",
                    "2026-11-30",
                    "每筆限兌換一次",
                    "https://example.com/test-only",
                    "approved",
                ),
                (
                    "作業3測試商家",
                    "消費達標贈甜點兌換券",
                    "美食",
                    "門市",
                    "單筆結帳滿新台幣150元，"
                    "可獲得蛋捲冰淇淋兌換券一張",
                    "2026-11-01",
                    "2026-11-30",
                    "每筆限兌換一次",
                    "https://example.com/test-only",
                    "pending",
                ),
            ]

            conn.executemany("""
                INSERT INTO offers (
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
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, test_offers)

# 每次 Streamlit 重新執行時，
# 都重新載入原本的管理後台畫面
runpy.run_path(
    str(ROOT / "admin_app.py"),
    run_name="__main__",
)

import streamlit as st

st.sidebar.warning(
    "作業 3 測試環境：目前使用獨立測試資料庫，"
    "資料並非真實商家優惠。"
)

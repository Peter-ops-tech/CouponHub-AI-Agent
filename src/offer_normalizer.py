
"""CouponHub 期末專案：優惠資料日期正規化與基本驗證。"""

import re
from datetime import date

from src.source_reader import fetch_public_offers


def parse_offer_date(value):
    """將民國日期或 ISO 日期轉成 YYYY-MM-DD。"""
    text = str(value or "").strip()

    try:
        # 民國日期，例如 1150701
        if re.fullmatch(r"\d{7}", text):
            year = int(text[:3]) + 1911
            month = int(text[3:5])
            day = int(text[5:7])
            return date(year, month, day)

        # 西元日期，例如 2026-07-01
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text)

    except ValueError:
        pass

    return None


def normalize_offer(record):
    """將公開資料轉換成可供後續審核的資料草稿。"""

    start = parse_offer_date(record.get("優惠起日"))
    end = parse_offer_date(record.get("優惠迄日"))
    today = date.today()

    if not start or not end or start > end:
        date_status = "日期待確認"
    elif end < today:
        date_status = "已過期"
    elif start > today:
        date_status = "尚未開始"
    else:
        date_status = "日期有效"

    return {
        "merchant": record.get("優惠商店名稱", ""),
        "description": record.get("優惠項目", ""),
        "valid_from": start.isoformat() if start else None,
        "valid_until": end.isoformat() if end else None,
        "date_status": date_status,
        "source_url": record.get("網址", ""),
        "terms": record.get("備註", ""),
        "eligibility_note": (
            "來源為特約優惠資料，適用身分需人工確認。"
        ),
        "needs_manual_review": True,
    }


if __name__ == "__main__":
    result = fetch_public_offers()

    print("=== CouponHub 優惠資料驗證 ===")
    print("來源總筆數：", result["count"])

    for index, record in enumerate(
        result["records"][:3], start=1
    ):
        normalized = normalize_offer(record)

        print(f"\n=== 第 {index} 筆 ===")
        print("商家：", normalized["merchant"])
        print("優惠內容：", normalized["description"][:100])
        print("開始日期：", normalized["valid_from"])
        print("結束日期：", normalized["valid_until"])
        print("日期狀態：", normalized["date_status"])
        print("適用資格：", normalized["eligibility_note"])
        print("人工審核：", normalized["needs_manual_review"])

    print("\n驗證完成，未修改正式 SQLite。")

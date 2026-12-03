
"""CouponHub：八大品牌共用來源路由。

依品牌選擇已驗證的資料讀取方式。
不捏造優惠、不修改正式 SQLite。
"""

import argparse
import json

from src.brand_sources import BRAND_SOURCES
from src.pizzahut_draft_probe import fetch_offer_draft


def get_brand_offer(brand):
    """依品牌回傳官方優惠草稿或待人工核對狀態。"""

    if not isinstance(brand, str):
        return {
            "status": "invalid_brand",
            "message": "品牌名稱必須是文字。",
            "supported_brands": list(BRAND_SOURCES),
        }

    requested = brand.strip()

    matched = next(
        (
            name for name in BRAND_SOURCES
            if name.casefold() == requested.casefold()
        ),
        None,
    )

    if matched is None:
        return {
            "status": "unsupported_brand",
            "requested_brand": requested,
            "message": (
                "此品牌不在固定展示名單內。"
                "不可自動改查其他品牌。"
            ),
            "supported_brands": list(BRAND_SOURCES),
        }

    source = BRAND_SOURCES[matched]

    # 目前只有必勝客已通過官方 HTML 擷取測試
    if matched != "必勝客":
        return {
            "status": "manual_verification_required",
            "merchant": matched,
            "category": source["category"],
            "official_url": source["url"],
            "draft": None,
            "message": (
                "目前尚未建立可靠的自動讀取方式。"
                "請先人工核對官方優惠活動。"
            ),
        }

    try:
        draft = fetch_offer_draft()

        if (
            draft.get("merchant") != matched
            or not draft.get("title")
            or not draft.get("source_url")
        ):
            raise ValueError("取得的草稿資料不完整。")

        return {
            "status": "draft_ready",
            "merchant": matched,
            "category": source["category"],
            "official_url": draft["source_url"],
            "draft": draft,
            "message": "已取得官方優惠草稿，仍須人工審核。",
        }

    except Exception as error:
        return {
            "status": "source_unavailable",
            "merchant": matched,
            "category": source["category"],
            "official_url": source["url"],
            "draft": None,
            "message": (
                "官方來源讀取失敗，"
                "不以虛構資料替代。"
            ),
            "error_type": type(error).__name__,
        }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--brand",
        default="肯德基",
        help="要查詢的品牌名稱",
    )

    args = parser.parse_args()

    result = get_brand_offer(args.brand)

    print("=== CouponHub 八大品牌來源路由測試 ===")
    print(json.dumps(
        result,
        ensure_ascii=False,
        indent=2,
    ))

    print("\n正式 SQLite 未修改。")


if __name__ == "__main__":
    main()

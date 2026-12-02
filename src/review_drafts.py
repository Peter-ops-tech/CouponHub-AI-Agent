
"""CouponHub 期末：將公開來源資料轉成待審核草稿。

本模組只產生 Python 字典，不寫入正式 SQLite。
"""

from src.source_reader import (
    SOURCE_NAME,
    SOURCE_URL,
    fetch_public_offers,
)
from src.offer_normalizer import normalize_offer


def build_review_draft(record):
    """保留來源證據、標準化欄位與待確認事項。"""

    normalized = normalize_offer(record)

    merchant = str(normalized["merchant"] or "").strip()
    description = str(
        normalized["description"] or ""
    ).strip()

    raw_channel = str(
        record.get("商店型式") or ""
    ).strip()

    channel_map = {
        "實體": "門市",
        "網路": "網路",
    }

    issues = ["適用身分尚未確認", "優惠利益及條款尚未核對"]

    if not merchant:
        issues.append("缺少商家名稱")

    if not description:
        issues.append("缺少優惠內容")

    if normalized["date_status"] != "日期有效":
        issues.append(
            "活動日期狀態：" + normalized["date_status"]
        )

    if raw_channel not in channel_map:
        issues.append("使用通路需要人工確認")

    # 目前來源可能包含保險、教育等服務，
    # 不強制歸入美食、購物、商城、外送。
    issues.append("CouponHub 分類尚未確認")

    return {
        "merchant": merchant,
        "title": None,
        "category": None,
        "channel": channel_map.get(raw_channel),
        "description": description,
        "valid_from": normalized["valid_from"],
        "valid_until": normalized["valid_until"],
        "date_status": normalized["date_status"],
        "terms": normalized["terms"],
        "source_url": SOURCE_URL,
        "merchant_website": normalized["source_url"],
        "source_name": SOURCE_NAME,
        "source_record_id": record.get("編號"),
        "eligibility_note": normalized["eligibility_note"],
        "review_issues": issues,
        "needs_manual_review": True,
        "draft_status": "not_saved",
    }


if __name__ == "__main__":
    result = fetch_public_offers()

    print("=== CouponHub 待審核草稿產生 ===")
    print("來源資料筆數：", result["count"])

    for index, raw in enumerate(
        result["records"][:3], start=1
    ):
        draft = build_review_draft(raw)

        print(f"\n=== 草稿 {index} ===")
        print("商家：", draft["merchant"])
        print("分類：", draft["category"])
        print("通路：", draft["channel"])
        print("開始：", draft["valid_from"])
        print("結束：", draft["valid_until"])
        print("日期狀態：", draft["date_status"])
        print("來源：", draft["source_name"])

        print("待確認事項：")
        for issue in draft["review_issues"]:
            print(" -", issue)

        print("草稿狀態：", draft["draft_status"])

    print("\n完成：資料尚未寫入 SQLite。")


"""CouponHub：八大品牌批次蒐集與安全草稿暫存。

一次處理八大品牌：
1. 使用現有官方來源路由
2. 彙整可取得的優惠草稿
3. 唯讀檢查正式 SQLite 的同商家候選
4. 儲存至獨立 JSON 待審核清單

不會新增、核准或發布正式優惠。
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from src.brand_sources import BRAND_SOURCES
from src.brand_source_router import get_brand_offer
from src.production_duplicate_check import (
    find_production_candidates,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DRAFT_DIR = PROJECT_ROOT / "data" / "agent_drafts"


def collect_brand_batch():
    """逐一執行八大品牌來源路由，建立批次結果。"""

    records = []

    for brand, info in BRAND_SOURCES.items():

        print(f"\n正在處理：{brand}")

        record = {
            "merchant": brand,
            "category": info["category"],
            "official_url": info["url"],
            "status": "not_checked",
            "draft": None,
            "duplicate_check": "not_checked",
            "candidate_ids": [],
            "review_issues": [],
            "needs_manual_review": True,
        }

        try:
            result = get_brand_offer(brand)
            status = result.get(
                "status", "source_unavailable"
            )

            record["status"] = status

            # 官方來源尚無可靠的自動讀取方式
            if status == "manual_verification_required":
                record["review_issues"].append(
                    "須人工核對官方活動，尚未取得優惠資料"
                )

            elif status == "source_unavailable":
                record["review_issues"].append(
                    "來源讀取失敗，不能產生優惠草稿"
                )

            elif status == "draft_ready":
                draft = result.get("draft")

                if (
                    not isinstance(draft, dict)
                    or draft.get("merchant") != brand
                    or not draft.get("title")
                    or not draft.get("description")
                    or not draft.get("source_url")
                ):
                    record["status"] = "invalid_draft"
                    record["review_issues"].append(
                        "草稿缺少必要來源資料"
                    )

                else:
                    record["draft"] = draft

                    record["review_issues"].extend(
                        draft.get("review_issues") or []
                    )

                    if not draft.get("valid_from"):
                        record["review_issues"].append(
                            "開始日期尚未確認"
                        )

                    if not draft.get("valid_until"):
                        record["review_issues"].append(
                            "結束日期尚未確認"
                        )

                    if not draft.get("terms"):
                        record["review_issues"].append(
                            "完整使用條款尚未確認"
                        )

                    # 唯讀查詢正式資料庫
                    try:
                        duplicate_result = (
                            find_production_candidates(
                                {"merchant": brand}
                            )
                        )

                        record["duplicate_check"] = (
                            duplicate_result["status"]
                        )

                        record["candidate_ids"] = [
                            item["id"]
                            for item in duplicate_result[
                                "candidates"
                            ]
                        ]

                        if duplicate_result["truncated"]:
                            record["review_issues"].append(
                                "同商家候選超過查詢上限"
                            )

                        if record["candidate_ids"]:
                            record["review_issues"].append(
                                "存在同商家候選，需進一步語意查重"
                            )

                    except Exception as error:
                        record["duplicate_check"] = (
                            "check_failed"
                        )
                        record["review_issues"].append(
                            f"查重失敗：{type(error).__name__}"
                        )

            else:
                record["review_issues"].append(
                    "來源狀態異常，須人工處理"
                )

        except Exception as error:
            record["status"] = "source_unavailable"
            record["review_issues"].append(
                f"執行失敗：{type(error).__name__}"
            )

        records.append(record)

        print("處理狀態：", record["status"])
        print("查重狀態：", record["duplicate_check"])

    return {
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "source_count": len(BRAND_SOURCES),
        "draft_count": sum(
            item["draft"] is not None
            for item in records
        ),
        "records": records,
        "storage_status": "local_staging_only",
    }


def save_batch(batch):
    """寫入獨立 JSON，不修改正式優惠資料庫。"""

    DRAFT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    output_path = (
        DRAFT_DIR / f"brand_batch_{timestamp}.json"
    )

    with output_path.open(
        "x", encoding="utf-8"
    ) as file:
        json.dump(
            batch,
            file,
            ensure_ascii=False,
            indent=2,
        )

    return output_path


def main():
    print("=== CouponHub 八大品牌批次蒐集 ===")

    batch = collect_brand_batch()

    output_path = save_batch(batch)

    print("\n=== 批次結果摘要 ===")

    for record in batch["records"]:
        print(
            f"{record['merchant']}｜"
            f"{record['status']}"
        )

    print("\n檢查品牌數：", batch["source_count"])
    print("取得草稿數：", batch["draft_count"])
    print("待審核清單：", output_path)

    print("\n所有草稿均未審核。")
    print("本次未修改正式 SQLite，也未發布優惠。")


if __name__ == "__main__":
    main()


"""必勝客官方優惠 → 結構化草稿測試。

只擷取來源內容，不產生未經確認的日期，
不寫入 CouponHub SQLite。
"""

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from src.brand_offer_probe import VisibleTextParser


SOURCE_URL = (
    "https://www.pizzahut.com.tw/promotions/"
    "?mode=cpSch&type=plu"
)

TARGET_CODE = "93031"


def fetch_offer_draft():
    request = Request(
        SOURCE_URL,
        headers={
            "User-Agent": "CouponHub-Course-Prototype/0.1"
        },
    )

    with urlopen(request, timeout=15) as response:
        if response.status != 200:
            raise RuntimeError(
                f"HTTP 狀態異常：{response.status}"
            )

        content_type = response.headers.get(
            "Content-Type", ""
        )

        if "text/html" not in content_type.lower():
            raise RuntimeError("來源並非 HTML")

        raw = response.read(600001)

        if len(raw) > 600000:
            raise RuntimeError("HTML 超過讀取上限")

        html = raw.decode("utf-8", errors="replace")

    parser = VisibleTextParser()
    parser.feed(html)

    parts = parser.parts

    # 只尋找指定優惠代碼
    matches = [
        (i, text)
        for i, text in enumerate(parts)
        if re.search(
            rf"(?<!\d){TARGET_CODE}(?!\d)",
            text,
        )
    ]

    if not matches:
        raise ValueError(
            f"官方頁面未找到優惠代碼 {TARGET_CODE}"
        )

    index, title = matches[-1]

    # 取得優惠標題後方的內容
    details = []

    for text in parts[index + 1:index + 8]:
        if "立 即 訂 購" in text or "立即訂購" in text:
            break

        if re.search(r"(?<!\d)\d{5}(?!\d)", text):
            break

        if text.strip():
            details.append(text.strip())

    draft = {
        "merchant": "必勝客",
        "title": title.strip(),
        "category": "美食",
        "channel": "外帶",
        "description": "\n".join(details),
        "valid_from": None,
        "valid_until": None,
        "date_status": "日期待確認",
        "terms": None,
        "source_url": SOURCE_URL,
        "source_type": "官方網站",
        "review_status": "not_saved",
        "needs_manual_review": True,
        "review_issues": [
            "優惠開始與結束日期尚未確認",
            "適用門市及完整條款尚未核對",
            "尚未進行正式資料庫語意查重",
        ],
    }

    return draft


def main():
    print("=== 必勝客優惠草稿整理測試 ===")

    try:
        draft = fetch_offer_draft()

        print(
            json.dumps(
                draft,
                ensure_ascii=False,
                indent=2,
            )
        )

        print("\n草稿建立成功，但尚未通過審核。")
        print("未寫入正式 SQLite。")

    except (HTTPError, URLError, OSError, ValueError,
            RuntimeError) as error:
        print(
            f"整理失敗：{type(error).__name__}: {error}"
        )


if __name__ == "__main__":
    main()

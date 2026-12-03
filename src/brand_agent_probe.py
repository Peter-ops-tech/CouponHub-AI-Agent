
"""CouponHub：品牌優惠 Agent Tool Calling 整合測試。

流程：
LLM 選擇工具 → 取得官方來源草稿 → LLM 整理摘要。
不寫入正式 SQLite。
"""

import json
import os

from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from src.pizzahut_draft_probe import fetch_offer_draft


@tool
def read_brand_offer(brand: str) -> str:
    """讀取品牌官方優惠來源。目前僅支援必勝客。"""

    if brand != "必勝客":
        return json.dumps(
            {
                "error": "目前尚未完成此品牌的來源讀取",
                "brand": brand,
            },
            ensure_ascii=False,
        )

    draft = fetch_offer_draft()

    return json.dumps(
        draft,
        ensure_ascii=False,
    )


def main():
    print("=== CouponHub 品牌優惠 Agent 測試 ===")

    llm = ChatOllama(
        model="llama3.2:latest",
        temperature=0,
        base_url=os.getenv(
            "OLLAMA_BASE_URL",
            "http://127.0.0.1:11434",
        ),
    )

    # 讓 LLM 自行決定是否呼叫工具
    agent = llm.bind_tools([read_brand_offer])

    print("\n[1] Agent 選擇工具...")

    response = agent.invoke([
        (
            "system",
            "你是 CouponHub 優惠資料取得 Agent。"
            "取得真實優惠必須使用工具，"
            "不可憑空編造優惠內容。",
        ),
        (
            "human",
            "請使用 read_brand_offer 工具"
            "讀取「必勝客」的官方優惠資料。",
        ),
    ])

    calls = response.tool_calls or []

    selected = next(
        (
            call for call in calls
            if call.get("name") == "read_brand_offer"
        ),
        None,
    )

    if selected is None:
        print("Agent 沒有呼叫指定工具，停止處理。")
        return

    print("Agent 選擇：", selected["name"])
    print("工具參數：", selected.get("args", {}))

    print("\n[2] 執行官方來源工具...")

    try:
        observation = read_brand_offer.invoke(
            selected.get("args") or {}
        )

        draft = json.loads(observation)

        if "error" in draft:
            print("工具回報：", draft["error"])
            return

        if not draft.get("title"):
            print("沒有取得優惠標題，停止處理。")
            return

        print("商家：", draft["merchant"])
        print("標題：", draft["title"])
        print("內容：", draft["description"])
        print("來源：", draft["source_url"])

        print("\n[3] Llama 3.2 整理優惠摘要...")

        summary = llm.invoke([
            (
                "system",
                "你是優惠整理助理。"
                "只能根據提供的資料摘要，"
                "不可捏造日期、價格、限制或條款。"
                "若有效日期或條款未知，"
                "必須明確說明尚待確認。"
                "請用繁體中文，簡短回答。",
            ),
            (
                "human",
                json.dumps(
                    draft,
                    ensure_ascii=False,
                ),
            ),
        ])

        print("\nAI 初步摘要（尚未人工審核）：")
        print(summary.content)

        print("\n[4] 安全檢查")

        # 原始來源中的未知欄位不因 LLM 摘要而補寫
        print(
            "日期：",
            draft.get("valid_from"),
            "～",
            draft.get("valid_until"),
        )

        print(
            "完整條款：",
            draft.get("terms"),
        )

        print("狀態：", draft["review_status"])
        print("需要人工確認：", draft["needs_manual_review"])

        print("\n測試完成，正式 SQLite 未修改。")

    except Exception as error:
        print(
            "測試失敗：",
            type(error).__name__,
            str(error),
        )


if __name__ == "__main__":
    main()

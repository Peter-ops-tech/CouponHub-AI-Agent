
"""CouponHub 期末：LLM Tool Calling + 公開優惠資料品質驗證。"""

import json
import os

from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from src.source_reader import fetch_public_offers
from src.offer_normalizer import normalize_offer


@tool
def read_public_offers() -> str:
    """讀取臺北市政府公開特約優惠資料，並驗證活動日期與必要欄位。"""

    data = fetch_public_offers()
    records = []

    for raw in data["records"][:3]:
        item = normalize_offer(raw)

        description = str(item["description"] or "")
        terms = str(item["terms"] or "")

        missing_fields = []
        for field in ("merchant", "description", "valid_from", "valid_until"):
            if not item.get(field):
                missing_fields.append(field)

        records.append({
            "merchant": item["merchant"],
            "description": description[:1200],
            "description_truncated": len(description) > 1200,
            "valid_from": item["valid_from"],
            "valid_until": item["valid_until"],
            "date_status": item["date_status"],
            "terms": terms[:500],
            "eligibility_note": item["eligibility_note"],
            "merchant_website": item["source_url"],
            "missing_fields": missing_fields,
            "needs_manual_review": True,
        })

    return json.dumps({
        "source_name": data["source_name"],
        "source_url": data["source_url"],
        "total_count": data["count"],
        "processed_count": len(records),
        "source_scope": "政府特約優惠，非所有消費者都適用",
        "records": records,
    }, ensure_ascii=False)


def main():
    print("=== CouponHub 後台 Agent：資料品質驗證 ===")

    llm = ChatOllama(
        model="llama3.2:latest",
        temperature=0,
        base_url=os.getenv(
            "OLLAMA_BASE_URL",
            "http://127.0.0.1:11434"
        ),
    )

    agent_llm = llm.bind_tools([read_public_offers])

    question = (
        "請使用可用工具取得政府特約優惠，"
        "檢查資料品質，整理需要人工確認的事項。"
    )

    print("\n1. User Input:")
    print(question)

    try:
        response = agent_llm.invoke([
            (
                "system",
                "你是 CouponHub 後台優惠 Agent。"
                "必須先使用資料來源工具，不得編造優惠。"
            ),
            ("human", question),
        ])

        print("\n2. Agent Decision:")

        if not response.tool_calls:
            print("模型沒有呼叫工具，停止流程。")
            return

        results = []

        for call in response.tool_calls:
            print("選擇工具：", call["name"])

            if call["name"] != "read_public_offers":
                print("未知工具，跳過。")
                continue

            observation = read_public_offers.invoke(
                call.get("args") or {}
            )

            data = json.loads(observation)
            results.append(data)

            print("\n3. Tool Observation:")
            print("資料來源：", data["source_name"])
            print("來源總筆數：", data["total_count"])
            print("本次處理筆數：", data["processed_count"])

            for index, item in enumerate(data["records"], 1):
                print(f"\n第 {index} 筆：{item['merchant']}")
                print("開始日期：", item["valid_from"])
                print("結束日期：", item["valid_until"])
                print("日期狀態：", item["date_status"])
                print("缺漏欄位：", item["missing_fields"])
                print("人工審核：", item["needs_manual_review"])

        if not results:
            print("沒有成功取得資料，停止流程。")
            return

        print("\n4. LLM 整理與查核...")

        answer = llm.invoke([
            (
                "system",
                "你是優惠資料品質分析助理。"
                "只能根據工具提供的資料回答。"
                "Python 已驗證的日期與狀態不得自行改寫。"
                "所有政府特約優惠都必須保留適用資格待確認提示。"
                "不得將缺少的條款自行補齊。"
                "若 description_truncated 為 true，"
                "必須提醒資料只是部分內容。"
                "不得宣稱所有消費者皆適用。"
            ),
            (
                "human",
                "請以繁體中文，逐筆列出：\n"
                "1. 商家名稱\n"
                "2. 優惠內容摘要\n"
                "3. 西元活動期間與日期狀態\n"
                "4. 適用資格及限制\n"
                "5. 需要人工確認的事項\n\n"
                "以下是經 Python 處理的工具資料：\n"
                + json.dumps(results, ensure_ascii=False)
            ),
        ])

        print("\n5. Final Answer:")
        print(answer.content)

        print("\n=== 執行結果 ===")
        print("Tool Calling：已執行")
        print("Python 日期驗證：已執行")
        print("優惠發布：尚未進行")
        print("人工審核：仍然必要")
        print("正式 SQLite：未修改")

    except Exception as error:
        print(
            f"\nAgent 執行失敗："
            f"{type(error).__name__}: {error}"
        )


if __name__ == "__main__":
    main()

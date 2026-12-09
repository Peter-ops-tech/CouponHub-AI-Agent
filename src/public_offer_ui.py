"""CouponHub 期末：後台 AI 公開優惠來源預覽介面。"""
from src.batch_review_ui import render_batch_review_panel
from src.brand_offer_ui import render_brand_offer_panel

from src.pending_review_ui import render_pending_review_form

from src.production_duplicate_check import find_production_candidates

import json
import os

import streamlit as st
from langchain_ollama import ChatOllama

from src.source_agent import read_public_offers


def render_public_offer_tab():
    """在管理後台展示 Agent 取得並驗證的優惠資料。"""

    st.header("🤖 AI 自動整理優惠")

    render_brand_offer_panel()
    st.divider()

    # 八大品牌批次蒐集與草稿總覽
    render_batch_review_panel()
    st.divider()
    
    st.info(
        "目前先從臺北市政府公開特約優惠資料取得資訊。"
        "此來源有適用資格限制，不代表所有消費者皆可使用。"
    )

    st.caption(
        "本階段只預覽前三筆資料，不新增、核准或發布優惠。"
    )

    if st.button(
        "🤖 啟動 AI Agent 讀取優惠",
        key="hw4_read_offers",
        use_container_width=True,
    ):
        # 避免失敗時顯示上次成功的舊結果
        st.session_state.pop("hw4_public_preview", None)

        with st.spinner("Agent 正在選擇工具並讀取公開資料..."):
            try:
                llm = ChatOllama(
                    model="llama3.2:latest",
                    temperature=0,
                    base_url=os.getenv(
                        "OLLAMA_BASE_URL",
                        "http://127.0.0.1:11434",
                    ),
                )

                agent = llm.bind_tools([read_public_offers])

                response = agent.invoke([
                    (
                        "system",
                        "你是 CouponHub 後台資料取得 Agent。"
                        "必須先使用工具取得真實資料，"
                        "不得自行產生優惠。"
                    ),
                    (
                        "human",
                        "請使用 read_public_offers 工具"
                        "取得公開特約優惠資料。"
                    ),
                ])

                calls = response.tool_calls or []

                selected_call = next(
                    (
                        call for call in calls
                        if call["name"] == "read_public_offers"
                    ),
                    None,
                )

                if selected_call is None:
                    st.warning(
                        "Agent 沒有選擇允許的工具，"
                        "因此停止資料讀取。"
                    )
                else:
                    # 真正執行 LLM 所選擇的 Python Tool
                    observation = read_public_offers.invoke(
                        selected_call.get("args") or {}
                    )

                    data = json.loads(observation)

                    st.session_state["hw4_public_preview"] = data

                    st.success(
                        "Agent 成功呼叫 read_public_offers！"
                    )

            except Exception as error:
                st.error(
                    f"Agent 執行失敗："
                    f"{type(error).__name__}: {error}"
                )

    data = st.session_state.get("hw4_public_preview")

    if not data:
        return

    st.divider()
    st.subheader("📋 來源取得結果")

    st.write("來源：", data.get("source_name", "未知"))
    st.write("來源總筆數：", data.get("total_count", 0))
    st.write("本次預覽：", data.get("processed_count", 0))

    records = data.get("records", [])

    for index, item in enumerate(records, 1):
        merchant = item.get("merchant") or "未知商家"

        with st.expander(
            f"草稿 {index}｜{merchant}",
            expanded=(index == 1),
        ):
            st.write("**商家名稱：**", merchant)

            st.write(
                "**優惠期間：**",
                f"{item.get('valid_from') or '未知'} ～ "
                f"{item.get('valid_until') or '未知'}",
            )

            st.write(
                "**日期狀態：**",
                item.get("date_status", "未知"),
            )

            st.text_area(
                "優惠內容",
                value=item.get("description") or "",
                height=140,
                disabled=True,
                key=f"hw4_desc_{index}",
            )

            st.text_area(
                "原始條款／備註",
                value=item.get("terms") or "",
                height=90,
                disabled=True,
                key=f"hw4_terms_{index}",
            )

            st.warning(
                item.get("eligibility_note")
                or "適用資格需要人工確認。"
            )

            missing = item.get("missing_fields") or []

            if missing:
                st.error(
                    "缺少必要欄位：" + "、".join(missing)
                )

            if item.get("description_truncated"):
                st.warning("優惠內容過長，預覽並非完整原文。")

            st.caption(
                "資料來源："
                + str(data.get("source_url") or "未知")
            )

            st.info(
                "狀態：未儲存草稿。"
                "必須確認分類、優惠條款及適用資格，"
                "才能考慮送交正式後台審核。"
            )

            
            # ---------- 正式資料庫唯讀查重 ----------
            st.markdown("#### 🔎 正式資料庫重複檢查")

            if st.button(
                "檢查是否已有相同商家的優惠",
                key=f"hw4_production_check_{index}",
            ):
                try:
                    result = find_production_candidates(
                        {"merchant": merchant}
                    )

                    if result["candidates"]:
                        st.warning(
                            f"找到 {result['candidate_count']} 筆"
                            "相同商家的候選優惠。"
                        )

                        for existing in result["candidates"]:
                            st.write(
                                f"ID {existing['id']}｜"
                                f"{existing['title']}｜"
                                f"{existing['review_status']}"
                            )

                        st.caption(
                            "以上僅為相同商家候選，"
                            "仍需要 AI 語意比對與人工確認。"
                        )

                    else:
                        st.info(
                            "正式 SQLite 中沒有找到"
                            "名稱完全相同的商家優惠。"
                            "但尚未完全排除重複。"
                        )

                    if result["truncated"]:
                        st.warning(
                            "候選數量超過查詢上限，"
                            "需要進一步檢查。"
                        )

                    st.caption(
                        "查詢模式：唯讀。"
                        "正式 SQLite 未修改。"
                    )

                except Exception as error:
                    st.error(
                        f"查重失敗："
                        f"{type(error).__name__}: {error}"
                    )
            # ---------- 人工確認與 pending 送審 ----------
            st.divider()

            render_pending_review_form(
                item,
                index,
                data,
            )

    st.divider()

    st.warning(
        "以上資料僅供預覽。"
        "目前不會寫入 CouponHub 正式 SQLite。"
    )


"""CouponHub：八大品牌優惠 Agent 介面（必勝客試驗版）。"""

import json
import os

import streamlit as st
from langchain_ollama import ChatOllama

from src.brand_agent_probe import read_brand_offer
from src.pending_review_ui import render_pending_review_form


def render_brand_offer_panel():
    """在管理後台讀取並預覽必勝客官方優惠。"""

    st.subheader("🍕 八大品牌優惠 Agent")

    st.caption(
        "目前先支援必勝客官方優惠代碼 93031。"
        "其他品牌的來源仍在開發中。"
    )

    if st.button(
        "🤖 AI 讀取必勝客官方優惠",
        key="hw4_pizzahut_agent_button",
        use_container_width=True,
    ):
        st.session_state.pop(
            "hw4_pizzahut_draft", None
        )

        with st.spinner(
            "Agent 正在選擇工具並讀取官方優惠..."
        ):
            try:
                llm = ChatOllama(
                    model="llama3.2:latest",
                    temperature=0,
                    base_url=os.getenv(
                        "OLLAMA_BASE_URL",
                        "http://127.0.0.1:11434",
                    ),
                )

                agent = llm.bind_tools(
                    [read_brand_offer]
                )

                response = agent.invoke([
                    (
                        "system",
                        "你是 CouponHub 後台優惠 Agent。"
                        "請根據使用者指定的品牌選擇工具。"
                        "不得自行編造優惠。",
                    ),
                    (
                        "human",
                        "請使用 read_brand_offer "
                        "讀取必勝客官方優惠。",
                    ),
                ])

                selected = next(
                    (
                        call for call in (
                            response.tool_calls or []
                        )
                        if call.get("name")
                        == "read_brand_offer"
                    ),
                    None,
                )

                if selected is None:
                    st.error(
                        "Agent 未選擇指定工具，停止讀取。"
                    )
                    return

                args = selected.get("args") or {}

                if args.get("brand") != "必勝客":
                    st.error(
                        "Agent 工具參數不符合指定品牌。"
                    )
                    return

                observation = read_brand_offer.invoke(
                    args
                )

                draft = json.loads(observation)

                if (
                    not isinstance(draft, dict)
                    or draft.get("merchant") != "必勝客"
                    or not draft.get("title")
                    or not draft.get("source_url")
                ):
                    st.error(
                        "官方來源資料不完整，停止處理。"
                    )
                    return

                st.session_state[
                    "hw4_pizzahut_draft"
                ] = draft

                st.success(
                    "AI Agent 成功取得必勝客優惠草稿！"
                )

            except Exception as error:
                st.error(
                    f"讀取失敗："
                    f"{type(error).__name__}: {error}"
                )

    draft = st.session_state.get(
        "hw4_pizzahut_draft"
    )

    if not draft:
        return

    st.divider()
    st.markdown("#### 📋 官方優惠草稿")

    st.write("**商家：**", draft["merchant"])
    st.write("**標題：**", draft["title"])
    st.write(
        "**分類：**",
        draft.get("category", "待確認"),
    )

    st.text_area(
        "官方優惠內容",
        value=draft.get("description") or "",
        height=120,
        disabled=True,
        key="hw4_pizzahut_description",
    )

    st.write(
        "**優惠期限：**",
        draft.get("date_status", "日期待確認"),
    )

    st.write(
        "**資料來源：**",
        draft["source_url"],
    )

    st.warning(
        "此優惠尚未確認開始及結束日期、"
        "適用資格與完整條款。"
        "不能直接發布到前台。"
    )

    st.info(
        "目前狀態：not_saved。"
        "以下表單僅供人工確認及欄位檢查，"
        "正式資料庫寫入功能維持關閉。"
    )

    render_pending_review_form(
        draft,
        900,
        {
            "source_url": draft["source_url"],
        },
    )

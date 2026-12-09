
"""CouponHub：八大品牌共用 AI Agent 管理介面。

LLM Tool Calling → 品牌來源路由 → 草稿預覽。
不自動核准、不寫入正式 SQLite。
"""

import json
import os

import streamlit as st
from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from src.brand_sources import BRAND_SOURCES
from src.brand_source_router import get_brand_offer
from src.pending_review_ui import render_pending_review_form


@tool
def read_eight_brand_source(brand: str) -> str:
    """查詢 CouponHub 八大品牌官方優惠來源。
    若來源尚無可靠自動讀取方式，回報需要人工核對。
    """
    result = get_brand_offer(brand)

    return json.dumps(
        result,
        ensure_ascii=False,
    )


def render_brand_offer_panel():
    """八大品牌 AI 取得與人工確認介面。"""

    st.subheader("🏪 八大品牌優惠 Agent")

    st.caption(
        "請選擇品牌。AI 會使用來源工具讀取資訊；"
        "若無法可靠自動取得，則顯示人工核對提示。"
    )

    brands = list(BRAND_SOURCES.keys())

    brand = st.selectbox(
        "選擇要讀取的品牌",
        brands,
        key="hw4_selected_brand",
    )

    if st.button(
        "🤖 啟動 AI Agent 讀取品牌優惠",
        key="hw4_brand_agent_button",
        use_container_width=True,
    ):
        # 清除前一次結果，避免誤用舊資料
        st.session_state.pop("hw4_brand_result", None)

        with st.spinner(
            f"Agent 正在查詢「{brand}」的官方來源..."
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
                    [read_eight_brand_source]
                )

                response = agent.invoke([
                    (
                        "system",
                        "你是 CouponHub 後台優惠 Agent。"
                        "必須使用 read_eight_brand_source "
                        "工具查詢指定品牌。"
                        "不可自行編造優惠。"
                        "不可改查其他品牌。",
                    ),
                    (
                        "human",
                        f"請使用工具查詢「{brand}」"
                        "的官方優惠資料。",
                    ),
                ])

                calls = response.tool_calls or []

                if len(calls) != 1:
                    st.error(
                        "Agent 沒有正確選擇單一工具，"
                        "本次停止查詢。"
                    )
                    return

                selected = calls[0]

                if (
                    selected.get("name")
                    != "read_eight_brand_source"
                ):
                    st.error(
                        "Agent 選擇了非預期工具。"
                    )
                    return

                args = selected.get("args") or {}

                requested = args.get("brand")

                # 不允許模型擅自改成其他品牌
                if (
                    not isinstance(requested, str)
                    or requested.strip().casefold()
                    != brand.casefold()
                ):
                    st.error(
                        "Agent 的品牌參數與管理員"
                        "指定的品牌不一致，已停止查詢。"
                    )
                    return

                observation = read_eight_brand_source.invoke(
                    {"brand": brand}
                )

                result = json.loads(observation)

                if not isinstance(result, dict):
                    st.error("工具回傳格式不正確。")
                    return

                if result.get("merchant") != brand:
                    st.error(
                        "工具回傳的商家與指定品牌不一致。"
                    )
                    return

                st.session_state["hw4_brand_result"] = {
                    "selected_brand": brand,
                    "result": result,
                }

                st.success(
                    f"Agent 已完成「{brand}」的來源查詢。"
                )

            except Exception as error:
                st.error(
                    f"查詢失敗："
                    f"{type(error).__name__}: {error}"
                )

    stored = st.session_state.get("hw4_brand_result")

    if not stored:
        return

    # 切換品牌後，不顯示上一個品牌的結果
    if stored.get("selected_brand") != brand:
        st.info("請按下按鈕查詢目前選擇的品牌。")
        return

    result = stored["result"]
    status = result.get("status")

    st.divider()

    st.write("**品牌：**", brand)
    st.write(
        "**來源處理狀態：**",
        status or "未知",
    )

    # 目前無法自動取得的七家品牌
    if status == "manual_verification_required":
        st.warning(
            "目前尚無可靠的自動擷取方式。"
            "請由管理員查看官方活動，"
            "確認內容、有效期間與條款。"
        )

        official_url = result.get("official_url")

        if official_url:
            st.link_button(
                "🔗 開啟官方來源人工核對",
                official_url,
            )

        st.info(
            "沒有產生優惠草稿，"
            "也沒有修改正式 SQLite。"
        )
        return

    if status == "source_unavailable":
        st.error(
            "官方來源讀取失敗。"
            "本次不會使用虛構優惠替代。"
        )
        return

    if status != "draft_ready":
        st.warning(
            "來源未回傳可預覽的優惠草稿。"
        )
        return

    draft = result.get("draft")

    if (
        not isinstance(draft, dict)
        or draft.get("merchant") != brand
        or not draft.get("title")
        or not draft.get("source_url")
    ):
        st.error(
            "優惠草稿缺少必要資料，停止處理。"
        )
        return

    # 已驗證可讀取的品牌，例如必勝客
    st.subheader("📋 官方優惠草稿")

    st.write("**商家：**", draft["merchant"])
    st.write("**優惠標題：**", draft["title"])

    st.write(
        "**優惠分類：**",
        draft.get("category") or "待確認",
    )

    st.write(
        "**適用通路：**",
        draft.get("channel") or "待確認",
    )

    st.text_area(
        "官方優惠內容",
        value=draft.get("description") or "",
        height=130,
        disabled=True,
        key="hw4_brand_draft_description",
    )

    st.write(
        "**優惠開始：**",
        draft.get("valid_from") or "待確認",
    )

    st.write(
        "**優惠結束：**",
        draft.get("valid_until") or "待確認",
    )

    st.write(
        "**來源：**",
        draft["source_url"],
    )

    st.warning(
        "此為未審核草稿。"
        "必須確認優惠日期、適用資格及完整條款，"
        "才能進入後續送審流程。"
    )

    st.caption(
        "狀態：not_saved｜尚未寫入正式 SQLite"
    )

    st.divider()

    render_pending_review_form(
        draft,
        900,
        {
            "source_url": draft["source_url"],
        },
    )

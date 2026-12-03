
"""CouponHub：AI 草稿的人工確認與 pending 送審表單。"""

import os
from datetime import date
from urllib.parse import urlparse

import streamlit as st

from src.database import get_categories
from src.pending_submission import submit_pending
from src.production_duplicate_check import find_production_candidates


SUPPORTED_BRANDS = {
    "麥當勞", "肯德基", "必勝客",
    "momo", "蝦皮", "PChome",
    "foodpanda", "Uber Eats",
}

# 預設禁止寫入正式資料庫
ALLOW_WRITE = (
    os.getenv("COUPONHUB_LOCAL_PENDING_WRITE") == "1"
)


def render_pending_review_form(item, index, source_data):
    """顯示人工確認表單，並保護正式送審流程。"""

    merchant = str(item.get("merchant") or "").strip()
    source_url = str(
        source_data.get("source_url") or ""
    ).strip()

    is_supported = merchant.casefold() in {
        name.casefold() for name in SUPPORTED_BRANDS
    }

    st.markdown("#### 📝 管理員人工確認")

    if not is_supported:
        st.warning(
            "此商家不在 CouponHub 八大品牌名單內。"
            "目前可測試欄位驗證，但不能送入正式優惠資料庫。"
        )

    try:
        categories = get_categories()
    except Exception as error:
        st.error(f"讀取分類失敗：{error}")
        return

    if not categories:
        st.error("目前沒有可用分類。")
        return

    with st.form(key=f"hw4_review_form_{index}"):

        st.text_input(
            "商家名稱",
            value=merchant,
            disabled=True,
        )

        title = st.text_input(
            "優惠標題（必填）",
            placeholder="請依官方活動內容填寫",
        )

        category = st.selectbox(
            "優惠分類",
            ["請選擇分類"] + categories,
        )

        channel = st.text_input(
            "適用通路（必填）",
            placeholder="例如：門市、官方網站、APP",
        )

        description = st.text_area(
            "優惠內容",
            value=str(item.get("description") or ""),
            height=140,
        )

        valid_from = st.text_input(
            "優惠開始日期",
            value=str(item.get("valid_from") or ""),
            help="格式：YYYY-MM-DD",
        )

        valid_until = st.text_input(
            "優惠結束日期",
            value=str(item.get("valid_until") or ""),
            help="格式：YYYY-MM-DD",
        )

        terms = st.text_area(
            "使用條款與適用資格（必填）",
            value=str(item.get("terms") or ""),
            placeholder="請填入已核對的官方優惠條款",
            height=100,
        )

        st.text_input(
            "原始資料來源（不可修改）",
            value=source_url,
            disabled=True,
        )

        source_checked = st.checkbox(
            "我已核對原始資料來源及優惠內容"
        )

        eligibility_checked = st.checkbox(
            "我已確認適用身分、通路及使用條款"
        )

        duplicate_checked = st.checkbox(
            "我已確認是否有重複優惠"
        )

        inspect_clicked = st.form_submit_button(
            "🔎 檢查送審資料（不寫入）"
        )

        submit_clicked = st.form_submit_button(
            "✅ 確認後儲存為 pending",
            disabled=not (
                is_supported and ALLOW_WRITE
            ),
        )

    if not (inspect_clicked or submit_clicked):
        return

    errors = []

    fields = {
        "優惠標題": title,
        "適用通路": channel,
        "優惠內容": description,
        "使用條款": terms,
    }

    for name, value in fields.items():
        if not value.strip():
            errors.append(f"{name}不得空白")

    if category == "請選擇分類":
        errors.append("必須選擇優惠分類")

    try:
        start = date.fromisoformat(valid_from)
        end = date.fromisoformat(valid_until)

        if start > end:
            errors.append("結束日期不能早於開始日期")

        if end < date.today():
            errors.append("優惠已經過期")

    except ValueError:
        errors.append("優惠日期格式錯誤")

    parsed = urlparse(source_url)

    if (
        parsed.scheme != "https"
        or not parsed.hostname
    ):
        errors.append("缺少有效的 HTTPS 資料來源")

    if not all([
        source_checked,
        eligibility_checked,
        duplicate_checked,
    ]):
        errors.append("尚未完成全部人工確認項目")

    if not is_supported:
        errors.append("目前只允許八大品牌進入正式送審流程")

    if errors:
        st.error("送審資料尚未符合要求：")

        for error in errors:
            st.write("•", error)

        return

    offer = {
        "merchant": merchant,
        "title": title.strip(),
        "category": category,
        "channel": channel.strip(),
        "description": description.strip(),
        "valid_from": valid_from,
        "valid_until": valid_until,
        "terms": terms.strip(),
        "source_url": source_url,
    }

    try:
        # 每次送審前重新查詢，不依賴舊查詢結果
        result = find_production_candidates(offer)

        if result["truncated"]:
            st.error(
                "重複候選超過查詢上限，"
                "暫時停止送審。"
            )
            return

        if result["candidates"]:
            st.warning(
                f"已有 {result['candidate_count']} 筆"
                "相同商家的候選優惠。"
                "必須先進一步完成語意查重，"
                "目前不允許直接送審。"
            )
            return

        if inspect_clicked:
            st.success(
                "欄位及人工確認檢查通過！"
                "尚未寫入正式 SQLite。"
            )

            st.info(
                "未找到名稱完全相同的商家優惠，"
                "不代表已排除所有重複。"
            )

        elif submit_clicked:
            if not ALLOW_WRITE:
                st.error("正式送審目前未開放。")
                return

            offer_id = submit_pending(
                offer,
                confirmed=True,
            )

            st.success(
                f"成功建立待審核優惠！ID：{offer_id}"
            )

            st.info(
                "狀態為 pending，"
                "尚未核准，不會顯示在前台。"
            )

    except Exception as error:
        st.error(
            f"送審處理失敗："
            f"{type(error).__name__}: {error}"
        )

    if not ALLOW_WRITE:
        st.caption(
            "安全模式：正式 SQLite 寫入功能目前關閉。"
        )

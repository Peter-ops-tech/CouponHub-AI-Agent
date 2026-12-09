
"""CouponHub：八大品牌批次蒐集結果管理介面。

讀取本機 JSON 待審核清單。
可從後台執行批次蒐集，但不寫入正式 SQLite。
"""

import json

import streamlit as st

from src.batch_brand_collector import (
    DRAFT_DIR,
    collect_brand_batch,
    save_batch,
)


STATUS_LABELS = {
    "draft_ready": "已取得草稿",
    "manual_verification_required": "需人工核對來源",
    "source_unavailable": "來源讀取失敗",
    "invalid_draft": "草稿資料不完整",
    "not_checked": "尚未檢查",
}


def load_latest_batch():
    """讀取最新的批次 JSON，不執行來源查詢。"""

    if not DRAFT_DIR.is_dir():
        return None, None

    files = sorted(
        DRAFT_DIR.glob("brand_batch_*.json"),
        reverse=True,
    )

    if not files:
        return None, None

    path = files[0]

    # 限制本機 JSON 大小
    if path.stat().st_size > 2_000_000:
        raise ValueError("批次 JSON 超過安全讀取上限。")

    with path.open("r", encoding="utf-8") as file:
        batch = json.load(file)

    if (
        not isinstance(batch, dict)
        or not isinstance(batch.get("records"), list)
    ):
        raise ValueError("批次 JSON 格式不正確。")

    return batch, path


def render_batch_review_panel():
    """顯示八大品牌批次蒐集與待審核清單。"""

    st.subheader("📦 八大品牌批次蒐集中心")

    st.caption(
        "一次執行八大品牌來源路由，"
        "彙整已取得草稿及需要人工核對的來源。"
    )

    if st.button(
        "🤖 執行八大品牌批次蒐集",
        key="hw4_collect_brand_batch",
        use_container_width=True,
    ):
        with st.spinner("正在執行品牌來源檢查..."):
            try:
                batch = collect_brand_batch()
                path = save_batch(batch)

                st.success(
                    "批次蒐集完成！"
                    f"取得 {batch['draft_count']} 筆草稿。"
                )

            except Exception as error:
                st.error(
                    "批次蒐集失敗："
                    f"{type(error).__name__}: {error}"
                )

    try:
        batch, path = load_latest_batch()

    except Exception as error:
        st.error(
            f"讀取待審核清單失敗：{error}"
        )
        return

    if batch is None:
        st.info(
            "目前還沒有批次清單，"
            "請先點選上方按鈕。"
        )
        return

    records = batch["records"]

    st.divider()
    st.markdown("#### 📊 最新批次結果")

    count_drafts = sum(
        isinstance(item.get("draft"), dict)
        for item in records
        if isinstance(item, dict)
    )

    count_manual = sum(
        item.get("status")
        == "manual_verification_required"
        for item in records
        if isinstance(item, dict)
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("檢查品牌數", len(records))
    col2.metric("已取得草稿", count_drafts)
    col3.metric("需人工核對", count_manual)

    st.caption(f"目前顯示檔案：{path.name}")

    # 品牌狀態總表
    summary = []

    for item in records:
        if not isinstance(item, dict):
            continue

        status = item.get("status", "")

        summary.append({
            "品牌": item.get("merchant", ""),
            "分類": item.get("category", ""),
            "來源狀態": STATUS_LABELS.get(
                status, status
            ),
            "查重狀態": item.get(
                "duplicate_check", "not_checked"
            ),
        })

    st.dataframe(
        summary,
        use_container_width=True,
        hide_index=True,
    )

    st.divider()
    st.markdown("#### 📋 待審核明細")

    for index, item in enumerate(records):
        if not isinstance(item, dict):
            continue

        brand = item.get("merchant", "未知商家")
        status = item.get("status", "")
        label = STATUS_LABELS.get(status, status)

        with st.expander(
            f"{brand}｜{label}",
            expanded=(status == "draft_ready"),
        ):
            st.write("**商家：**", brand)

            st.write(
                "**來源狀態：**",
                label,
            )

            draft = item.get("draft")

            if isinstance(draft, dict):
                st.write(
                    "**優惠標題：**",
                    draft.get("title") or "待確認",
                )

                st.text_area(
                    "來源優惠內容",
                    value=draft.get("description") or "",
                    height=110,
                    disabled=True,
                    key=f"hw4_batch_desc_{index}",
                )

                st.write(
                    "**開始日期：**",
                    draft.get("valid_from") or "待確認",
                )

                st.write(
                    "**結束日期：**",
                    draft.get("valid_until") or "待確認",
                )

                st.write(
                    "**使用條款：**",
                    draft.get("terms") or "待確認",
                )

                st.write(
                    "**正式資料庫查重：**",
                    item.get("duplicate_check"),
                )

                candidate_ids = item.get(
                    "candidate_ids"
                ) or []

                if candidate_ids:
                    st.warning(
                        "存在同商家候選 ID："
                        + ", ".join(map(str, candidate_ids))
                    )

            else:
                st.info(
                    "尚未取得可用優惠草稿，"
                    "不能自動新增優惠。"
                )

            st.write(
                "**來源網址：**",
                (
                    draft.get("source_url")
                    if isinstance(draft, dict)
                    else item.get("official_url")
                ) or "未提供",
            )

            issues = item.get("review_issues") or []

            if issues:
                st.warning(
                    "待確認事項：\n\n"
                    + "\n\n".join(
                        f"• {issue}" for issue in issues
                    )
                )

    st.divider()

    st.info(
        "安全模式：此頁僅執行批次來源檢查"
        "及顯示本機 JSON 草稿。"
        "不會將資料新增至正式 SQLite，"
        "也不會自動核准優惠。"
    )

import html

import streamlit as st

import portal_config
import portal_data
import portal_ui


# ==========================================
# 📅 ARABIC MONTH NAMES & BADGE STYLING
# ==========================================
_ARABIC_MONTHS = {
    "01": "يناير",
    "02": "فبراير",
    "03": "مارس",
    "04": "أبريل",
    "05": "مايو",
    "06": "يونيو",
    "07": "يوليو",
    "08": "أغسطس",
    "09": "سبتمبر",
    "10": "أكتوبر",
    "11": "نوفمبر",
    "12": "ديسمبر",
}


def _inject_schedule_css():
    """Inject mobile-friendly RTL card styles compatible with light & dark modes."""
    st.markdown(
        """
<style>
    .sched-summary-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 8px;
        margin: 8px 0 14px 0;
        direction: rtl;
    }
    .sched-stat-box {
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 10px;
        padding: 10px 8px;
        text-align: center;
    }
    .sched-stat-num {
        font-size: 20px;
        font-weight: 800;
        color: var(--text-color);
        line-height: 1.2;
    }
    .sched-stat-lbl {
        font-size: 12px;
        font-weight: 700;
        color: var(--text-color);
        opacity: 0.78;
        margin-top: 3px;
    }
    .sched-month-hdr {
        margin: 18px 0 10px 0;
        padding: 7px 12px;
        border-radius: 8px;
        background: rgba(37, 99, 235, 0.12);
        border-right: 4px solid #2563eb;
        font-size: 15px;
        font-weight: 800;
        color: var(--text-color);
        direction: rtl;
        text-align: right;
    }
    .sched-card {
        background: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-right: 5px solid #059669;
        border-radius: 11px;
        padding: 11px 13px;
        margin-bottom: 10px;
        direction: rtl;
        text-align: right;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.05);
    }
    .sched-card.is-next {
        border: 2px solid #16a34a;
        border-right: 6px solid #16a34a;
        box-shadow: 0 3px 10px rgba(22, 163, 74, 0.18);
    }
    .sched-card.is-past {
        opacity: 0.72;
    }
    .sched-card-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 6px;
        margin-bottom: 6px;
    }
    .sched-badges {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 5px;
    }
    .sched-pill {
        display: inline-block;
        font-size: 11.5px;
        font-weight: 800;
        padding: 2px 9px;
        border-radius: 999px;
        line-height: 1.5;
    }
    .sched-date-txt {
        font-size: 12.5px;
        font-weight: 800;
        color: var(--text-color);
        opacity: 0.9;
    }
    .sched-title {
        font-size: 15.5px;
        font-weight: 800;
        color: var(--text-color);
        margin-bottom: 5px;
        line-height: 1.4;
    }
    .sched-reading {
        font-size: 13.5px;
        font-weight: 600;
        color: var(--text-color);
        background: rgba(128, 128, 128, 0.10);
        border: 1px solid rgba(128, 128, 128, 0.18);
        border-radius: 8px;
        padding: 6px 10px;
        margin-bottom: 6px;
        line-height: 1.55;
    }
    .sched-meta {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 700;
        color: var(--text-color);
        opacity: 0.85;
    }
    @media (max-width: 560px) {
        .sched-summary-grid {
            grid-template-columns: repeat(2, 1fr);
        }
    }
</style>
""",
        unsafe_allow_html=True,
    )


def _get_card_palette(rec):
    """Return (border_color, day_bg, day_fg, badge_bg, badge_fg) with strong light/dark contrast."""
    is_cancelled = bool(rec.get("Is_Cancelled", False))
    is_special = bool(rec.get("Is_Special", False))
    day_name = rec.get("Meeting_Day", "الأربعاء")
    s_type = str(rec.get("Session_Type", "")).strip()

    if is_cancelled:
        return "#dc2626", "#fee2e2", "#991b1b", "#fee2e2", "#991b1b"

    if day_name == "الأحد":
        day_bg, day_fg = "#dbeafe", "#1e40af"
        if s_type.upper() == "CRUCIBLE":
            return "#ea580c", day_bg, day_fg, "#ffedd5", "#9a3412"
        if s_type.upper() == "BUSINESS":
            return "#7c3aed", day_bg, day_fg, "#ede9fe", "#5b21b6"
        if s_type.upper() == "GULF_DAY":
            return "#d97706", day_bg, day_fg, "#fef3c7", "#92400e"
        return "#2563eb", day_bg, day_fg, "#e0e7ff", "#3730a3"

    # Wednesday
    day_bg, day_fg = "#d1fae5", "#065f46"
    if is_special:
        return "#d97706", day_bg, day_fg, "#fef3c7", "#92400e"
    if s_type == portal_config.WEDNESDAY_TYPE_WHITE_BOOK:
        return "#0284c7", day_bg, day_fg, "#e0f2fe", "#075985"
    if s_type == portal_config.WEDNESDAY_TYPE_BIG_BOOK:
        return "#059669", day_bg, day_fg, "#dcfce7", "#166534"
    return "#059669", day_bg, day_fg, "#d1fae5", "#065f46"


def _build_card_html(rec, next_date_iso, next_day_name, today_iso):
    """Build a single privacy-safe, HTML-escaped RTL schedule card."""
    date_iso = str(rec.get("Date", "")).strip()
    day_name = str(rec.get("Meeting_Day", "")).strip()
    hijri_date = str(rec.get("Hijri_Date", "")).strip()
    holiday_note = str(rec.get("Holiday_Note", "")).strip()
    session_badge = str(rec.get("Session_Badge", "")).strip()
    display_title = str(rec.get("Display_Title", "")).strip()
    reading_details = str(rec.get("Reading_Details", "")).strip()
    duration = str(rec.get("Duration", "")).strip()
    start_time = str(rec.get("Start_Time_Baghdad", "")).strip()
    open_time = str(rec.get("Open_Time_Baghdad", "")).strip()
    is_special = bool(rec.get("Is_Special", False))
    is_cancelled = bool(rec.get("Is_Cancelled", False))

    is_next = (date_iso == next_date_iso) and (day_name == next_day_name)
    is_past = bool(today_iso) and (date_iso < today_iso)

    border_color, day_bg, day_fg, badge_bg, badge_fg = _get_card_palette(rec)

    extra_cls = ""
    if is_next:
        extra_cls += " is-next"
    elif is_past:
        extra_cls += " is-past"

    day_pill_label = "🔒 الأحد (مغلق)" if day_name == "الأحد" else "📖 الأربعاء (مفتوح)"
    pills = [
        f'<span class="sched-pill" style="background:{day_bg}; color:{day_fg};">{html.escape(day_pill_label)}</span>'
    ]

    if is_next:
        pills.append(
            '<span class="sched-pill" style="background:#16a34a; color:#ffffff;">⭐ الاجتماع القادم</span>'
        )

    if session_badge and (is_special or is_cancelled or session_badge != display_title):
        pills.append(
            f'<span class="sched-pill" style="background:{badge_bg}; color:{badge_fg};">{html.escape(session_badge)}</span>'
        )

    if holiday_note:
        pills.append(
            f'<span class="sched-pill" style="background:#ecfdf5; color:#065f46; border:1px solid #a7f3d0;">🌙 {html.escape(holiday_note)}</span>'
        )

    reading_html = (
        f'<div class="sched-reading">📚 {html.escape(reading_details)}</div>'
        if reading_details
        else ""
    )

    meta_items = []
    if hijri_date:
        meta_items.append(f"<span>🌙 {html.escape(hijri_date)}</span>")
    if start_time:
        time_label = f"🕒 {html.escape(start_time)} بغداد/الرياض"
        if open_time:
            time_label += f" (الفتح {html.escape(open_time)})"
        meta_items.append(f"<span>{time_label}</span>")
    if duration:
        meta_items.append(f"<span>⏱️ {html.escape(duration)}</span>")

    border_style = "" if is_next else f' style="border-right-color: {border_color};"'
    return (
        f'<div class="sched-card{extra_cls}"{border_style}>'
        f'<div class="sched-card-top">'
        f'<div class="sched-badges">{"".join(pills)}</div>'
        f'<div class="sched-date-txt">📅 {html.escape(date_iso)}</div>'
        f"</div>"
        f'<div class="sched-title">{html.escape(display_title)}</div>'
        f"{reading_html}"
        f'<div class="sched-meta">{"".join(meta_items)}</div>'
        f"</div>"
    )


def _format_month_heading(ym_key):
    """Convert 'YYYY-MM' into '📅 يناير 2027'."""
    parts = str(ym_key).split("-")
    if len(parts) == 2:
        year_str, month_str = parts
        return f"📅 {_ARABIC_MONTHS.get(month_str, month_str)} {year_str}"
    return f"📅 {ym_key}"


def _filter_records(records, day_filter, scope_filter, month_filter, specials_only, search_query, today_iso):
    """Apply member-selected filters cleanly to the combined schedule list."""
    filtered = []
    q_norm = str(search_query or "").strip().lower()

    for rec in records:
        if day_filter == "الأربعاء فقط" and rec.get("Meeting_Day") != "الأربعاء":
            continue
        if day_filter == "الأحد فقط" and rec.get("Meeting_Day") != "الأحد":
            continue

        if scope_filter == "القادم فقط (من اليوم)" and today_iso:
            if rec.get("Date", "") < today_iso:
                continue

        if month_filter != "جميع الأشهر":
            if not rec.get("Date", "").startswith(month_filter):
                continue

        if specials_only:
            if not (rec.get("Is_Special") or rec.get("Is_Cancelled") or rec.get("Holiday_Note")):
                continue

        if q_norm:
            haystack = " ".join(
                [
                    str(rec.get("Date", "")),
                    str(rec.get("Hijri_Date", "")),
                    str(rec.get("Holiday_Note", "")),
                    str(rec.get("Display_Title", "")),
                    str(rec.get("Reading_Details", "")),
                    str(rec.get("Session_Badge", "")),
                ]
            ).lower()
            if q_norm not in haystack:
                continue

        filtered.append(rec)

    return filtered


# ==========================================
# 📅 MEMBER-FACING 2027 SCHEDULE VIEW (READ-ONLY)
# ==========================================
def render(meetings_data, time_state):
    """
    Render the strictly read-only, privacy-safe 2027 Full Meeting Schedule view
    combining Wednesday Open and Sunday Closed schedules.
    """
    target_year = getattr(portal_config, "SCHEDULE_VIEW_TARGET_YEAR", 2027)
    today_iso = str(time_state.get("today_date_str", "")).strip()

    _inject_schedule_css()

    st.markdown(f"### 📅 جدول اجتماعات زمالة الخليج لعام {target_year}")
    st.caption(
        "عرض للقراءة فقط لمواعيد ومواضيع اجتماعي الأربعاء (المفتوح) والأحد (المغلق) بالتقويمين الميلادي والهجري — المواعيد المرجعية بتوقيت بغداد والرياض."
    )

    # 1. Prominent highlight of the very next upcoming meeting at the top
    upcoming_details = portal_data.get_upcoming_meeting_details(meetings_data, time_state)
    portal_ui.render_upcoming_meeting_card(upcoming_details)

    next_date_iso = str(upcoming_details.get("date_iso", "")).strip()
    next_day_name = str(upcoming_details.get("day_name", "")).strip()

    # 2. Load unified 2027 schedule (Wednesday + Sunday) with isolated error handling
    combined_res = portal_data.get_combined_schedule_records(meetings_data, year=target_year)
    all_records = combined_res.get("records", [])
    warnings = combined_res.get("warnings", [])

    for warn in warnings:
        st.warning(f"⚠️ {warn}")

    if not all_records:
        st.info(f"لا توجد بيانات متاحة حالياً في جدول عام {target_year}. يُرجى المحاولة لاحقاً.")
        return

    # 3. Clean Member Filter Controls
    col_day, col_scope = st.columns([3, 2])
    with col_day:
        day_filter = st.radio(
            "تصفية حسب الاجتماع:",
            options=["الكل (الأربعاء + الأحد)", "الأربعاء فقط", "الأحد فقط"],
            horizontal=True,
            key="sched_view_day_filter",
        )
    with col_scope:
        scope_filter = st.radio(
            "نطاق العرض:",
            options=["القادم فقط (من اليوم)", f"كامل عام {target_year}"],
            horizontal=True,
            key="sched_view_scope_filter",
        )

    available_months = sorted({r["Date"][:7] for r in all_records if len(r.get("Date", "")) >= 7})
    month_options = ["جميع الأشهر"] + available_months

    col_month, col_search, col_special = st.columns([2, 2, 2])
    with col_month:
        month_filter = st.selectbox(
            "الشهر:",
            options=month_options,
            format_func=lambda m: m if m == "جميع الأشهر" else _format_month_heading(m).replace("📅 ", ""),
            key="sched_view_month_filter",
        )
    with col_search:
        search_query = st.text_input(
            "بحث سريع في المواضيع أو القراءات:",
            placeholder="مثال: بوتقة، ورشة، رمضان، الخطوة...",
            key="sched_view_search_query",
        )
    with col_special:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        specials_only = st.checkbox(
            "⭐ الجلسات الخاصة والمناسبات فقط",
            value=False,
            key="sched_view_specials_only",
        )

    filtered = _filter_records(
        all_records,
        day_filter=day_filter,
        scope_filter=scope_filter,
        month_filter=month_filter,
        specials_only=specials_only,
        search_query=search_query,
        today_iso=today_iso,
    )

    # 4. Compact privacy-safe summary metrics
    total_cnt = len(filtered)
    wed_cnt = sum(1 for r in filtered if r.get("Meeting_Day") == "الأربعاء")
    sun_cnt = sum(1 for r in filtered if r.get("Meeting_Day") == "الأحد")
    special_cnt = sum(
        1 for r in filtered if (r.get("Is_Special") or r.get("Is_Cancelled") or r.get("Holiday_Note"))
    )

    st.markdown(
        f"""
        <div class="sched-summary-grid">
            <div class="sched-stat-box">
                <div class="sched-stat-num">{total_cnt}</div>
                <div class="sched-stat-lbl">إجمالي الجلسات المعروضة</div>
            </div>
            <div class="sched-stat-box">
                <div class="sched-stat-num">{wed_cnt}</div>
                <div class="sched-stat-lbl">📖 الأربعاء (المفتوح)</div>
            </div>
            <div class="sched-stat-box">
                <div class="sched-stat-num">{sun_cnt}</div>
                <div class="sched-stat-lbl">🔒 الأحد (المغلق)</div>
            </div>
            <div class="sched-stat-box">
                <div class="sched-stat-num">{special_cnt}</div>
                <div class="sched-stat-lbl">⭐ جلسات خاصة ومناسبات</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not filtered:
        st.info("لا توجد اجتماعات مطابقة لخيارات التصفية الحالية. جرّب توسيع نطاق العرض أو مسح البحث.")
        return

    # 5. Render mobile-friendly RTL cards grouped cleanly by month
    grouped_blocks = []
    current_month = None
    for rec in filtered:
        ym = rec.get("Date", "")[:7]
        if ym != current_month:
            current_month = ym
            grouped_blocks.append(f'<div class="sched-month-hdr">{html.escape(_format_month_heading(ym))}</div>')
        grouped_blocks.append(_build_card_html(rec, next_date_iso, next_day_name, today_iso))

    st.markdown("\n".join(grouped_blocks), unsafe_allow_html=True)

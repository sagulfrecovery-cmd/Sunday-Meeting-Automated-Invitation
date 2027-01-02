import html
import json

import streamlit as st
import streamlit.components.v1 as components

import portal_config


# ==========================================
# 🛡️ GLOBAL RTL CSS & VISUAL THEME
# ==========================================
def apply_rtl_styles():
    """Inject full RTL styling, dark/light-mode compatibility, and button/expander themes."""
    st.markdown(
        """
<style>
    /* ضبط الاتجاه من اليمين لليسار لكامل الصفحة والنوافذ المنبثقة */
    html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"], div[role="dialog"] {
        direction: rtl !important;
        text-align: right !important;
        -webkit-touch-callout: none !important;
        -webkit-user-select: none !important;
        user-select: none !important;
    }

    div[role="dialog"] header, div[role="dialog"] h2, div[role="dialog"] h3 {
        direction: rtl !important;
        text-align: right !important;
    }

    input, textarea {
        -webkit-touch-callout: default !important;
        -webkit-user-select: auto !important;
        user-select: auto !important;
    }

    /* تقليل الفراغ العلوي الزائد في Streamlit */
    .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 2rem !important;
    }

    /* تنسيق التبويبات RTL متوافق مع الوضع الليلي والنهاري */
    div[data-testid="stTabs"] [data-baseweb="tab-list"] {
        direction: rtl !important;
        justify-content: flex-start !important;
        gap: 6px !important;
        border-bottom: 2px solid rgba(128, 128, 128, 0.25) !important;
    }
    div[data-testid="stTabs"] button {
        font-size: 14.5px !important;
        font-weight: 800 !important;
        padding: 10px 12px !important;
        color: var(--text-color) !important;
        opacity: 0.72 !important;
        border-radius: 8px 8px 0 0 !important;
        transition: 0.2s !important;
    }
    div[data-testid="stTabs"] button[aria-selected="true"] {
        color: var(--text-color) !important;
        opacity: 1 !important;
        border-bottom: 3px solid #2563eb !important;
        background-color: var(--secondary-background-color) !important;
    }

    /* محاذاة مربعات الاختيار (Checkbox) بعرض كامل وتباين واضح في كل الأوضاع */
    div[data-testid="stCheckbox"] {
        width: 100% !important;
    }
    div[data-testid="stCheckbox"] label {
        display: flex !important;
        flex-direction: row !important;
        align-items: flex-start !important;
        gap: 10px !important;
        width: 100% !important;
        box-sizing: border-box !important;
        direction: rtl !important;
        text-align: right !important;
        background-color: var(--secondary-background-color) !important;
        color: var(--text-color) !important;
        padding: 12px 14px !important;
        border-radius: 8px !important;
        border: 1px solid rgba(128, 128, 128, 0.35) !important;
    }
    div[data-testid="stCheckbox"] label p {
        color: var(--text-color) !important;
        font-size: 14.5px !important;
        line-height: 1.6 !important;
        margin: 0 !important;
    }

    /* محاذاة حقول الإدخال */
    div[data-testid="stTextInput"] label {
        direction: rtl !important;
        text-align: right !important;
        width: 100% !important;
        font-weight: 700 !important;
    }
    div[data-testid="stTextInput"] input {
        direction: ltr !important;
        text-align: right !important;
        font-size: 16px !important;
        padding: 10px 12px !important;
    }

    /* محاذاة التنبيهات والقوائم المطوية */
    div[data-testid="stAlert"], div[data-testid="stExpander"] summary {
        direction: rtl !important;
        text-align: right !important;
    }

    /* تلوين مستطيل حذف الحساب فقط باللون الأحمر البارز */
    div[data-testid="stElementContainer"]:has(.delete-zone-marker) + div[data-testid="stElementContainer"] div[data-testid="stExpander"],
    div.element-container:has(.delete-zone-marker) + div.element-container div[data-testid="stExpander"],
    div[data-testid="stExpander"]:has(.delete-zone-inside) {
        border: 1.5px solid #dc2626 !important;
        border-radius: 10px !important;
        background-color: rgba(220, 38, 38, 0.06) !important;
        overflow: hidden !important;
    }
    div[data-testid="stElementContainer"]:has(.delete-zone-marker) + div[data-testid="stElementContainer"] div[data-testid="stExpander"] summary,
    div.element-container:has(.delete-zone-marker) + div.element-container div[data-testid="stExpander"] summary,
    div[data-testid="stExpander"]:has(.delete-zone-inside) summary {
        background-color: rgba(220, 38, 38, 0.14) !important;
        color: #dc2626 !important;
        font-weight: 800 !important;
    }
    div[data-testid="stElementContainer"]:has(.delete-zone-marker) + div[data-testid="stElementContainer"] div[data-testid="stExpander"] summary p,
    div.element-container:has(.delete-zone-marker) + div.element-container div[data-testid="stExpander"] summary p,
    div[data-testid="stExpander"]:has(.delete-zone-inside) summary p {
        color: #dc2626 !important;
        font-weight: 800 !important;
        font-size: 15px !important;
    }
    div[data-testid="stElementContainer"]:has(.delete-zone-marker) + div[data-testid="stElementContainer"] div[data-testid="stExpander"] summary svg,
    div.element-container:has(.delete-zone-marker) + div.element-container div[data-testid="stExpander"] summary svg,
    div[data-testid="stExpander"]:has(.delete-zone-inside) summary svg {
        fill: #dc2626 !important;
        color: #dc2626 !important;
    }

    /* الأزرار الرئيسية */
    .stButton button[kind="primary"], .stLinkButton a {
        background-color: #16a34a !important;
        color: white !important;
        font-size: 17px !important;
        font-weight: bold !important;
        padding: 11px 22px !important;
        border-radius: 8px !important;
        text-align: center !important;
        text-decoration: none !important;
        width: 100% !important;
        display: block !important;
        box-shadow: 0 3px 6px rgba(0,0,0,0.1) !important;
        transition: 0.2s !important;
        border: none !important;
    }
    .stButton button[kind="primary"]:hover, .stLinkButton a:hover {
        background-color: #15803d !important;
        transform: translateY(-1px) !important;
    }

    /* زر الحذف */
    .stButton button[kind="secondary"] {
        background-color: #dc2626 !important;
        color: white !important;
        font-size: 16px !important;
        font-weight: bold !important;
        padding: 10px 22px !important;
        border-radius: 8px !important;
        width: 100% !important;
        border: none !important;
        box-shadow: 0 3px 6px rgba(0,0,0,0.1) !important;
        transition: 0.2s !important;
    }
    .stButton button[kind="secondary"]:hover {
        background-color: #b91c1c !important;
    }
</style>
""",
        unsafe_allow_html=True,
    )


def render_test_mode_banner():
    """Display an unmistakable top warning banner whenever Streamlit test_mode is enabled."""
    st.markdown(
        """
        <div style="background-color: #dc2626; color: #ffffff; padding: 10px 14px; border-radius: 8px;
                    text-align: center; font-weight: 800; font-size: 14.5px; margin-bottom: 12px;
                    border: 2px solid #991b1b; box-shadow: 0 2px 8px rgba(220,38,38,0.35);">
            🧪 وضع الاختبار مُفعّل حالياً (TEST MODE ACTIVE) — القاعة مفتوحة للتجربة فقط؛ لا تنسَ إيقاف test_mode من Secrets بعد الانتهاء!
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==========================================
# 🔔 REGISTRATION CONFIRMATION MODAL POPUP
# ==========================================
@st.dialog("✅ تم تسجيلك بنجاح — يرجى القراءة والتأكيد")
def show_registration_popup(popup_data):
    """نافذة منبثقة تعرض الموعد الثابت بتوقيت بغداد والرياض وطريقة الدخول وتتطلب التأكيد"""
    popup_html = f"""
<div style="direction: rtl; text-align: right; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Cairo', sans-serif; color: #0f172a;">
<div style="background: #f0fdf4; border: 1px solid #86efac; border-right: 4px solid #16a34a; border-radius: 8px; padding: 10px 12px; margin-bottom: 10px; font-size: 13.5px; color: #14532d; line-height: 1.6;">
🎉 تم حفظ بريدك <span style="direction: ltr; display: inline-block; background: #dcfce7; padding: 1px 6px; border-radius: 4px; font-weight: 700; color: #166534;">{popup_data['email']}</span> في قائمة <b>{popup_data['meetingTitle']}</b>.<br>
📩 <b>ملاحظة:</b> ستصلك رسالة دعوة عبر الإيميل قبل موعد الجلسة القادمة (يُرجى تفقد البريد الوارد أو الرسائل غير المرغوب فيها Spam).
</div>
<div style="background: #eff6ff; border: 1px solid #93c5fd; border-right: 4px solid #2563eb; border-radius: 8px; padding: 10px 12px; margin-bottom: 10px;">
<div style="font-size: 14.5px; font-weight: 800; color: #1e3a8a; margin-bottom: 5px;">📅 موعد الاجتماع (كل يوم {popup_data['dayName']} — القادم: {popup_data['nextDate']})</div>
<div style="font-size: 13.5px; color: #1e40af; font-weight: 700; line-height: 1.6;">
🕒 {popup_data['refTimeText']} بتوقيت <b>بغداد والرياض</b>.<br>
⚠️ تُغلق قاعة الاجتماع تماماً بعد <b>{portal_config.ROOM_LOCK_MINUTES} دقيقة</b> من بداية الجلسة.
</div>
<div style="font-size: 12.5px; color: #334155; margin-top: 6px; border-top: 1px dashed #93c5fd; padding-top: 6px; line-height: 1.5;">
🌍 <b>للمقيمين خارج توقيت بغداد والرياض:</b> يُرجى معرفة الموعد المقابل لمدينتك بنفسك من خلال قائمة <b>«التوقيت الحالي ومواعيد الاجتماعات حسب المدينة»</b> في أعلى البوابة.
</div>
</div>
<div style="background: #f8fafc; border: 1px solid #cbd5e1; border-right: 4px solid #0f172a; border-radius: 8px; padding: 10px 12px; margin-bottom: 12px;">
<div style="font-size: 14.5px; font-weight: 800; color: #0f172a; margin-bottom: 6px;">🚪 كيف تدخل للاجتماع؟</div>
<ol style="margin: 0; padding-right: 18px; font-size: 13px; color: #334155; line-height: 1.65;">
<li style="margin-bottom: 4px;">عند حلول وقت الفتح، افتح رابط البوابة (من الإيميل أو احفظه في متصفحك).</li>
<li style="margin-bottom: 4px;">اختر التبويب الأول <b>«🚪 دخول الاجتماع»</b> وأدخل بريدك الإلكتروني المسجل.</li>
<li style="margin-bottom: 4px;">ضع علامة (✓) على <b>عهد التعافي</b> واضغط زر الدخول لينقلك مباشرة لقاعة <b>Zoom</b>.</li>
<li><b>تنويه لمستخدمي الموبايل فقط:</b> إذا فتحت البوابة من داخل تطبيق الإيميل على <b>الموبايل</b> ولم يفتح (Zoom)، اضغط على النقاط الثلاث <b>(⋮)</b> بالأعلى واختر <b>«فتح في المتصفح»</b> واستخدم <b>متصفح جوجل كروم (Chrome) حصراً</b>.</li>
</ol>
</div>
</div>
"""
    st.markdown(popup_html, unsafe_allow_html=True)

    if st.button(
        "✅ نعم، قرأت التعليمات وفهمت موعد وطريقة الدخول",
        type="primary",
        use_container_width=True,
        key="ack_reg_popup_btn",
    ):
        st.session_state.pop("reg_popup_data", None)
        st.rerun()


# ==========================================
# 📌 UPCOMING MEETING TOPIC, DATE & TIME CARD
# ==========================================
def render_upcoming_meeting_card(upcoming_details):
    """
    Compact, mobile-friendly RTL card showing the next upcoming meeting's
    day/name, topic/title, reading details, Gregorian + Hijri dates, holiday note,
    and reference (Baghdad/Riyadh) + local browser timezone start time.
    Gracefully handles missing/fallback data and never raises exceptions.
    """
    if not upcoming_details or not isinstance(upcoming_details, dict):
        return

    try:
        day_name = str(upcoming_details.get("day_name", "")).strip() or "الأربعاء"
        meeting_title = str(upcoming_details.get("meeting_title", "")).strip() or f"اجتماع {day_name}"
        date_iso = str(upcoming_details.get("date_iso", "")).strip()
        hijri_date = str(upcoming_details.get("hijri_date", "")).strip()
        holiday_note = str(upcoming_details.get("holiday_note", "")).strip()
        session_badge = str(upcoming_details.get("session_badge", "")).strip()
        display_title = str(upcoming_details.get("display_title", "")).strip() or meeting_title
        reading_details = str(upcoming_details.get("reading_details", "")).strip()
        duration = str(upcoming_details.get("duration", "")).strip()
        is_special = bool(upcoming_details.get("is_special", False))
        is_cancelled = bool(upcoming_details.get("is_cancelled", False))
        is_fallback = bool(upcoming_details.get("is_fallback", False))

        sched_meta = portal_config.MEETING_SCHEDULES.get(
            day_name, portal_config.MEETING_SCHEDULES["الأربعاء"]
        )
        start_dt = upcoming_details.get("start_dt")
        open_dt = upcoming_details.get("open_dt")

        ref_start_str = portal_config.format_arabic_12h(*sched_meta["start"])
        ref_open_str = portal_config.format_arabic_12h(*sched_meta["open"])
        start_ms = int(start_dt.timestamp() * 1000) if start_dt is not None else 0
        open_ms = int(open_dt.timestamp() * 1000) if open_dt is not None else 0

        # Theme accent selection (high-contrast self-contained card, works in both light & dark modes)
        if is_cancelled:
            accent_color = "#dc2626"
            pill_bg = "#fee2e2"
            pill_fg = "#991b1b"
            day_icon = "🚫"
        elif is_special:
            accent_color = "#d97706"
            pill_bg = "#fef3c7"
            pill_fg = "#92400e"
            day_icon = "🔥" if day_name == "الأحد" else "🛠️"
        elif day_name == "الأحد":
            accent_color = "#2563eb"
            pill_bg = "#dbeafe"
            pill_fg = "#1e40af"
            day_icon = "🔒"
        else:
            accent_color = "#059669"
            pill_bg = "#d1fae5"
            pill_fg = "#065f46"
            day_icon = "📖"

        # Escape all user/sheet-provided text for safe HTML injection
        esc_meeting_title = html.escape(meeting_title)
        esc_display_title = html.escape(display_title)
        esc_reading = html.escape(reading_details)
        esc_date_iso = html.escape(date_iso)
        esc_hijri = html.escape(hijri_date)
        esc_holiday = html.escape(holiday_note)
        esc_duration = html.escape(duration)
        esc_badge = html.escape(session_badge)

        show_special_badge = bool(session_badge) and (
            is_special or is_cancelled or (session_badge != display_title and session_badge != meeting_title)
        )
        special_badge_html = (
            f'<span class="type-pill">{esc_badge}</span>'
            if show_special_badge
            else ""
        )

        if esc_reading:
            reading_html = f'<div class="topic-reading">📚 {esc_reading}</div>'
        elif is_fallback:
            reading_html = '<div class="topic-reading muted">سيتم عرض تفاصيل موضوع الجلسة فور توفر جدول هذا الأسبوع.</div>'
        else:
            reading_html = ""

        holiday_html = (
            f'<span class="holiday-pill">🌙 {esc_holiday}</span>'
            if esc_holiday
            else ""
        )

        hijri_part = f'<span class="meta-sep">•</span><span>🌙 {esc_hijri}</span>' if esc_hijri else ""
        duration_part = f'<span class="meta-sep">•</span><span>⏱️ {esc_duration}</span>' if esc_duration else ""

        payload = {
            "startMs": start_ms,
            "openMs": open_ms,
            "cityMap": portal_config.ARABIC_CITY_NAMES,
        }
        payload_json = json.dumps(payload, ensure_ascii=False)

        # Dynamic compact height to prevent vertical clipping on mobile while avoiding empty gaps
        card_height = 148
        if esc_reading:
            card_height += 32 if len(reading_details) <= 68 else 52
        elif is_fallback:
            card_height += 26
        if esc_holiday:
            card_height += 28

        html_code = f"""
        <!DOCTYPE html>
        <html lang="ar" dir="rtl">
        <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Cairo", sans-serif; }}
            html, body {{ margin: 0; padding: 2px 0; background: transparent; direction: rtl; overflow: hidden; }}
            .upcoming-card {{
                background: #f8fafc;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-right: 5px solid {accent_color};
                border-radius: 12px;
                padding: 12px 14px;
                box-shadow: 0 3px 10px rgba(15, 23, 42, 0.08);
                display: flex;
                flex-direction: column;
                gap: 7px;
            }}
            .card-top {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                flex-wrap: wrap;
                gap: 6px;
            }}
            .meeting-label {{
                font-size: 12.5px;
                font-weight: 800;
                color: {accent_color};
                display: inline-flex;
                align-items: center;
                gap: 5px;
            }}
            .type-pill {{
                font-size: 11.5px;
                font-weight: 800;
                background: {pill_bg};
                color: {pill_fg};
                padding: 3px 9px;
                border-radius: 999px;
                border: 1px solid rgba(15, 23, 42, 0.08);
            }}
            .topic-title {{
                font-size: 16.5px;
                font-weight: 800;
                color: #0f172a;
                line-height: 1.4;
            }}
            .topic-reading {{
                font-size: 13.5px;
                font-weight: 600;
                color: #334155;
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 8px;
                padding: 7px 10px;
                line-height: 1.5;
            }}
            .topic-reading.muted {{
                color: #64748b;
                font-weight: 500;
                font-size: 12.5px;
            }}
            .meta-row {{
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                gap: 6px;
                font-size: 12.5px;
                font-weight: 700;
                color: #1e293b;
            }}
            .meta-sep {{
                color: #94a3b8;
                font-weight: 400;
            }}
            .time-row {{
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                gap: 6px;
                font-size: 12.5px;
                color: #334155;
                padding-top: 6px;
                border-top: 1px dashed #cbd5e1;
                line-height: 1.5;
            }}
            .local-time-pill {{
                background: #e0f2fe;
                color: #075985;
                font-weight: 800;
                padding: 2px 8px;
                border-radius: 6px;
                font-size: 12px;
                display: none;
            }}
            .holiday-row {{
                display: flex;
                flex-wrap: wrap;
                gap: 6px;
            }}
            .holiday-pill {{
                font-size: 12px;
                font-weight: 800;
                background: #ecfdf5;
                color: #065f46;
                border: 1px solid #a7f3d0;
                padding: 3px 9px;
                border-radius: 999px;
            }}
        </style>
        </head>
        <body>
            <div class="upcoming-card">
                <div class="card-top">
                    <div class="meeting-label">{day_icon} الاجتماع القادم: {esc_meeting_title}</div>
                    {special_badge_html}
                </div>
                <div class="topic-title">{esc_display_title}</div>
                {reading_html}
                <div class="meta-row">
                    <span>📅 {esc_date_iso}</span>
                    {hijri_part}
                    {duration_part}
                </div>
                {f'<div class="holiday-row">{holiday_html}</div>' if holiday_html else ''}
                <div class="time-row">
                    <span>🕒 يبدأ <b>{ref_start_str}</b> بتوقيت بغداد والرياض (تفتح القاعة {ref_open_str})</span>
                    <span id="local-start-pill" class="local-time-pill"></span>
                </div>
            </div>
            <script>
                const DATA = {payload_json};
                try {{
                    if (DATA.startMs > 0) {{
                        const userTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Baghdad";
                        const cityLabel = DATA.cityMap[userTz] || userTz;
                        const d = new Date(DATA.startMs);
                        const parts = new Intl.DateTimeFormat('en-US', {{
                            timeZone: userTz,
                            hour12: false,
                            hour: '2-digit',
                            minute: '2-digit'
                        }}).formatToParts(d);
                        let h = 0, m = "00";
                        for (const p of parts) {{
                            if (p.type === 'hour') h = parseInt(p.value, 10);
                            if (p.type === 'minute') m = p.value;
                        }}
                        if (h === 24) h = 0;
                        const period = h >= 12 ? "مساءً" : "صباحاً";
                        let h12 = h % 12;
                        if (h12 === 0) h12 = 12;
                        const localStartStr = h12 + ":" + m + " " + period;
                        const pill = document.getElementById("local-start-pill");
                        if (pill) {{
                            pill.textContent = "🌍 توقيتك (" + cityLabel + "): " + localStartStr;
                            pill.style.display = "inline-block";
                        }}
                    }}
                }} catch (e) {{}}
            </script>
        </body>
        </html>
        """
        components.html(html_code, height=card_height, scrolling=False)
    except Exception:
        return


# ==========================================
# 🕒 COMPACT HERO CLOCK CARD & WORLD CLOCKS
# ==========================================
def render_compact_hero_card(
    sun_open_dt,
    sun_close_dt,
    wed_open_dt,
    wed_close_dt,
    next_meeting_label,
    next_meeting_dt,
    gate_status,
):
    """بطاقة حالة مدمجة تعرض توقيت العضو المحلي والعدّاد التنازلي بوضوح دون حجب التبويبات"""
    payload = {
        "sunOpenMs": int(sun_open_dt.timestamp() * 1000),
        "sunCloseMs": int(sun_close_dt.timestamp() * 1000),
        "wedOpenMs": int(wed_open_dt.timestamp() * 1000),
        "wedCloseMs": int(wed_close_dt.timestamp() * 1000),
        "nextMeetingLabel": next_meeting_label,
        "gateStatus": gate_status,
        "cityMap": portal_config.ARABIC_CITY_NAMES,
    }
    payload_json = json.dumps(payload, ensure_ascii=False)
    next_meeting_date_str = next_meeting_dt.strftime("%Y-%m-%d")

    html_code = f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Cairo", sans-serif; user-select: none; }}
        html, body {{ margin: 0; padding: 0; background: transparent; direction: rtl; overflow: hidden; }}
        .hero-card {{ background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); color: white; border-radius: 12px; padding: 14px 16px; display: flex; flex-direction: column; gap: 10px; box-shadow: 0 4px 12px rgba(0,0,0,0.12); }}
        .hero-top {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid #334155; padding-bottom: 8px; }}
        .hero-title {{ font-size: 15.5px; font-weight: 700; color: #f8fafc; }}
        .status-badge {{ font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 20px; background-color: #475569; color: #f8fafc; }}
        .status-badge.open {{ background-color: #16a34a; color: #ffffff; animation: pulse 2s infinite; }}
        .status-badge.rejoin {{ background-color: #2563eb; color: #ffffff; }}
        @keyframes pulse {{ 0% {{ box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.45); }} 70% {{ box-shadow: 0 0 0 8px rgba(34, 197, 94, 0); }} 100% {{ box-shadow: 0 0 0 0 rgba(34, 197, 94, 0); }} }}
        .hero-main {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }}
        .local-time-box {{ display: flex; flex-direction: column; gap: 2px; }}
        .local-time-label {{ font-size: 12px; color: #94a3b8; }}
        .local-time-value {{ font-size: 22px; font-weight: 800; color: #ffffff; letter-spacing: 0.3px; }}
        .local-city-label {{ font-size: 12.5px; color: #38bdf8; font-weight: 600; }}
        .schedule-info-box {{ display: flex; flex-direction: column; gap: 3px; text-align: left; background: rgba(255,255,255,0.06); padding: 8px 12px; border-radius: 8px; }}
        .schedule-info-label {{ font-size: 11.5px; color: #94a3b8; }}
        .schedule-info-value {{ font-size: 13.5px; font-weight: 700; color: #f8fafc; }}
        .countdown-bar {{ background: rgba(15, 23, 42, 0.65); border: 1px solid #334155; border-radius: 8px; padding: 6px 10px; text-align: center; font-size: 13px; font-weight: 700; color: #fde047; }}
        .countdown-bar.live {{ color: #4ade80; border-color: #166534; background: rgba(22, 101, 52, 0.25); }}
        .smart-alert {{ margin-top: 6px; background-color: #fffbeb; border: 1px solid #fde68a; border-right: 4px solid #f59e0b; color: #92400e; padding: 6px 10px; border-radius: 8px; font-size: 12px; display: none; line-height: 1.5; }}
        @media (max-width: 540px) {{
            .hero-main {{ flex-direction: column; align-items: stretch; }}
            .schedule-info-box {{ text-align: right; }}
        }}
    </style>
    </head>
    <body>
        <div class="hero-card">
            <div class="hero-top">
                <div class="hero-title">📅 القادم: {next_meeting_label} ({next_meeting_date_str})</div>
                <div id="gate-status-badge" class="status-badge">🕒 القاعة مغلقة</div>
            </div>
            <div class="hero-main">
                <div class="local-time-box">
                    <div class="local-time-label">🕒 ساعتك المحلية الآن</div>
                    <div class="local-time-value" id="clk-local">--:--:--</div>
                    <div class="local-city-label" id="user-city-name">جاري تحديد مدينتك...</div>
                </div>
                <div class="schedule-info-box">
                    <div class="schedule-info-label">⏰ مواعيد القاعة بتوقيتك المحلي</div>
                    <div class="schedule-info-value" id="local-open-time">--</div>
                    <div class="schedule-info-value" id="local-close-time">--</div>
                </div>
            </div>
            <div class="countdown-bar" id="countdown-bar">⏳ جاري حساب الوقت المتبقي...</div>
        </div>
        <div class="smart-alert" id="inapp-browser-alert">
            💡 <b>تنبيه لمستخدمي الموبايل فقط:</b> يبدو أنك تفتح البوابة من داخل تطبيق الإيميل؛ لفتح Zoom بسلاسة اضغط على <b>(⋮)</b> بالأعلى واختر <b>«فتح في المتصفح»</b> واستخدم <b>متصفح جوجل كروم (Chrome) حصراً</b>.
        </div>
        <div class="smart-alert" id="local-dst-alert">
            🔔 <b>تنبيه التوقيت:</b> ستشهد مدينتك تغييراً في الساعة (التوقيت الصيفي/الشتوي) قبل موعد الاجتماع.
        </div>

        <script>
            const DATA = {payload_json};
            const userTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Baghdad";
            const arabicCity = DATA.cityMap[userTz] || userTz;
            document.getElementById("user-city-name").textContent = "📍 " + arabicCity;

            // اكتشاف تلقائي للمتصفح الداخلي لتطبيقات الإيميل على الموبايل فقط
            const ua = navigator.userAgent || "";
            const isMobile = /Android|iPhone|iPad|iPod/i.test(ua);
            const isInApp = /FBAN|FBAV|Instagram|Line|MicroMessenger|wv|WebView|GSA|Outlook|Yahoo/i.test(ua);
            if (isMobile && isInApp) {{
                document.getElementById("inapp-browser-alert").style.display = "block";
            }}

            function formatArabicLiveClock(dateObj, tz) {{
                const parts = new Intl.DateTimeFormat('en-US', {{timeZone: tz, hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit'}}).formatToParts(dateObj);
                let h = 0, m = "00", s = "00";
                for (const p of parts) {{ if (p.type === 'hour') h = parseInt(p.value, 10); if (p.type === 'minute') m = p.value; if (p.type === 'second') s = p.value; }}
                if (h === 24) h = 0; const period = h >= 12 ? "مساءً" : "صباحاً"; let h12 = h % 12; if (h12 === 0) h12 = 12;
                return h12 + ":" + m + ":" + s + " " + period;
            }}

            function formatArabicShortTime(ms, tz) {{
                const d = new Date(ms); const parts = new Intl.DateTimeFormat('en-US', {{timeZone: tz, hour12: false, hour: '2-digit', minute: '2-digit'}}).formatToParts(d);
                let h = 0, m = "00";
                for (const p of parts) {{ if (p.type === 'hour') h = parseInt(p.value, 10); if (p.type === 'minute') m = p.value; }}
                if (h === 24) h = 0; const period = h >= 12 ? "مساءً" : "صباحاً"; let h12 = h % 12; if (h12 === 0) h12 = 12;
                return h12 + ":" + m + " " + period;
            }}

            function getTzOffsetMinutes(dateObj, tz) {{
                const utcDate = new Date(dateObj.toLocaleString('en-US', {{ timeZone: 'UTC' }}));
                const tzDate = new Date(dateObj.toLocaleString('en-US', {{ timeZone: tz }}));
                return Math.round((tzDate - utcDate) / 60000);
            }}

            const isSunday = DATA.nextMeetingLabel === "الأحد";
            const targetOpenMs = isSunday ? DATA.sunOpenMs : DATA.wedOpenMs;
            const targetCloseMs = isSunday ? DATA.sunCloseMs : DATA.wedCloseMs;

            function initHero() {{
                const badge = document.getElementById("gate-status-badge");
                const cdBar = document.getElementById("countdown-bar");

                if (DATA.gateStatus === "OPEN_NEW") {{
                    badge.className = "status-badge open";
                    badge.textContent = "🟢 القاعة مفتوحة الآن";
                    cdBar.className = "countdown-bar live";
                    cdBar.textContent = "⚡ القاعة مفتوحة الآن — أدخل بريدك بالأسفل للدخول";
                }} else if (DATA.gateStatus === "REJOIN_ONLY") {{
                    badge.className = "status-badge rejoin";
                    badge.textContent = "🔵 إعادة دخول فقط";
                    cdBar.className = "countdown-bar live";
                    cdBar.textContent = "🔄 متاح حالياً لإعادة دخول من سجّل حضوره اليوم فقط";
                }} else {{
                    badge.className = "status-badge";
                    badge.textContent = "🕒 القاعة مغلقة (التسجيل المسبق متاح)";
                }}

                document.getElementById("local-open-time").textContent = "🔓 يفتح الدخول: " + formatArabicShortTime(targetOpenMs, userTz);
                document.getElementById("local-close-time").textContent = "🔒 يغلق الدخول: " + formatArabicShortTime(targetCloseMs, userTz);

                const nowOffset = getTzOffsetMinutes(new Date(), userTz);
                const openOffset = getTzOffsetMinutes(new Date(targetOpenMs), userTz);
                if (nowOffset !== openOffset) {{
                    document.getElementById("local-dst-alert").style.display = "block";
                }}
            }}

            function tick() {{
                const now = new Date();
                document.getElementById("clk-local").textContent = formatArabicLiveClock(now, userTz);

                if (DATA.gateStatus === "CLOSED") {{
                    const diffMs = targetOpenMs - now.getTime();
                    const cdBar = document.getElementById("countdown-bar");
                    if (diffMs > 0) {{
                        const totalSec = Math.floor(diffMs / 1000);
                        const days = Math.floor(totalSec / 86400);
                        const hours = Math.floor((totalSec % 86400) / 3600);
                        const mins = Math.floor((totalSec % 3600) / 60);
                        const secs = totalSec % 60;
                        let parts = [];
                        if (days > 0) parts.push(days + " يوم");
                        parts.push(hours + " ساعة");
                        parts.push(mins + " دقيقة");
                        parts.push(secs + " ثانية");
                        cdBar.textContent = "⏳ يفتح الدخول بعد: " + parts.join(" و ");
                    }} else {{
                        cdBar.textContent = "🔄 حان موعد الفتح — قم بتحديث الصفحة";
                    }}
                }}
            }}

            initHero();
            tick();
            setInterval(tick, 1000);
        </script>
    </body>
    </html>
    """
    components.html(html_code, height=240, scrolling=False)


def render_world_clocks_selector(sun_open_dt, sun_close_dt, wed_open_dt, wed_close_dt):
    """قسم الساعات المرجعية والبحث عن المدن الأخرى داخل القائمة المطوية"""
    payload = {
        "sunOpenMs": int(sun_open_dt.timestamp() * 1000),
        "sunCloseMs": int(sun_close_dt.timestamp() * 1000),
        "wedOpenMs": int(wed_open_dt.timestamp() * 1000),
        "wedCloseMs": int(wed_close_dt.timestamp() * 1000),
        "cityMap": portal_config.ARABIC_CITY_NAMES,
    }
    payload_json = json.dumps(payload, ensure_ascii=False)

    html_code = f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
    <meta charset="UTF-8">
    <style>
        * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Cairo", sans-serif; user-select: none; }}
        html, body {{ margin: 0; padding: 2px; background: transparent; direction: rtl; overflow: hidden; }}
        .clocks-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 10px; }}
        .clock-card {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px; text-align: center; }}
        .city-title {{ font-size: 12px; font-weight: 700; color: #334155; margin-bottom: 2px; }}
        .city-time {{ font-size: 13.5px; font-weight: 800; color: #0f766e; }}
        .select-label {{ font-size: 13px; font-weight: 700; color: #0f172a; margin-bottom: 5px; display: block; }}
        .city-select {{ width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid #cbd5e1; font-size: 14px; background-color: #f8fafc; color: #1e293b; outline: none; }}
        .custom-result-card {{ margin-top: 8px; background: #f0fdf4; border: 1px solid #bbf7d0; border-right: 4px solid #22c55e; border-radius: 8px; padding: 8px 12px; display: none; }}
        .custom-card-header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px dashed #bbf7d0; padding-bottom: 4px; margin-bottom: 5px; }}
        .custom-card-title {{ font-weight: 700; color: #166534; font-size: 13.5px; }}
        .custom-card-time {{ font-weight: 800; color: #15803d; font-size: 14px; }}
        .custom-schedule-row {{ font-size: 13px; color: #14532d; margin-bottom: 2px; }}
        .dst-alert {{ margin-top: 6px; background-color: #fffbeb; border: 1px solid #fde68a; color: #92400e; padding: 5px 8px; border-radius: 6px; font-size: 12px; display: none; }}
        @media (max-width: 540px) {{ .clocks-grid {{ grid-template-columns: repeat(2, 1fr); }} }}
    </style>
    </head>
    <body>
        <div class="clocks-grid">
            <div class="clock-card"><div class="city-title">🇮🇶 بغداد</div><div class="city-time" id="clk-baghdad">--:--:--</div></div>
            <div class="clock-card"><div class="city-title">🇸🇦 الرياض</div><div class="city-time" id="clk-riyadh">--:--:--</div></div>
            <div class="clock-card"><div class="city-title">🇦🇪 دبي</div><div class="city-time" id="clk-dubai">--:--:--</div></div>
            <div class="clock-card"><div class="city-title">🇪🇬 القاهرة</div><div class="city-time" id="clk-cairo">--:--:--</div></div>
        </div>
        <label class="select-label" for="custom-city-select">اختر مدينة لمعرفة مواعيد الأسبوع كاملة:</label>
        <select id="custom-city-select" class="city-select" onchange="updateCustomCityCard()">
            <option value="">-- اختر المدينة / المنطقة --</option>
        </select>
        <div id="custom-result-card" class="custom-result-card">
            <div class="custom-card-header">
                <div class="custom-card-title" id="custom-card-title-text">المدينة</div>
                <div class="custom-card-time" id="clk-custom">--:--:--</div>
            </div>
            <div class="custom-schedule-row">🔹 <b>الأحد:</b> <span id="custom-sun-times">--</span></div>
            <div class="custom-schedule-row">🔹 <b>الأربعاء:</b> <span id="custom-wed-times">--</span></div>
            <div class="dst-alert" id="custom-dst-alert">🔔 ستشهد هذه المدينة تغييراً في التوقيت الصيفي/الشتوي قبل الاجتماع.</div>
        </div>

        <script>
            const DATA = {payload_json};
            const selectEl = document.getElementById("custom-city-select");
            for (const [tz, name] of Object.entries(DATA.cityMap)) {{
                const opt = document.createElement("option"); opt.value = tz; opt.textContent = name; selectEl.appendChild(opt);
            }}
            function formatArabicLiveClock(dateObj, tz) {{
                const parts = new Intl.DateTimeFormat('en-US', {{timeZone: tz, hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit'}}).formatToParts(dateObj);
                let h = 0, m = "00", s = "00";
                for (const p of parts) {{ if (p.type === 'hour') h = parseInt(p.value, 10); if (p.type === 'minute') m = p.value; if (p.type === 'second') s = p.value; }}
                if (h === 24) h = 0; const period = h >= 12 ? "مساءً" : "صباحاً"; let h12 = h % 12; if (h12 === 0) h12 = 12;
                return h12 + ":" + m + ":" + s + " " + period;
            }}
            function formatArabicShortTime(ms, tz) {{
                const d = new Date(ms); const parts = new Intl.DateTimeFormat('en-US', {{timeZone: tz, hour12: false, hour: '2-digit', minute: '2-digit'}}).formatToParts(d);
                let h = 0, m = "00";
                for (const p of parts) {{ if (p.type === 'hour') h = parseInt(p.value, 10); if (p.type === 'minute') m = p.value; }}
                if (h === 24) h = 0; const period = h >= 12 ? "مساءً" : "صباحاً"; let h12 = h % 12; if (h12 === 0) h12 = 12;
                return h12 + ":" + m + " " + period;
            }}
            function getTzOffsetMinutes(dateObj, tz) {{
                const utcDate = new Date(dateObj.toLocaleString('en-US', {{ timeZone: 'UTC' }}));
                const tzDate = new Date(dateObj.toLocaleString('en-US', {{ timeZone: tz }}));
                return Math.round((tzDate - utcDate) / 60000);
            }}
            function updateCustomCityCard() {{
                const selectedTz = selectEl.value; const card = document.getElementById("custom-result-card");
                if (!selectedTz) {{ card.style.display = "none"; return; }}
                card.style.display = "block";
                document.getElementById("custom-card-title-text").textContent = "📍 " + DATA.cityMap[selectedTz];
                document.getElementById("custom-sun-times").textContent = "من " + formatArabicShortTime(DATA.sunOpenMs, selectedTz) + " حتى " + formatArabicShortTime(DATA.sunCloseMs, selectedTz);
                document.getElementById("custom-wed-times").textContent = "من " + formatArabicShortTime(DATA.wedOpenMs, selectedTz) + " حتى " + formatArabicShortTime(DATA.wedCloseMs, selectedTz);
                const nowOffset = getTzOffsetMinutes(new Date(), selectedTz);
                const sunOffset = getTzOffsetMinutes(new Date(DATA.sunOpenMs), selectedTz);
                const wedOffset = getTzOffsetMinutes(new Date(DATA.wedOpenMs), selectedTz);
                document.getElementById("custom-dst-alert").style.display = (nowOffset !== sunOffset || nowOffset !== wedOffset) ? "block" : "none";
                document.getElementById("clk-custom").textContent = formatArabicLiveClock(new Date(), selectedTz);
            }}
            function tickClocks() {{
                const now = new Date();
                document.getElementById("clk-baghdad").textContent = formatArabicLiveClock(now, "Asia/Baghdad");
                document.getElementById("clk-riyadh").textContent = formatArabicLiveClock(now, "Asia/Riyadh");
                document.getElementById("clk-dubai").textContent = formatArabicLiveClock(now, "Asia/Dubai");
                document.getElementById("clk-cairo").textContent = formatArabicLiveClock(now, "Africa/Cairo");
                if (selectEl.value) {{ document.getElementById("clk-custom").textContent = formatArabicLiveClock(now, selectEl.value); }}
            }}
            tickClocks();
            setInterval(tickClocks, 1000);
        </script>
    </body>
    </html>
    """
    components.html(html_code, height=255, scrolling=False)


# ==========================================
# ⏳ FULL-SCREEN BLOCKING OVERLAYS (SELF-DELETE)
# ==========================================
def render_delete_loading_overlay(placeholder):
    """Show a full-screen blocking spinner while deleting account data."""
    placeholder.markdown(
        """
        <style>
            .blocking-overlay { position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; background: rgba(15, 23, 42, 0.92); backdrop-filter: blur(5px); z-index: 999999; display: flex; flex-direction: column; justify-content: center; align-items: center; direction: rtl; font-family: 'Cairo', sans-serif; }
            .spin-loader { border: 6px solid #334155; border-top: 6px solid #ef4444; border-radius: 50%; width: 80px; height: 80px; animation: spin 1s linear infinite; margin-bottom: 25px; box-shadow: 0 0 15px rgba(239, 68, 68, 0.4); }
            @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
            .overlay-title { color: #f8fafc; font-size: 24px; font-weight: 700; margin: 0 0 10px 0; text-align: center; }
            .overlay-subtitle { color: #94a3b8; font-size: 16px; margin: 0; text-align: center; }
        </style>
        <div class="blocking-overlay">
            <div class="spin-loader"></div>
            <h2 class="overlay-title">جاري مسح بياناتك نهائياً...</h2>
            <p class="overlay-subtitle">⏳ يرجى عدم النقر أو إغلاق الصفحة حتى تكتمل العملية</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_delete_success_overlay(placeholder):
    """Show a full-screen confirmation overlay after account deletion succeeds."""
    placeholder.markdown(
        """
        <style>
            .blocking-overlay { position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; background: rgba(15, 23, 42, 0.92); backdrop-filter: blur(5px); z-index: 999999; display: flex; flex-direction: column; justify-content: center; align-items: center; direction: rtl; font-family: 'Cairo', sans-serif; }
            .success-icon { font-size: 80px; margin-bottom: 20px; animation: pop 0.6s cubic-bezier(0.175, 0.885, 0.32, 1.275); }
            @keyframes pop { 0% { transform: scale(0); } 100% { transform: scale(1); } }
            .overlay-title { color: #22c55e; font-size: 26px; font-weight: 700; margin: 0 0 10px 0; text-align: center; }
            .overlay-subtitle { color: #f8fafc; font-size: 16px; margin: 0; text-align: center; }
        </style>
        <div class="blocking-overlay">
            <div class="success-icon">✅</div>
            <h2 class="overlay-title">تمت العملية بنجاح</h2>
            <p class="overlay-subtitle">تم مسح بريدك الإلكتروني وإلغاء تسجيلك بالكامل.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==========================================
# 📖 USER GUIDE FOOTER
# ==========================================
def render_user_guide_footer():
    """Render the collapsible Arabic user guide and fellowship rules footer."""
    st.markdown("---")
    with st.expander("📖 دليل الاستخدام والقواعد التنظيمية (اضغط للقراءة)", expanded=False):
        st.markdown(
            f"""
    **الإخوة والأخوات، أعضاء وضيوف زمالة الخليج، تحية طيبة وبعد..**
    
    لضمان بيئة آمنة للتعافي، وحرصاً منا على احترام وقت الجميع وحماية اجتماعاتنا، نضع بين أيديكم دليل استخدام "البوابة الآلية".
    صُمم هذا النظام ليحمي خصوصيتنا التامة؛ فنحن لا نطلب ولا نحفظ أي أسماء أو بيانات شخصية، فقط **"بريدك الإلكتروني"** كمعرف وحيد لك.
    
    ### 📝 خطوات الدخول:
    * **الرابط:** ادخل عبر الرابط المُرسل إلى بريدك الإلكتروني.
    * **البريد الإلكتروني:** اكتب إيميلك المسجل لدينا بدقة.
    * **عهد التعافي:** يُشترط قراءة التعهد بصدق نية الحضور الفعلي.
    * **الدخول المباشر:** بعد الضغط على "تسجيل الحضور"، سيظهر لك زر أخضر ينقلك مباشرة لقاعة (Zoom).
    
    ### 🛑 الأمانة في الحضور (تنويه هام جداً):
    نود التوضيح أن منصة (Zoom) تقوم تلقائياً بحفظ سجل دقيق بأسماء جميع الحاضرين ووقت دخولهم؛ لذا فإن آلية مطابقة من **"سجّل في البوابة"** مع من **"تواجد فعلياً في القاعة"** هي عملية بسيطة لدينا. نرجو الحرص على التسجيل فقط عندما تكون مستعداً للدخول الفعلي.
    
    ### ⏰ أوقات البوابة (الالتزام بالوقت):
    النظام مبرمج آلياً ولا يقبل الاستثناءات *(المواعيد تظهر محولة تلقائياً لمدينتك في لوحة الأوقات بالأعلى)*:
    * **تنبيه حازم:** تُغلق القاعة تماماً بعد {portal_config.ROOM_LOCK_MINUTES} دقيقة من البداية. الدخول المبكر يعكس التزامنا الجاد بتعافينا.
    
    ### 🔄 ميزة إعادة الدخول (عند انقطاع الاتصال):
    إذا انقطع عندك الإنترنت، افتح البوابة مرة أخرى وأدخل إيميلك. سيعرف النظام أنك "أثبت حضورك مسبقاً"، وسيعطيك الرابط فوراً.
    
    ### 🛠 حماية المجموعة:
    يعمل النظام آلياً في الخلفية لحماية الزمالة عبر إيقاف الدعوات للمنقطعين ومسح الإيميلات الوهمية.
    
    > **وُجد هذا النظام لتطبيق المبادئ قبل الشخصيات، ولحماية قاعاتنا من أي فوضى.**
    """
        )

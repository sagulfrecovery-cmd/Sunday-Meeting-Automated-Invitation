from datetime import datetime
import html

import streamlit as st

import portal_config
import portal_data
import portal_ui
import tab_admin
import tab_crucible
import tab_join
import tab_schedule
import tab_sunday
import tab_wednesday


# ==========================================
# 🛡️ PAGE CONFIG & RTL THEME (MUST RUN FIRST)
# ==========================================
st.set_page_config(page_title="بوابة زمالة الخليج", page_icon="📖", layout="centered")
portal_ui.apply_rtl_styles()

# Scoped neutral styling for navigation buttons (keeps Delete Account red & primary CTAs green)
st.markdown(
    """
<style>
    div[data-testid="stElementContainer"]:has(.neutral-btn-marker) + div[data-testid="stElementContainer"] .stButton button[kind="secondary"],
    div.element-container:has(.neutral-btn-marker) + div.element-container .stButton button[kind="secondary"],
    div[data-testid="stElementContainer"]:has(.neutral-row-marker) + div[data-testid="stHorizontalBlock"] .stButton button[kind="secondary"],
    div[data-testid="stElementContainer"]:has(.neutral-row-marker) + div[data-testid="stElementContainer"] .stButton button[kind="secondary"] {
        background-color: #334155 !important;
        color: #f8fafc !important;
        font-size: 14.5px !important;
        padding: 9px 14px !important;
    }
    div[data-testid="stElementContainer"]:has(.neutral-btn-marker) + div[data-testid="stElementContainer"] .stButton button[kind="secondary"]:hover,
    div.element-container:has(.neutral-btn-marker) + div.element-container .stButton button[kind="secondary"]:hover,
    div[data-testid="stElementContainer"]:has(.neutral-row-marker) + div[data-testid="stHorizontalBlock"] .stButton button[kind="secondary"]:hover,
    div[data-testid="stElementContainer"]:has(.neutral-row-marker) + div[data-testid="stElementContainer"] .stButton button[kind="secondary"]:hover {
        background-color: #1e293b !important;
    }
</style>
""",
    unsafe_allow_html=True,
)


# ==========================================
# 🧰 SAFE HELPERS & SINGLE-SCREEN ROUTER
# ==========================================
_VALID_VIEWS = ("home", "schedule", "wednesday", "sunday", "crucible")
_VIEW_EMAIL_KEYS = {
    "wednesday": "reg_wed_input",
    "sunday": "reg_sun_input",
    "crucible": "crucible_email_input",
}


def _is_test_mode_enabled():
    """Safely check whether test_mode is enabled in Streamlit secrets."""
    try:
        return bool(st.secrets.get("test_mode", False))
    except Exception:
        return False


def _render_isolated_tab(tab_label, render_fn):
    """Run a section's render function inside an isolated error boundary without blocking st.rerun()."""
    try:
        render_fn()
    except Exception as exc:
        if type(exc).__name__ in ("RerunException", "StopException"):
            raise
        st.error(f"⚠️ حدث خطأ مؤقت في قسم «{tab_label}». يرجى تحديث الصفحة أو المحاولة لاحقاً.\n\nالتفاصيل: {exc}")


def _navigate_to(view_name, prefill_email=""):
    """Switch the active view and optionally pre-fill the destination email input cleanly."""
    target_view = view_name if view_name in _VALID_VIEWS else "home"
    st.session_state["active_view"] = target_view
    clean_email = str(prefill_email or "").strip().lower()
    if clean_email and target_view in _VIEW_EMAIL_KEYS:
        st.session_state["_pending_prefill"] = (_VIEW_EMAIL_KEYS[target_view], clean_email)
    st.rerun()


def _apply_pending_prefill():
    """Apply any queued email pre-fill before widgets render so Streamlit never discards it."""
    pending = st.session_state.pop("_pending_prefill", None)
    if pending and isinstance(pending, (tuple, list)) and len(pending) == 2:
        widget_key, email_val = pending
        st.session_state[widget_key] = email_val


def _safe_get_meetings_data():
    """Fetch cached Master Sheet data gracefully so transient errors never block the Front Door."""
    try:
        return portal_data.get_meetings_data()
    except Exception:
        return None


def _render_upcoming_meeting_banner(time_state):
    """Render the compact upcoming meeting topic/date/time card without ever crashing the Front Door."""
    try:
        meetings_df = _safe_get_meetings_data()
        upcoming_details = portal_data.get_upcoming_meeting_details(meetings_df, time_state)
        portal_ui.render_upcoming_meeting_card(upcoming_details)
    except Exception:
        pass


def _lookup_member_status(email_str, today_date_str):
    """
    Quota-friendly, read-only member lookup for the Smart Front Door (outside meeting hours).
    Uses cached Registration lists first, falling back to live only if not found in cache.
    Does not alter any meeting joining or eligibility rules.
    """
    clean_email = str(email_str or "").strip().lower()
    status = {
        "email": clean_email,
        "in_wednesday": False,
        "in_sunday": False,
        "next_crucible_date": "",
        "next_crucible_title": "",
    }
    meetings_data = portal_data.get_meetings_data()
    wed_info = portal_data.get_meeting_info(meetings_data, "الأربعاء")
    sun_info = portal_data.get_meeting_info(meetings_data, "الأحد")

    def _is_in_meeting(meeting_info):
        if meeting_info is None:
            return False
        tid = str(meeting_info.get("Target Sheet ID", "")).strip()
        if not tid or tid.lower() == "nan":
            return False
        cached = portal_data.get_cached_registered_emails(tid)
        if portal_data.is_email_in_list(clean_email, cached):
            return True
        live = portal_data.get_live_registered_emails(tid)
        if portal_data.is_email_in_list(clean_email, live):
            portal_data.get_cached_registered_emails.clear()
            return True
        return False

    status["in_sunday"] = _is_in_meeting(sun_info)
    status["in_wednesday"] = _is_in_meeting(wed_info)

    if status["in_sunday"] and sun_info is not None:
        sun_tid = str(sun_info.get("Target Sheet ID", "")).strip()
        if sun_tid and sun_tid.lower() != "nan":
            try:
                sched = portal_data.get_sunday_schedule_records(sun_tid)
                nxt_c, _ = portal_data.get_upcoming_and_previous_crucible(sched, today_date_str)
                if nxt_c:
                    status["next_crucible_date"] = nxt_c.get("Date", "")
                    status["next_crucible_title"] = nxt_c.get("Display_Title", "") or "بوتقة التعافي"
            except Exception:
                pass

    return status


def _render_quick_links_row(key_prefix="home"):
    """Render clean slate quick-jump buttons in a responsive 2x2 grid for members."""
    target_year = getattr(portal_config, "SCHEDULE_VIEW_TARGET_YEAR", 2027)

    st.markdown("<div class='neutral-row-marker'></div>", unsafe_allow_html=True)
    row1_c1, row1_c2 = st.columns(2)
    with row1_c1:
        if st.button(f"📅 جدول {target_year}", use_container_width=True, key=f"{key_prefix}_quick_schedule"):
            _navigate_to("schedule")
    with row1_c2:
        if st.button("🔥 بوتقة التعافي", use_container_width=True, key=f"{key_prefix}_quick_crucible"):
            _navigate_to("crucible")

    st.markdown("<div class='neutral-row-marker'></div>", unsafe_allow_html=True)
    row2_c1, row2_c2 = st.columns(2)
    with row2_c1:
        if st.button("📝 تسجيل الأربعاء", use_container_width=True, key=f"{key_prefix}_quick_wed"):
            _navigate_to("wednesday")
    with row2_c2:
        if st.button("🔒 تسجيل الأحد", use_container_width=True, key=f"{key_prefix}_quick_sun"):
            _navigate_to("sunday")


def _render_closed_smart_front_door(time_state):
    """Render the One Front Door smart email router when the meeting gate is closed."""
    today_date_str = time_state["today_date_str"]
    next_day = time_state["next_meeting_day_name"]
    target_year = getattr(portal_config, "SCHEDULE_VIEW_TARGET_YEAR", 2027)

    st.info(
        f"🕒 **قاعة الاجتماع مغلقة حالياً.** يُفتح الدخول المباشر تلقائياً قبل موعد اجتماع **{next_day}** القادم كما هو موضح في العدّاد بالأعلى."
    )

    st.markdown("<div class='neutral-btn-marker'></div>", unsafe_allow_html=True)
    if st.button(
        f"📅 عرض جدول اجتماعات {target_year} الكامل (الأربعاء + الأحد)",
        use_container_width=True,
        key="closed_front_schedule_btn",
    ):
        _navigate_to("schedule")

    st.markdown("#### 🧭 ابدأ من هنا — أدخل بريدك الإلكتروني للمتابعة")
    st.caption("سيتعرّف النظام على تسجيلك تلقائياً ويوجهك مباشرة إلى الخطوة المناسبة (التسجيل، الترقية للأحد، أو بوتقة التعافي).")

    hub_email = (
        st.text_input(
            "البريد الإلكتروني:",
            placeholder="example@email.com",
            key="hub_email_input",
        )
        .strip()
        .lower()
    )

    cached_lookup = st.session_state.get("hub_lookup_result")
    if cached_lookup and cached_lookup.get("email") != hub_email:
        st.session_state.pop("hub_lookup_result", None)
        cached_lookup = None

    if st.button("⬅️ متابعة", type="primary", use_container_width=True, key="hub_continue_btn"):
        if not hub_email:
            st.warning("يرجى إدخال بريدك الإلكتروني أولاً.")
        elif not portal_data.is_valid_email_format(hub_email):
            st.warning("يرجى إدخال صيغة بريد إلكتروني صحيحة (مثل: name@example.com).")
        else:
            with st.spinner("جاري التحقق من حالتك..."):
                try:
                    st.session_state["hub_lookup_result"] = _lookup_member_status(hub_email, today_date_str)
                    st.rerun()
                except Exception as exc:
                    st.error(f"⚠️ تعذر التحقق مؤقتاً بسبب ضغط الاتصال: {exc}")

    lookup = st.session_state.get("hub_lookup_result")
    if lookup:
        st.markdown("---")
        email_safe = html.escape(lookup["email"])
        in_sun = lookup["in_sunday"]
        in_wed = lookup["in_wednesday"]

        if in_sun:
            wed_note = " وأنت مسجّل أيضاً في اجتماع الأربعاء المفتوح." if in_wed else ""
            st.success(
                f"✅ **أهلاً بك!** بريدك (`{email_safe}`) مسجّل في **اجتماع الأحد (المغلق)**.{wed_note}\n\n"
                "عند فتح البوابة وقت الاجتماع، ستظهر لك شاشة الدخول المباشر هنا تلقائياً."
            )
            crucible_date = lookup.get("next_crucible_date", "")
            crucible_btn_label = (
                f"🔥 حجز أو إدارة مقعدي في «بوتقة التعافي» ({crucible_date})"
                if crucible_date
                else "🔥 الانتقال إلى «بوتقة التعافي»"
            )
            if st.button(crucible_btn_label, type="primary", use_container_width=True, key="hub_go_crucible_btn"):
                _navigate_to("crucible", prefill_email=lookup["email"])
            if not in_wed:
                st.markdown("<div class='neutral-btn-marker'></div>", unsafe_allow_html=True)
                if st.button(
                    "📝 التسجيل أيضاً في اجتماع الأربعاء (المفتوح)",
                    use_container_width=True,
                    key="hub_sun_also_wed_btn",
                ):
                    _navigate_to("wednesday", prefill_email=lookup["email"])

        elif in_wed:
            st.success(
                f"✅ **أهلاً بك!** بريدك (`{email_safe}`) مسجّل في **اجتماع الأربعاء (المفتوح)**.\n\n"
                "يمكنك الدخول مباشرة يوم الأربعاء عند فتح البوابة، أو فحص أهليتك للانضمام إلى اجتماع الأحد (المغلق)."
            )
            if st.button(
                "🔒 فحص أهليتي والتسجيل في اجتماع الأحد (المغلق)",
                type="primary",
                use_container_width=True,
                key="hub_go_sun_btn",
            ):
                _navigate_to("sunday", prefill_email=lookup["email"])

        else:
            st.info(
                f"👋 **مرحباً بك في زمالة الخليج!** البريد (`{email_safe}`) غير مسجّل لدينا بعد.\n\n"
                "نقطة البداية للجميع هي التسجيل في **اجتماع الأربعاء (المفتوح)**."
            )
            if st.button(
                "📝 التسجيل الآن في اجتماع الأربعاء (المفتوح)",
                type="primary",
                use_container_width=True,
                key="hub_go_wed_btn",
            ):
                _navigate_to("wednesday", prefill_email=lookup["email"])

    st.markdown("---")
    st.caption("أو انتقل مباشرة إلى أحد الأقسام:")
    _render_quick_links_row(key_prefix="closed")


# ==========================================
# ⏰ COMPUTE BAGHDAD TIME & GATE STATUS
# ==========================================
baghdad_tz = portal_config.get_baghdad_tz()
now_baghdad = datetime.now(baghdad_tz)
is_testing = _is_test_mode_enabled()

time_state = portal_config.get_portal_time_state(now_baghdad, is_testing=is_testing)

# Apply any queued email pre-fill before rendering inputs
_apply_pending_prefill()

active_view = st.session_state.get("active_view", "home")
if active_view not in _VALID_VIEWS:
    active_view = "home"
    st.session_state["active_view"] = "home"

# ==========================================
# 🔔 HEADER, TEST BANNER & REGISTRATION POPUP
# ==========================================
if is_testing:
    portal_ui.render_test_mode_banner()

if "reg_popup_data" in st.session_state and st.session_state["reg_popup_data"]:
    portal_ui.show_registration_popup(st.session_state["reg_popup_data"])

st.markdown("<h2 style='text-align: center; margin-bottom: 10px;'>📖 بوابة زمالة الخليج</h2>", unsafe_allow_html=True)

portal_ui.render_compact_hero_card(
    time_state["sun_open_dt"],
    time_state["sun_close_dt"],
    time_state["wed_open_dt"],
    time_state["wed_close_dt"],
    time_state["next_meeting_day_name"],
    time_state["next_meeting_open_dt"],
    time_state["gate_status"],
)

# Prominent Upcoming Meeting Topic, Date & Time Card on the Front Door
if active_view == "home":
    _render_upcoming_meeting_banner(time_state)

with st.expander("🌍 التوقيت الحالي ومواعيد الاجتماعات حسب المدينة", expanded=False):
    portal_ui.render_world_clocks_selector(
        time_state["sun_open_dt"],
        time_state["sun_close_dt"],
        time_state["wed_open_dt"],
        time_state["wed_close_dt"],
    )

# ==========================================
# 🚪 ONE FRONT DOOR ROUTER
# ==========================================
if active_view == "home":
    if time_state["gate_status"] != "CLOSED":
        # Express Lane during active meeting hours: Meeting Entry Gate front & center
        _render_isolated_tab(
            "دخول الاجتماع",
            lambda: tab_join.render(
                time_state,
                baghdad_tz,
                is_testing=is_testing,
                show_self_delete=False,
                on_navigate=_navigate_to,
            ),
        )
        with st.expander("🧭 خدمات أخرى (جدول 2027، بوتقة التعافي والتسجيل المسبق)", expanded=False):
            _render_quick_links_row(key_prefix="open")
    else:
        # Outside meeting hours: Smart Email Front Door
        _render_isolated_tab("البوابة الرئيسية", lambda: _render_closed_smart_front_door(time_state))
else:
    # Sub-view with a prominent neutral Back button to return to the Front Door
    back_label = (
        "➡️ العودة إلى دخول الاجتماع (القاعة مفتوحة الآن)"
        if time_state["gate_status"] != "CLOSED"
        else "➡️ العودة إلى الصفحة الرئيسية"
    )
    st.markdown("<div class='neutral-btn-marker'></div>", unsafe_allow_html=True)
    if st.button(back_label, use_container_width=True, key="portal_back_home_btn"):
        _navigate_to("home")

    st.markdown("---")
    if active_view == "schedule":
        _render_isolated_tab(
            f"جدول {getattr(portal_config, 'SCHEDULE_VIEW_TARGET_YEAR', 2027)}",
            lambda: tab_schedule.render(portal_data.get_meetings_data(), time_state),
        )
    elif active_view == "wednesday":
        _render_isolated_tab("التسجيل للأربعاء (المفتوح)", lambda: tab_wednesday.render(time_state, baghdad_tz))
    elif active_view == "sunday":
        _render_isolated_tab("التسجيل للأحد (المغلق)", lambda: tab_sunday.render(time_state, baghdad_tz))
    elif active_view == "crucible":
        _render_isolated_tab(
            "بوتقة التعافي",
            lambda: tab_crucible.render(time_state, baghdad_tz, is_testing=is_testing),
        )

# ==========================================
# 📖 USER GUIDE, SELF-DELETE & DISCREET ADMIN PANEL
# ==========================================
portal_ui.render_user_guide_footer()
_render_isolated_tab("مسح الحساب", lambda: tab_join.render_self_delete_section(baghdad_tz))

with st.expander(
    "🛠️ لوحة المشرفين والسكرتارية",
    expanded=bool(st.session_state.get("portal_admin_authed", False)),
):
    _render_isolated_tab("لوحة المشرفين والسكرتارية", lambda: tab_admin.render(time_state, baghdad_tz))

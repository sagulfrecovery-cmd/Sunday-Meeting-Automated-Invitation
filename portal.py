from datetime import datetime

import streamlit as st

import portal_config
import portal_ui
import tab_admin
import tab_crucible
import tab_join
import tab_sunday
import tab_wednesday


# ==========================================
# 🛡️ PAGE CONFIG & RTL THEME (MUST RUN FIRST)
# ==========================================
st.set_page_config(page_title="بوابة زمالة الخليج", page_icon="📖", layout="centered")
portal_ui.apply_rtl_styles()


# ==========================================
# 🧰 SAFE HELPERS
# ==========================================
def _is_test_mode_enabled():
    """Safely check whether test_mode is enabled in Streamlit secrets."""
    try:
        return bool(st.secrets.get("test_mode", False))
    except Exception:
        return False


def _render_isolated_tab(tab_label, render_fn):
    """Run a tab's render function inside an isolated error boundary without blocking st.rerun()."""
    try:
        render_fn()
    except Exception as exc:
        if type(exc).__name__ in ("RerunException", "StopException"):
            raise
        st.error(f"⚠️ حدث خطأ مؤقت في قسم «{tab_label}». يرجى تحديث الصفحة أو المحاولة لاحقاً.\n\nالتفاصيل: {exc}")


# ==========================================
# ⏰ COMPUTE BAGHDAD TIME & GATE STATUS
# ==========================================
baghdad_tz = portal_config.get_baghdad_tz()
now_baghdad = datetime.now(baghdad_tz)
is_testing = _is_test_mode_enabled()

time_state = portal_config.get_portal_time_state(now_baghdad, is_testing=is_testing)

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

with st.expander("🌍 التوقيت الحالي ومواعيد الاجتماعات حسب المدينة", expanded=False):
    portal_ui.render_world_clocks_selector(
        time_state["sun_open_dt"],
        time_state["sun_close_dt"],
        time_state["wed_open_dt"],
        time_state["wed_close_dt"],
    )

# ==========================================
# 🔘 MODULAR TABS
# ==========================================
TAB_DEFINITIONS = [
    ("🚪 دخول الاجتماع", lambda: tab_join.render(time_state, baghdad_tz, is_testing=is_testing)),
    ("🔥 بوتقة التعافي", lambda: tab_crucible.render(time_state, baghdad_tz, is_testing=is_testing)),
    ("📝 التسجيل للأربعاء (المفتوح)", lambda: tab_wednesday.render(time_state, baghdad_tz)),
    ("🔒 التسجيل للأحد (المغلق)", lambda: tab_sunday.render(time_state, baghdad_tz)),
]

tab_containers = st.tabs([label for label, _ in TAB_DEFINITIONS])

for container, (label, render_fn) in zip(tab_containers, TAB_DEFINITIONS):
    with container:
        _render_isolated_tab(label, render_fn)

# ==========================================
# 📖 USER GUIDE FOOTER & DISCREET ADMIN PANEL
# ==========================================
portal_ui.render_user_guide_footer()

with st.expander(
    "🛠️ لوحة المشرفين والسكرتارية",
    expanded=bool(st.session_state.get("portal_admin_authed", False)),
):
    _render_isolated_tab("لوحة المشرفين والسكرتارية", lambda: tab_admin.render(time_state, baghdad_tz))

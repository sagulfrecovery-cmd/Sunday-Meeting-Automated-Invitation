import streamlit as st

import portal_config
import portal_data


def render(time_state, baghdad_tz):
    """Render Tab 2: Wednesday Open Meeting Registration (canonical & duplicate-safe)."""
    gate_status = time_state["gate_status"]
    wed_open_dt = time_state["wed_open_dt"]

    st.markdown("#### 📝 التسجيل المسبق لاجتماع الأربعاء (المفتوح)")

    if st.session_state.get("wed_flash_success"):
        st.success(st.session_state.pop("wed_flash_success"))

    is_active_meeting_time = gate_status != "CLOSED"

    if is_active_meeting_time:
        st.warning(
            "⛔ **خدمة التسجيل متوقفة مؤقتاً أثناء انعقاد الاجتماع.** "
            "يرجى العودة للتسجيل بعد انتهاء الجلسة."
        )
        return

    st.info(
        "💡 **نقطة البداية للجميع:** اجتماع الأربعاء مفتوح لكل من لديه الرغبة في التعافي. "
        "تسجيلك هنا يتيح لك حضور الأربعاء والبدء ببناء رصيد حضورك."
    )

    new_wed_email = (
        st.text_input(
            "أدخل بريدك الإلكتروني للتسجيل:",
            placeholder="example@email.com",
            key="reg_wed_input",
        )
        .strip()
        .lower()
    )

    if "wed_ready_to_pledge" not in st.session_state:
        st.session_state["wed_ready_to_pledge"] = False
    if "wed_checked_email" not in st.session_state:
        st.session_state["wed_checked_email"] = ""

    if new_wed_email != st.session_state["wed_checked_email"]:
        st.session_state["wed_ready_to_pledge"] = False

    if not st.session_state["wed_ready_to_pledge"]:
        if st.button(
            "🔍 الخطوة 1: التحقق من البريد",
            type="primary",
            use_container_width=True,
            key="btn_check_wed",
        ):
            if not new_wed_email:
                st.warning("يرجى إدخال البريد الإلكتروني أولاً.")
            elif not portal_data.is_valid_email_format(new_wed_email):
                st.warning("يرجى إدخال صيغة بريد إلكتروني صحيحة (مثل: name@example.com).")
            else:
                with st.spinner("جاري التحقق من السجلات..."):
                    try:
                        meetings_data_all = portal_data.get_meetings_data()
                        wed_info = portal_data.get_meeting_info(meetings_data_all, "الأربعاء")
                        if wed_info is None:
                            st.error("⚠️ لم يتم العثور على إعدادات اجتماع الأربعاء في الملف الرئيسي.")
                            return

                        wed_sheet_id = str(wed_info["Target Sheet ID"]).strip()
                        wed_emails_clean = portal_data.get_live_registered_emails(wed_sheet_id)

                        if portal_data.is_email_in_list(new_wed_email, wed_emails_clean):
                            st.success(
                                "✅ أنت مسجل مسبقاً في اجتماع الأربعاء! "
                                "يمكنك الدخول مباشرة وقت الاجتماع من تبويب «دخول الاجتماع»."
                            )
                        else:
                            st.session_state["wed_ready_to_pledge"] = True
                            st.session_state["wed_checked_email"] = new_wed_email
                            st.rerun()
                    except Exception as exc:
                        st.error(f"خطأ أثناء الاتصال بقاعدة البيانات: {exc}")

    if st.session_state["wed_ready_to_pledge"]:
        st.success("✅ بريدك الإلكتروني متاح للتسجيل. يرجى تأكيد التعهد لإتمام التسجيل:")

        pledge_wed = st.checkbox(
            "🤝 أتعهد إني بالغ قانونيا حسب قوانين بلد الإقامة وأتعهد بصدق وأمانة تجاه نفسي وتجاه الزمالة، "
            "أنني أسجل اليوم بنية الحضور الفعلي للتعافي.",
            key="pledge_wed_chk",
        )

        if st.button(
            "✅ الخطوة 2: تأكيد التسجيل النهائي",
            type="primary",
            use_container_width=True,
            key="btn_confirm_wed",
        ):
            if not pledge_wed:
                st.caption("💡 ضع علامة (✓) على التعهد أعلاه لتفعيل زر التسجيل.")
            else:
                registered_email = str(st.session_state.get("wed_checked_email", "")).strip().lower()
                if not portal_data.is_valid_email_format(registered_email):
                    st.session_state["wed_ready_to_pledge"] = False
                    st.warning("يرجى إعادة التحقق من بريدك الإلكتروني أولاً.")
                    return

                with st.spinner("جاري إضافتك لقائمة اجتماع الأربعاء..."):
                    try:
                        meetings_data_all = portal_data.get_meetings_data()
                        wed_info = portal_data.get_meeting_info(meetings_data_all, "الأربعاء")
                        if wed_info is None:
                            st.error("⚠️ لم يتم العثور على إعدادات اجتماع الأربعاء في الملف الرئيسي.")
                            return

                        wed_sheet_id = str(wed_info["Target Sheet ID"]).strip()
                        reg_result = portal_data.register_member_email(
                            wed_sheet_id, registered_email, baghdad_tz
                        )

                        st.session_state["wed_ready_to_pledge"] = False
                        st.session_state["wed_checked_email"] = ""

                        if isinstance(reg_result, dict) and reg_result.get("already_exists"):
                            st.session_state["wed_flash_success"] = (
                                "✅ أنت مسجل مسبقاً في اجتماع الأربعاء! "
                                "يمكنك الدخول مباشرة وقت الاجتماع من تبويب «دخول الاجتماع»."
                            )
                            st.rerun()
                        else:
                            st.session_state["reg_popup_data"] = {
                                "meetingTitle": portal_config.MEETING_SCHEDULES["الأربعاء"]["title"],
                                "dayName": "الأربعاء",
                                "nextDate": wed_open_dt.strftime("%Y-%m-%d"),
                                "email": registered_email,
                                "refTimeText": portal_config.build_ref_time_text("الأربعاء"),
                            }
                            st.rerun()
                    except Exception as exc:
                        st.error(f"خطأ أثناء إضافة البيانات: {exc}")

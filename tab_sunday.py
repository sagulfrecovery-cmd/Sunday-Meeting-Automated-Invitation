import streamlit as st

import portal_config
import portal_data


def render(time_state, baghdad_tz):
    """Render Tab 3: Sunday Closed Meeting Eligibility Check & Registration (canonical & duplicate-safe)."""
    gate_status = time_state["gate_status"]
    sun_open_dt = time_state["sun_open_dt"]
    required_meetings = portal_config.SUNDAY_REQUIRED_WED_MEETINGS

    st.markdown("#### 🔒 التسجيل المسبق لاجتماع الأحد (المغلق)")

    if st.session_state.get("sun_flash_success"):
        st.success(st.session_state.pop("sun_flash_success"))

    is_active_meeting_time = gate_status != "CLOSED"

    if is_active_meeting_time:
        st.warning(
            "⛔ **خدمة فحص الأهلية والتسجيل متوقفة مؤقتاً أثناء انعقاد الاجتماع.** "
            "يرجى العودة بعد انتهاء الجلسة."
        )
        return

    st.info(
        f"💡 **شروط الانضمام لاجتماع الأحد:** أن تكون مسجلاً في اجتماع الأربعاء وحاضراً لـ "
        f"**{required_meetings} اجتماعات أربعاء** خلال آخر 3 أشهر "
        "*(وفي حال إلغاء تسجيل سابق من الأحد، تُحتسب الجلسات بعد تاريخ الإلغاء فقط)*."
    )

    new_reg_email = (
        st.text_input(
            "أدخل بريدك الإلكتروني للفحص والتسجيل:",
            placeholder="example@email.com",
            key="reg_sun_input",
        )
        .strip()
        .lower()
    )

    if "sun_eligibility_passed" not in st.session_state:
        st.session_state["sun_eligibility_passed"] = False
    if "checked_email" not in st.session_state:
        st.session_state["checked_email"] = ""

    if new_reg_email != st.session_state["checked_email"]:
        st.session_state["sun_eligibility_passed"] = False

    if not st.session_state["sun_eligibility_passed"]:
        if st.button(
            "🔍 الخطوة 1: فحص رصيد الحضور",
            type="primary",
            use_container_width=True,
            key="btn_check_sun",
        ):
            if not new_reg_email:
                st.warning("يرجى إدخال البريد الإلكتروني أولاً.")
            elif not portal_data.is_valid_email_format(new_reg_email):
                st.warning("يرجى إدخال صيغة بريد إلكتروني صحيحة (مثل: name@example.com).")
            else:
                with st.spinner("جاري فحص سجلات حضورك..."):
                    try:
                        result = portal_data.evaluate_sunday_eligibility(new_reg_email, baghdad_tz)
                        status = result.get("status")

                        if status == "already_registered":
                            st.success(
                                "✅ أنت مسجل مسبقاً في اجتماع الأحد! "
                                "يمكنك الدخول مباشرة وقت الاجتماع من تبويب «دخول الاجتماع»."
                            )
                        elif status == "not_in_wednesday":
                            latest_removal_dt = result.get("latest_removal_dt")
                            st.error(
                                "❌ يجب أن تكون مسجلاً في قائمة اجتماع الأربعاء أولاً "
                                "لتتمكن من التسجيل في اجتماع الأحد."
                            )
                            if latest_removal_dt is not None:
                                st.warning(
                                    f"ℹ️ نظراً لإلغاء تسجيلك السابق من اجتماع الأحد بتاريخ "
                                    f"({latest_removal_dt.strftime('%Y-%m-%d')})، يرجى إعادة التسجيل في تبويب "
                                    f"«التسجيل للأربعاء (المفتوح)» أولاً ثم إتمام حضور {required_meetings} اجتماعات أربعاء جديدة."
                                )
                            else:
                                st.info(
                                    f"💡 يرجى التوجه إلى تبويب «التسجيل للأربعاء (المفتوح)» أولاً، "
                                    f"ثم إتمام حضور {required_meetings} اجتماعات أربعاء خلال آخر 3 أشهر."
                                )
                        elif status == "eligible":
                            st.session_state["sun_eligibility_passed"] = True
                            st.session_state["checked_email"] = new_reg_email
                            st.rerun()
                        elif status == "insufficient_attendance":
                            unique_days_count = result.get("count", 0)
                            meetings_left = result.get("meetings_left", required_meetings)
                            counted_from_removal = result.get("counted_from_removal", False)
                            latest_removal_dt = result.get("latest_removal_dt")

                            st.error(
                                f"⚠️ رصيد حضورك المحتسب حالياً هو ({unique_days_count}) اجتماعات فقط. "
                                f"متبقي لك **{meetings_left}** اجتماعات أربعاء."
                            )
                            if counted_from_removal and latest_removal_dt is not None:
                                st.info(
                                    f"ℹ️ نظراً لإلغاء تسجيلك السابق من اجتماع الأحد بتاريخ "
                                    f"({latest_removal_dt.strftime('%Y-%m-%d')})، يتم احتساب اجتماعات الأربعاء "
                                    "التي حضرتها بعد هذا التاريخ فقط."
                                )
                        elif status == "missing_email_column":
                            st.error("لم نتمكن من تحديد عمود الإيميل في سجلات الأربعاء.")
                        elif status == "no_attendance_records":
                            st.error("لا توجد سجلات حضور كافية في اجتماع الأربعاء حالياً.")
                        else:
                            st.error(result.get("message", "حدث خطأ غير متوقع أثناء فحص الأهلية."))

                    except Exception as exc:
                        st.error(f"خطأ أثناء الاتصال بقاعدة البيانات: {exc}")

    if st.session_state["sun_eligibility_passed"]:
        st.success(f"✅ أثبتت السجلات حضورك لـ {required_meetings} اجتماعات. يرجى تأكيد التعهد لإتمام التسجيل:")

        pledge_4_meetings = st.checkbox(
            f"🤝 أتعهد إني بالغ قانونيا حسب قوانين بلد الإقامة وأتعهد بصدق وأمانة تجاه نفسي وتجاه الزمالة، "
            f"أنني قد أتممت حضور الـ {required_meetings} اجتماعات كاملة من البداية للنهاية.",
            key="pledge_sun_chk",
        )

        if st.button(
            "✅ الخطوة 2: تأكيد التسجيل النهائي",
            type="primary",
            use_container_width=True,
            key="btn_confirm_sun",
        ):
            if not pledge_4_meetings:
                st.caption("💡 ضع علامة (✓) على التعهد أعلاه لتفعيل زر التسجيل.")
            else:
                registered_email = str(st.session_state.get("checked_email", "")).strip().lower()
                if not portal_data.is_valid_email_format(registered_email):
                    st.session_state["sun_eligibility_passed"] = False
                    st.warning("يرجى إعادة فحص رصيد الحضور لبريدك الإلكتروني أولاً.")
                    return

                with st.spinner("جاري إضافتك لقائمة اجتماع الأحد..."):
                    try:
                        meetings_data_all = portal_data.get_meetings_data()
                        sun_info = portal_data.get_meeting_info(meetings_data_all, "الأحد")
                        if sun_info is None:
                            st.error("⚠️ لم يتم العثور على إعدادات اجتماع الأحد في الملف الرئيسي.")
                            return

                        sun_sheet_id = str(sun_info["Target Sheet ID"]).strip()
                        reg_result = portal_data.register_member_email(
                            sun_sheet_id, registered_email, baghdad_tz
                        )

                        st.session_state["sun_eligibility_passed"] = False
                        st.session_state["checked_email"] = ""

                        if isinstance(reg_result, dict) and reg_result.get("already_exists"):
                            st.session_state["sun_flash_success"] = (
                                "✅ أنت مسجل مسبقاً في اجتماع الأحد! "
                                "يمكنك الدخول مباشرة وقت الاجتماع من تبويب «دخول الاجتماع»."
                            )
                            st.rerun()
                        else:
                            st.session_state["reg_popup_data"] = {
                                "meetingTitle": portal_config.MEETING_SCHEDULES["الأحد"]["title"],
                                "dayName": "الأحد",
                                "nextDate": sun_open_dt.strftime("%Y-%m-%d"),
                                "email": registered_email,
                                "refTimeText": portal_config.build_ref_time_text("الأحد"),
                            }
                            st.rerun()
                    except Exception as exc:
                        st.error(f"خطأ أثناء إضافة البيانات: {exc}")

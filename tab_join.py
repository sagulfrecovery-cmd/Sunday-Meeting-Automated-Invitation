import time

import streamlit as st

import portal_config
import portal_data
import portal_ui


def _render_self_delete_section(baghdad_tz):
    """Render the highlighted red collapsible self-delete account zone."""
    # Display any post-delete Removal Log warning persisted across rerun
    if st.session_state.get("delete_warning_msg"):
        st.warning(st.session_state.pop("delete_warning_msg"))

    st.markdown("<div class='delete-zone-marker' style='margin-top: 14px;'></div>", unsafe_allow_html=True)
    with st.expander("🗑️ إلغاء التسجيل ومسح الحساب نهائياً", expanded=False):
        st.markdown(
            """
        <div class="delete-zone-inside" style="background-color: #fffbeb; padding: 12px 15px; border-radius: 8px; border-right: 4px solid #f59e0b; text-align: right; margin-bottom: 14px;">
            <div style="color: #92400e; font-size: 14px; line-height: 1.6;">
                <b>⚠️ تنبيه:</b> استخدامك لهذا الخيار سيؤدي إلى <b>مسح بريدك الإلكتروني بشكل فوري ونهائي</b> من كافة سجلاتنا (قائمة الأربعاء وقائمة الأحد)، ولن تتمكن من دخول الاجتماعات القادمة إلا بعد إعادة التسجيل كعضو جديد.
            </div>
        </div>
        """,
            unsafe_allow_html=True,
        )

        delete_email = (
            st.text_input(
                "أدخل بريدك الإلكتروني المراد حذفه:",
                placeholder="example@email.com",
                key="delete_email_input",
            )
            .strip()
            .lower()
        )
        confirm_delete = st.checkbox(
            "أؤكد رغبتي الأكيدة في مسح بياناتي نهائياً من سجلات البوابة.",
            key="confirm_del_chk",
        )

        overlay_placeholder = st.empty()

        if st.button("🗑️ حذف حسابي الآن", type="secondary", use_container_width=True, key="execute_delete_btn"):
            if not delete_email:
                st.error("يرجى إدخال البريد الإلكتروني الذي ترغب في حذفه.")
            elif not confirm_delete:
                st.error("يرجى تفعيل خيار التأكيد (وضع علامة صح) لتنفيذ الحذف.")
            else:
                portal_ui.render_delete_loading_overlay(overlay_placeholder)

                try:
                    result = portal_data.delete_email_from_all_meetings(delete_email, baghdad_tz)

                    if result["deleted_from_any"]:
                        if result["warnings"]:
                            st.session_state["delete_warning_msg"] = " | ".join(result["warnings"])

                        portal_ui.render_delete_success_overlay(overlay_placeholder)
                        time.sleep(3.5)
                        st.rerun()
                    else:
                        overlay_placeholder.empty()
                        st.info("💡 لم نعثر على هذا البريد الإلكتروني في سجلاتنا. قد يكون غير مسجل أو تم حذفه مسبقاً.")

                except Exception as exc:
                    overlay_placeholder.empty()
                    st.error(f"حدث خطأ أثناء محاولة الاتصال بقاعدة البيانات: {exc}")


def render(time_state, baghdad_tz, is_testing=False):
    """Render Tab 1: Meeting Entry Gate and Self-Delete Account Section."""
    gate_status = time_state["gate_status"]
    weekday = time_state["weekday"]
    today_date_str = time_state["today_date_str"]

    if gate_status == "CLOSED":
        st.info(
            "🕒 **قاعة الاجتماع مغلقة حالياً.** يُفتح الدخول قبل موعد الاجتماع مباشرة كما هو موضح في العدّاد بالأعلى.\n\n"
            "إذا لم تكن مسجلاً بعد، يمكنك التسجيل الآن من تبويب **«التسجيل للأربعاء (المفتوح)»**."
        )
    else:
        data_loaded_successfully = False
        meetings_data = None
        available_meetings = []

        try:
            meetings_data = portal_data.get_meetings_data()
            if not meetings_data.empty and "Meeting Day" in meetings_data.columns:
                available_meetings = [str(x).strip() for x in meetings_data["Meeting Day"].tolist()]
            data_loaded_successfully = True
        except Exception as exc:
            st.error(f"خطأ أثناء جلب البيانات: {exc}")

        if data_loaded_successfully:
            selected_meeting = "الأحد" if weekday == 6 else "الأربعاء"
            if is_testing:
                selected_meeting = st.radio(
                    "اختر الاجتماع (وضع الاختبار):",
                    options=["الأحد", "الأربعاء"],
                    horizontal=True,
                    key="test_radio",
                )

            # Reset stage 1 if meeting switched in test mode
            if (
                "verified_meeting" in st.session_state
                and st.session_state["verified_meeting"] != selected_meeting
            ):
                st.session_state["trap_stage_1_passed"] = False

            # Phase 3 hook: special closed-room notice (returns None in Phase 1)
            room_notice = portal_data.get_active_room_notice(meetings_data, selected_meeting, today_date_str)
            if room_notice:
                st.warning(room_notice.get("message", "قاعة Zoom الاعتيادية مغلقة لهذه الليلة."))
            elif selected_meeting not in available_meetings:
                st.error(f"⚠️ لم يتم العثور على إعدادات اجتماع **{selected_meeting}**.")
            else:
                if gate_status == "REJOIN_ONLY":
                    st.warning(
                        f"⏳ **اجتماع {selected_meeting} (إعادة دخول فقط):** انتهت فترة التسجيل الأولى؛ "
                        "البوابة متاحة الآن فقط لمن أثبت حضوره اليوم وانقطع اتصاله."
                    )
                else:
                    st.markdown(
                        f"""
                    <div style="background-color: #fef2f2; padding: 12px 15px; border-radius: 8px; border-right: 4px solid #dc2626; margin-bottom: 14px;">
                        <div style="color: #991b1b; font-weight: 800; font-size: 15px;">
                            📌 اجتماع اليوم: {selected_meeting} &nbsp;|&nbsp; ⚠️ تُغلق القاعة تماماً بعد {portal_config.ROOM_LOCK_MINUTES} دقيقة من البداية
                        </div>
                    </div>
                    """,
                        unsafe_allow_html=True,
                    )

                user_email = (
                    st.text_input(
                        "البريد الإلكتروني المسجل:",
                        placeholder="example@email.com",
                        value=st.session_state.get("verified_email", ""),
                        key="join_email_input",
                    )
                    .strip()
                    .lower()
                )

                if "verified_email" in st.session_state and user_email != st.session_state["verified_email"]:
                    st.session_state["trap_stage_1_passed"] = False

                if "today_attendees" not in st.session_state:
                    st.session_state["today_attendees"] = set()

                if not st.session_state.get("trap_stage_1_passed", False):
                    if gate_status == "OPEN_NEW":
                        pledge = st.checkbox(
                            "🤝 أتعهد بصدق وأمانة أمام نفسي وتجاه زمالتي، أنني أسجل الآن بنية الحضور الفعلي للاجتماع في وقته المحدد.",
                            key="pledge_chk",
                        )
                        btn_text = "تسجيل الحضور والانتقال للقاعة"
                    else:
                        pledge = True
                        btn_text = "التحقق والعودة للاجتماع (Re-join)"

                    if pledge:
                        if st.button(btn_text, type="primary", use_container_width=True, key="verify_btn"):
                            if not user_email:
                                st.warning("يرجى إدخال البريد الإلكتروني.")
                            else:
                                with st.spinner("جاري التحقق..."):
                                    try:
                                        meeting_info = portal_data.get_meeting_info(meetings_data, selected_meeting)
                                        target_id = str(meeting_info["Target Sheet ID"]).strip()
                                        zoom_link = str(meeting_info["Zoom Link"]).strip()

                                        if gate_status == "REJOIN_ONLY":
                                            is_verified = False
                                            if user_email in st.session_state.get("today_attendees", set()):
                                                is_verified = True
                                            else:
                                                todays_attendees = portal_data.get_todays_attendees(
                                                    target_id, today_date_str
                                                )
                                                if user_email in todays_attendees:
                                                    is_verified = True

                                            if is_verified:
                                                st.session_state["trap_stage_1_passed"] = True
                                                st.session_state["zoom_link"] = zoom_link
                                                st.session_state["is_rejoin"] = True
                                                st.session_state["verified_email"] = user_email
                                                st.session_state["verified_meeting"] = selected_meeting
                                                st.rerun()
                                            else:
                                                st.error("❌ عذراً، لم نجد تسجيل حضور لك اليوم قبل إغلاق البوابة.")
                                        else:
                                            is_registered = False
                                            cached_emails = portal_data.get_cached_registered_emails(target_id)
                                            if user_email in cached_emails:
                                                is_registered = True
                                            else:
                                                live_emails = portal_data.get_live_registered_emails(target_id)
                                                if user_email in live_emails:
                                                    is_registered = True
                                                    portal_data.get_cached_registered_emails.clear()

                                            if is_registered:
                                                st.session_state["trap_stage_1_passed"] = True
                                                st.session_state["zoom_link"] = zoom_link
                                                st.session_state["is_rejoin"] = False
                                                st.session_state["verified_email"] = user_email
                                                st.session_state["verified_meeting"] = selected_meeting
                                                st.session_state["target_id"] = target_id
                                                st.rerun()
                                            else:
                                                if selected_meeting == "الأربعاء":
                                                    st.error(
                                                        "❌ بريدك الإلكتروني غير مسجل في قائمة الأربعاء. "
                                                        "يرجى التسجيل أولاً من تبويب «التسجيل للأربعاء (المفتوح)»."
                                                    )
                                                else:
                                                    st.error(
                                                        "❌ بريدك الإلكتروني غير مسجل في قائمة الأحد. "
                                                        "يرجى التحقق من أهليتك في تبويب «التسجيل للأحد (المغلق)»."
                                                    )

                                    except Exception as exc:
                                        st.error(f"حدث خطأ: {exc}")
                    else:
                        st.caption("💡 ضع علامة (✓) على التعهد أعلاه لتفعيل زر الدخول.")

                if st.session_state.get("trap_stage_1_passed", False):
                    st.markdown("---")
                    if st.session_state.get("is_rejoin", False):
                        st.success("✅ مرحباً بعودتك! تم التحقق من تسجيلك المسبق.")
                    else:
                        st.success("✅ تم التحقق بنجاح! اضغط الزر الأخضر للدخول إلى قاعة (Zoom):")

                    if st.button(
                        "🚀 الدخول المباشر لقاعة Zoom",
                        type="primary",
                        use_container_width=True,
                        key="direct_entry_btn",
                    ):
                        zoom_link = st.session_state["zoom_link"]
                        user_email_to_record = st.session_state["verified_email"]

                        if not st.session_state.get("is_rejoin", False):
                            with st.spinner("جاري تأكيد دخولك للقاعة..."):
                                try:
                                    target_id = st.session_state["target_id"]
                                    portal_data.record_attendance_checkin(
                                        target_id, user_email_to_record, baghdad_tz
                                    )
                                    st.session_state["today_attendees"].add(user_email_to_record)
                                    st.session_state["is_rejoin"] = True
                                except Exception as exc:
                                    st.error(f"حدث خطأ أثناء الاتصال بقاعدة البيانات: {exc}")

                        st.markdown(
                            f"""
                        <meta http-equiv="refresh" content="0; url={zoom_link}">
                        <script>
                            window.top.location.href = "{zoom_link}";
                        </script>
                        """,
                            unsafe_allow_html=True,
                        )

                        st.info("⏳ جاري فتح قاعة Zoom، يرجى الانتظار...")
                        st.link_button("🔗 اضغط هنا إذا لم يفتح Zoom تلقائياً", zoom_link, use_container_width=True)
                        st.caption(
                            "💡 ملاحظة لمستخدمي الموبايل فقط: إذا فتحت البوابة من داخل تطبيق الإيميل ولم يفتح Zoom تلقائياً، "
                            "اضغط (⋮) بالأعلى واختر «فتح في المتصفح» واستخدم متصفح جوجل كروم (Chrome) حصراً."
                        )

    _render_self_delete_section(baghdad_tz)
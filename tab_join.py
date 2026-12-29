import html
import json
import time

import streamlit as st

import portal_config
import portal_data
import portal_ui


def _detect_platform_label(url):
    """Return a clean platform label based on the meeting URL (Zoom, Google Meet, or generic)."""
    low = str(url or "").strip().lower()
    if "zoom.us" in low:
        return "Zoom"
    if "meet.google.com" in low:
        return "Google Meet"
    return "قاعة الاجتماع"


def _is_valid_http_url(url):
    low = str(url or "").strip().lower()
    return low.startswith("https://") or low.startswith("http://")


def _reset_join_verification():
    """Clear staged verification keys when switching meeting, email, or session mode."""
    st.session_state["trap_stage_1_passed"] = False
    for k in ("active_meeting_link", "zoom_link", "is_rejoin", "verified_key", "target_id", "is_parallel_entry"):
        st.session_state.pop(k, None)


def _render_self_delete_section(baghdad_tz):
    """Render the highlighted red collapsible self-delete account zone."""
    if st.session_state.get("delete_warning_msg"):
        st.warning(st.session_state.pop("delete_warning_msg"))

    st.markdown("<div class='delete-zone-marker' style='margin-top: 14px;'></div>", unsafe_allow_html=True)
    with st.expander("🗑️ إلغاء التسجيل ومسح الحساب نهائياً", expanded=False):
        st.markdown(
            """
        <div class="delete-zone-inside" style="background-color: #fffbeb; padding: 12px 15px; border-radius: 8px; border-right: 4px solid #f59e0b; text-align: right; margin-bottom: 14px;">
            <div style="color: #92400e; font-size: 14px; line-height: 1.6;">
                <b>⚠️ تنبيه:</b> استخدامك لهذا الخيار سيؤدي إلى <b>مسح بريدك الإلكتروني بشكل فوري ونهائي</b> من كافة سجلاتنا (قائمة الأربعاء وقائمة الأحد)، وإلغاء أي حجز قادم في بوتقة التعافي، ولن تتمكن من دخول الاجتماعات القادمة إلا بعد إعادة التسجيل كعضو جديد.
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
    """Render Tab 1: Meeting Entry Gate (Crucible/Parallel-aware) and Self-Delete Account Section."""
    gate_status = time_state["gate_status"]
    weekday = time_state["weekday"]
    today_date_str = time_state["today_date_str"]

    if gate_status == "CLOSED":
        st.info(
            "🕒 **قاعة الاجتماع مغلقة حالياً.** يُفتح الدخول قبل موعد الاجتماع مباشرة كما هو موضح في العدّاد بالأعلى.\n\n"
            "إذا لم تكن مسجلاً بعد، يمكنك التسجيل الآن من تبويب **«التسجيل للأربعاء (المفتوح)»**."
        )
        _render_self_delete_section(baghdad_tz)
        return

    try:
        meetings_data = portal_data.get_meetings_data()
        available_meetings = (
            [str(x).strip() for x in meetings_data["Meeting Day"].tolist()]
            if not meetings_data.empty and "Meeting Day" in meetings_data.columns
            else []
        )
    except Exception as exc:
        st.error(f"خطأ أثناء جلب البيانات: {exc}")
        _render_self_delete_section(baghdad_tz)
        return

    selected_meeting = "الأحد" if weekday == 6 else "الأربعاء"
    if is_testing:
        selected_meeting = st.radio(
            "اختر الاجتماع (وضع الاختبار):",
            options=["الأحد", "الأربعاء"],
            horizontal=True,
            key="test_radio",
        )

    if selected_meeting not in available_meetings:
        st.error(f"⚠️ لم يتم العثور على إعدادات اجتماع **{selected_meeting}**.")
        _render_self_delete_section(baghdad_tz)
        return

    meeting_info = portal_data.get_meeting_info(meetings_data, selected_meeting)
    if meeting_info is None:
        st.error(f"⚠️ تعذر قراءة إعدادات اجتماع **{selected_meeting}**.")
        _render_self_delete_section(baghdad_tz)
        return

    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    if not target_id or target_id.lower() == "nan":
        st.error(f"⚠️ معرّف شيت اجتماع **{selected_meeting}** غير مضبوط في الملف الرئيسي.")
        _render_self_delete_section(baghdad_tz)
        return

    links = portal_data.resolve_meeting_links(meeting_info)
    active_meeting_link = links["main_link"]
    is_parallel_mode = False
    schedule_title = ""
    schedule_reading = ""

    # Check Schedule for special Sunday sessions (CRUCIBLE / CANCELLED) or display today's topic
    if selected_meeting == "الأحد":
        room_notice = None
        try:
            room_notice = portal_data.get_active_room_notice(meetings_data, selected_meeting, today_date_str)
        except Exception as exc:
            st.warning(
                f"⚠️ تعذر التحقق من جدول جلسات الأحد مؤقتاً ({exc}). "
                "يمكنك إعادة تحديث الصفحة، أو المتابعة للاجتماع الاعتيادي أدناه."
            )

        if room_notice:
            session_type = room_notice.get("session_type", "")

            if session_type == "CANCELLED":
                st.info(room_notice.get("message", "اجتماع الأحد ملغى لهذا الأسبوع مع إعفاء تام من الغياب."))
                _render_self_delete_section(baghdad_tz)
                return

            if session_type == "CRUCIBLE":
                st.warning(room_notice.get("message", "الليلة موعد «بوتقة التعافي» الشهرية المغلقة."))

                if not room_notice.get("allow_parallel", True):
                    st.info(
                        "🤝 **اقتراح لأعضاء الأحد غير المسجّلين في البوتقة:** "
                        "يمكنكم استثمار وقت الاجتماع في مكالمة تعافٍ مع الموجّه أو أحد رفاق الزمالة، "
                        "أو كتابة جرد شخصي للخطوة الأولى أو العاشرة، أو حضور اجتماع مفتوح آخر من اجتماعات الزمالة.\n\n"
                        "📩 *للمؤكدين في البوتقة: يرجى الدخول عبر روابط Google Meet المُرسلة إلى بريدكم الإلكتروني.*"
                    )
                    _render_self_delete_section(baghdad_tz)
                    return

                parallel_link = str(room_notice.get("parallel_link", "")).strip()
                if not _is_valid_http_url(parallel_link):
                    st.error(
                        "⚠️ الاجتماع الموازي مفعّل، لكن رابط **Parallel Meeting Link** غير مضبوط "
                        "أو غير صالح في الملف الرئيسي لاجتماع الأحد. يرجى إبلاغ السكرتارية."
                    )
                    _render_self_delete_section(baghdad_tz)
                    return

                is_parallel_mode = True
                active_meeting_link = parallel_link
                st.info(
                    "🤝 **الاجتماع الموازي المفتوح لبقية أعضاء الأحد:** "
                    "إذا لم تكن مسجّلاً في البوتقة، يمكنك تسجيل حضورك أدناه للدخول مع إخوتك للقراءة والمشاركة في نفس الموعد.\n\n"
                    "📩 *أما الأعضاء المؤكدون في «بوتقة التعافي»، فيرجى الدخول مباشرة عبر روابط Google Meet المُرسلة إلى بريدكم الإلكتروني.*"
                )
        else:
            try:
                sched_entry = portal_data.get_schedule_entry(target_id, today_date_str)
                if sched_entry:
                    schedule_title = sched_entry.get("Display_Title", "")
                    schedule_reading = sched_entry.get("Reading_Details", "")
            except Exception:
                pass

    if not _is_valid_http_url(active_meeting_link):
        st.error(
            f"⚠️ رابط قاعة اجتماع **{selected_meeting}** غير مضبوط أو غير صالح في الملف الرئيسي. "
            "يرجى إبلاغ السكرتارية."
        )
        _render_self_delete_section(baghdad_tz)
        return

    platform_label = _detect_platform_label(active_meeting_link)
    verified_key = (selected_meeting, today_date_str, is_parallel_mode, active_meeting_link)

    if st.session_state.get("verified_key") and st.session_state.get("verified_key") != verified_key:
        _reset_join_verification()

    # Header Banner
    if gate_status == "REJOIN_ONLY":
        rejoin_label = "الاجتماع الموازي (الأحد)" if is_parallel_mode else f"اجتماع {selected_meeting}"
        st.warning(
            f"⏳ **{rejoin_label} (إعادة دخول فقط):** انتهت فترة التسجيل الأولى؛ "
            "البوابة متاحة الآن فقط لمن أثبت حضوره اليوم وانقطع اتصاله."
        )
    elif is_parallel_mode:
        st.markdown(
            f"""
        <div style="background-color: #ecfdf5; padding: 12px 15px; border-radius: 8px; border-right: 4px solid #16a34a; margin-bottom: 14px;">
            <div style="color: #166534; font-weight: 800; font-size: 15px;">
                🤝 اجتماع الأحد الموازي (قراءة ومشاركة مفتوحة لأعضاء الأحد) &nbsp;|&nbsp; ⚠️ تُغلق البوابة بعد {portal_config.ROOM_LOCK_MINUTES} دقيقة
            </div>
        </div>
        """,
            unsafe_allow_html=True,
        )
    else:
        title_suffix = f" — {html.escape(schedule_title)}" if schedule_title else ""
        reading_html = (
            f"<div style='color: #7f1d1d; font-size: 13.5px; margin-top: 4px;'>📖 {html.escape(schedule_reading)}</div>"
            if schedule_reading
            else ""
        )
        st.markdown(
            f"""
        <div style="background-color: #fef2f2; padding: 12px 15px; border-radius: 8px; border-right: 4px solid #dc2626; margin-bottom: 14px;">
            <div style="color: #991b1b; font-weight: 800; font-size: 15px;">
                📌 اجتماع اليوم: {html.escape(selected_meeting)}{title_suffix} &nbsp;|&nbsp; ⚠️ تُغلق القاعة تماماً بعد {portal_config.ROOM_LOCK_MINUTES} دقيقة من البداية
            </div>
            {reading_html}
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
        _reset_join_verification()

    if "session_attendees" not in st.session_state or not isinstance(st.session_state["session_attendees"], dict):
        st.session_state["session_attendees"] = {}
    attendee_bucket = f"{selected_meeting}:{today_date_str}"
    if attendee_bucket not in st.session_state["session_attendees"]:
        st.session_state["session_attendees"][attendee_bucket] = set()

    if not st.session_state.get("trap_stage_1_passed", False):
        if gate_status == "OPEN_NEW":
            pledge_text = (
                "🤝 أتعهد بصدق وأمانة أمام نفسي وتجاه زمالتي، أنني أسجل الآن بنية الحضور الفعلي للاجتماع الموازي في وقته المحدد."
                if is_parallel_mode
                else "🤝 أتعهد بصدق وأمانة أمام نفسي وتجاه زمالتي، أنني أسجل الآن بنية الحضور الفعلي للاجتماع في وقته المحدد."
            )
            pledge = st.checkbox(pledge_text, key="pledge_chk")
            btn_text = "تسجيل الحضور والانتقال للاجتماع الموازي" if is_parallel_mode else "تسجيل الحضور والانتقال للقاعة"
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
                            if gate_status == "REJOIN_ONLY":
                                is_verified = user_email in st.session_state["session_attendees"][attendee_bucket]
                                if not is_verified:
                                    todays_attendees = portal_data.get_todays_attendees(target_id, today_date_str)
                                    is_verified = user_email in todays_attendees

                                if is_verified:
                                    st.session_state["trap_stage_1_passed"] = True
                                    st.session_state["active_meeting_link"] = active_meeting_link
                                    st.session_state["is_rejoin"] = True
                                    st.session_state["verified_email"] = user_email
                                    st.session_state["verified_meeting"] = selected_meeting
                                    st.session_state["verified_key"] = verified_key
                                    st.session_state["target_id"] = target_id
                                    st.session_state["is_parallel_entry"] = is_parallel_mode
                                    st.rerun()
                                else:
                                    st.error("❌ عذراً، لم نجد تسجيل حضور لك اليوم قبل إغلاق البوابة.")
                            else:
                                cached_emails = portal_data.get_cached_registered_emails(target_id)
                                is_registered = user_email in cached_emails
                                if not is_registered:
                                    live_emails = portal_data.get_live_registered_emails(target_id)
                                    if user_email in live_emails:
                                        is_registered = True
                                        portal_data.get_cached_registered_emails.clear()

                                if is_registered:
                                    st.session_state["trap_stage_1_passed"] = True
                                    st.session_state["active_meeting_link"] = active_meeting_link
                                    st.session_state["is_rejoin"] = False
                                    st.session_state["verified_email"] = user_email
                                    st.session_state["verified_meeting"] = selected_meeting
                                    st.session_state["verified_key"] = verified_key
                                    st.session_state["target_id"] = target_id
                                    st.session_state["is_parallel_entry"] = is_parallel_mode
                                    st.rerun()
                                elif selected_meeting == "الأربعاء":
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
        entry_url = st.session_state.get("active_meeting_link", active_meeting_link)
        entry_platform = _detect_platform_label(entry_url)
        entry_is_parallel = bool(st.session_state.get("is_parallel_entry", is_parallel_mode))

        if st.session_state.get("is_rejoin", False):
            st.success("✅ مرحباً بعودتك! تم التحقق من تسجيلك المسبق.")
        elif entry_is_parallel:
            st.success(f"✅ تم التحقق بنجاح! اضغط الزر الأخضر للدخول إلى **الاجتماع الموازي** ({entry_platform}):")
        else:
            st.success(f"✅ تم التحقق بنجاح! اضغط الزر الأخضر للدخول إلى قاعة ({entry_platform}):")

        btn_label = (
            f"🚀 الدخول المباشر للاجتماع الموازي ({entry_platform})"
            if entry_is_parallel
            else f"🚀 الدخول المباشر لقاعة {entry_platform}"
        )

        if st.button(btn_label, type="primary", use_container_width=True, key="direct_entry_btn"):
            user_email_to_record = st.session_state["verified_email"]
            checkin_recorded = st.session_state.get("is_rejoin", False)

            if not checkin_recorded:
                with st.spinner("جاري تأكيد دخولك للقاعة..."):
                    try:
                        portal_data.record_attendance_checkin(
                            st.session_state["target_id"], user_email_to_record, baghdad_tz
                        )
                        st.session_state["session_attendees"][attendee_bucket].add(user_email_to_record)
                        st.session_state["is_rejoin"] = True
                    except Exception as exc:
                        st.warning(f"⚠️ تعذر حفظ سجل الحضور مؤقتاً ({exc})، يمكنك الدخول للقاعة الآن.")

            safe_url_attr = html.escape(entry_url, quote=True)
            safe_url_js = json.dumps(entry_url)
            st.markdown(
                f"""
            <meta http-equiv="refresh" content="0; url={safe_url_attr}">
            <script>
                window.top.location.href = {safe_url_js};
            </script>
            """,
                unsafe_allow_html=True,
            )

            st.info(f"⏳ جاري فتح {entry_platform}، يرجى الانتظار...")
            st.link_button(f"🔗 اضغط هنا إذا لم يفتح {entry_platform} تلقائياً", entry_url, use_container_width=True)
            st.caption(
                "💡 ملاحظة لمستخدمي الموبايل فقط: إذا فتحت البوابة من داخل تطبيق الإيميل ولم يُفتح الرابط تلقائياً، "
                "اضغط (⋮) بالأعلى واختر «فتح في المتصفح» واستخدم متصفح جوجل كروم (Chrome) حصراً."
            )

    _render_self_delete_section(baghdad_tz)

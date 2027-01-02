import html

import streamlit as st

import portal_config
import portal_data


# ==========================================
# 🎨 SCOPED ENTRY BUTTON & NOTICE STYLING
# ==========================================
def _inject_join_css():
    """Inject RTL-friendly entry button and status card styles (light & dark mode safe)."""
    st.markdown(
        """
<style>
    .join-room-btn {
        display: block;
        width: 100%;
        box-sizing: border-box;
        text-align: center;
        text-decoration: none !important;
        background: linear-gradient(135deg, #16a34a 0%, #15803d 100%);
        color: #ffffff !important;
        font-size: 16.5px;
        font-weight: 800;
        padding: 14px 18px;
        border-radius: 12px;
        margin: 10px 0 12px 0;
        box-shadow: 0 4px 12px rgba(22, 163, 74, 0.28);
        transition: transform 0.12s ease, box-shadow 0.12s ease;
    }
    .join-room-btn:hover {
        transform: translateY(-1px);
        box-shadow: 0 6px 16px rgba(22, 163, 74, 0.36);
        color: #ffffff !important;
    }
    .join-room-btn.is-parallel {
        background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
        box-shadow: 0 4px 12px rgba(37, 99, 235, 0.28);
    }
    .join-room-btn.is-parallel:hover {
        box-shadow: 0 6px 16px rgba(37, 99, 235, 0.36);
    }
    .join-notice-box {
        direction: rtl;
        text-align: right;
        border-radius: 11px;
        padding: 13px 15px;
        margin: 8px 0 14px 0;
        line-height: 1.7;
        font-size: 14.5px;
    }
    .join-notice-crucible {
        background: rgba(234, 88, 12, 0.10);
        border: 1px solid rgba(234, 88, 12, 0.35);
        border-right: 5px solid #ea580c;
        color: var(--text-color);
    }
    .join-notice-cancelled {
        background: rgba(220, 38, 38, 0.10);
        border: 1px solid rgba(220, 38, 38, 0.35);
        border-right: 5px solid #dc2626;
        color: var(--text-color);
    }
    div[data-testid="stElementContainer"]:has(.danger-delete-marker) + div[data-testid="stElementContainer"] .stButton button,
    div.element-container:has(.danger-delete-marker) + div.element-container .stButton button {
        background-color: #dc2626 !important;
        color: #ffffff !important;
        border-color: #dc2626 !important;
        font-weight: 800 !important;
    }
    div[data-testid="stElementContainer"]:has(.danger-delete-marker) + div[data-testid="stElementContainer"] .stButton button:hover,
    div.element-container:has(.danger-delete-marker) + div.element-container .stButton button:hover {
        background-color: #b91c1c !important;
        border-color: #b91c1c !important;
    }
</style>
""",
        unsafe_allow_html=True,
    )


def _render_room_link_button(room_url, button_label, is_parallel=False):
    """Render a prominent, HTML-escaped room entry CTA button."""
    safe_url = html.escape(str(room_url).strip(), quote=True)
    safe_label = html.escape(str(button_label).strip())
    extra_cls = " is-parallel" if is_parallel else ""
    st.markdown(
        f'<a class="join-room-btn{extra_cls}" href="{safe_url}" target="_blank" rel="noopener noreferrer">{safe_label}</a>',
        unsafe_allow_html=True,
    )


# ==========================================
# 🧭 TIME-STATE & MEMBERSHIP HELPERS
# ==========================================
def _detect_active_meeting_day(time_state):
    """Safely determine whether Sunday ('الأحد') or Wednesday ('الأربعاء') is currently active."""
    for key in ("active_meeting_day", "current_meeting_day", "meeting_day"):
        val = str(time_state.get(key, "")).strip()
        if val in ("الأحد", "الأربعاء"):
            return val

    gate_status = str(time_state.get("gate_status", "")).strip().upper()
    if "SUN" in gate_status or "الأحد" in gate_status:
        return "الأحد"
    if "WED" in gate_status or "الأربعاء" in gate_status:
        return "الأربعاء"

    now_dt = time_state.get("now")
    if now_dt is not None and hasattr(now_dt, "weekday"):
        if now_dt.weekday() == 6:
            return "الأحد"
        if now_dt.weekday() == 2:
            return "الأربعاء"

    nxt = str(time_state.get("next_meeting_day_name", "الأربعاء")).strip()
    return nxt if nxt in ("الأحد", "الأربعاء") else "الأربعاء"


def _is_rejoin_only_window(time_state, selected_meeting, is_testing=False):
    """Return True if the main 20-minute entry gate has closed and only Re-join is active."""
    if is_testing:
        return False

    gate_status = str(time_state.get("gate_status", "")).strip().upper()
    if "REJOIN" in gate_status:
        return True

    now_dt = time_state.get("now")
    today_str = str(time_state.get("today_date_str", "")).strip()
    if now_dt is None:
        return False

    open_key = "sun_open_dt" if selected_meeting == "الأحد" else "wed_open_dt"
    close_key = "sun_close_dt" if selected_meeting == "الأحد" else "wed_close_dt"
    open_dt = time_state.get(open_key)
    close_dt = time_state.get(close_key)
    if open_dt is not None and close_dt is not None:
        if open_dt.strftime("%Y-%m-%d") == today_str and now_dt > close_dt:
            return True
    return False


def _is_valid_http_url(url):
    low = str(url or "").strip().lower()
    return low.startswith("https://") or low.startswith("http://")


def _is_member_registered(target_sheet_id, clean_email):
    """Quota-friendly registration check: cached list first, live fallback only on cache miss."""
    cached = portal_data.get_cached_registered_emails(target_sheet_id)
    if portal_data.is_email_in_list(clean_email, cached):
        return True
    live = portal_data.get_live_registered_emails(target_sheet_id)
    if portal_data.is_email_in_list(clean_email, live):
        portal_data.get_cached_registered_emails.clear()
        return True
    return False


def _is_confirmed_in_tonights_crucible(sun_sheet_id, clean_email, today_date_str):
    """Fail-safe check whether clean_email has a CONFIRMED booking for tonight's Crucible."""
    try:
        bookings = portal_data.get_crucible_bookings_records(sun_sheet_id)
        target_canon = portal_data.canonicalize_email(clean_email)
        for b in bookings:
            if (
                b.get("Crucible_Date") == today_date_str
                and str(b.get("Status", "")).strip().upper() == "CONFIRMED"
                and portal_data.canonicalize_email(b.get("Email", "")) == target_canon
            ):
                return True
    except Exception:
        return False
    return False


# ==========================================
# 🚪 MEETING ENTRY GATE (MAIN RENDER)
# ==========================================
def render(time_state, baghdad_tz, is_testing=False, show_self_delete=True, on_navigate=None):
    """
    Render the active meeting check-in & entry gate:
      - Honors CANCELLED gate closure (Wednesday & Sunday) with automatic absence exemption notice.
      - Honors Sunday CRUCIBLE night: cancels regular Sunday room while keeping the portal OPEN
        for today's dedicated parallel Zoom room (PARALLEL_LINK_OVERRIDE or Parallel Meeting Link),
        with a helpful heads-up for confirmed Crucible members.
      - Preserves all regular Wednesday/Sunday entry, Re-join, and unregistered-routing rules.
    """
    _inject_join_css()

    today_date_str = str(time_state.get("today_date_str", "")).strip()
    detected_day = _detect_active_meeting_day(time_state)

    if is_testing:
        default_idx = 0 if detected_day == "الأربعاء" else 1
        selected_meeting = st.radio(
            "🧪 (وضع الاختبار) اختر الاجتماع المراد اختباره:",
            options=["الأربعاء", "الأحد"],
            index=default_idx,
            horizontal=True,
            key="join_test_meeting_selector",
        )
    else:
        selected_meeting = detected_day

    is_rejoin_only = _is_rejoin_only_window(time_state, selected_meeting, is_testing=is_testing)

    try:
        meetings_data = portal_data.get_meetings_data()
    except Exception as exc:
        st.error(f"⚠️ تعذر تحميل بيانات الاجتماعات مؤقتاً: {exc}")
        if show_self_delete:
            render_self_delete_section(baghdad_tz)
        return

    meeting_info = portal_data.get_meeting_info(meetings_data, selected_meeting)
    if meeting_info is None:
        st.error(f"⚠️ تعذر العثور على إعدادات اجتماع **{selected_meeting}** في الملف الرئيسي.")
        if show_self_delete:
            render_self_delete_section(baghdad_tz)
        return

    target_sheet_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    if not target_sheet_id or target_sheet_id.lower() == "nan":
        st.error("⚠️ لم يتم ضبط معرف جدول البيانات (Target Sheet ID) لهذا الاجتماع.")
        if show_self_delete:
            render_self_delete_section(baghdad_tz)
        return

    # 1. Check Schedule for CANCELLED or Sunday CRUCIBLE special room routing
    room_notice = None
    try:
        room_notice = portal_data.get_active_room_notice(meetings_data, selected_meeting, today_date_str)
    except Exception:
        room_notice = None

    is_crucible_night = False
    is_parallel_room = False

    if room_notice:
        notice_type = str(room_notice.get("session_type", "")).strip().upper()
        notice_msg = str(room_notice.get("message", "")).strip()

        # Full cancellation (holidays/emergencies) -> Gate completely closed
        if notice_type == "CANCELLED":
            st.error(notice_msg)
            if show_self_delete:
                render_self_delete_section(baghdad_tz)
            return

        # Sunday Crucible night -> Regular room cancelled; portal stays OPEN only for dedicated parallel Zoom room
        if notice_type == "CRUCIBLE":
            is_crucible_night = True
            allow_parallel = bool(room_notice.get("allow_parallel", False))
            parallel_link = str(room_notice.get("parallel_link", "")).strip()

            st.warning(notice_msg)

            if not allow_parallel:
                if show_self_delete:
                    render_self_delete_section(baghdad_tz)
                return

            if not _is_valid_http_url(parallel_link):
                st.error(
                    "⚠️ القاعة الموازية مفعّلة الليلة، لكن **رابط Zoom المخصّص لهذا اليوم** لم يُضبط بعد من قِبل الإدارة. "
                    "يُرجى المحاولة بعد قليل أو التواصل مع خدمة الاجتماع."
                )
                if show_self_delete:
                    render_self_delete_section(baghdad_tz)
                return

            room_url = parallel_link
            is_parallel_room = True

    if not is_crucible_night:
        links = portal_data.resolve_meeting_links(meeting_info)
        room_url = str(links.get("main_link", "")).strip()
        if not _is_valid_http_url(room_url):
            st.error("⚠️ لم يتم ضبط رابط القاعة لهذا الاجتماع في الملف الرئيسي.")
            if show_self_delete:
                render_self_delete_section(baghdad_tz)
            return

    # 2. Clear header matching regular vs Crucible parallel room
    if is_parallel_room:
        st.markdown("#### 🤝 دخول القاعة المخصّصة لليلة البوتقة (الاجتماع الموازي — Zoom)")
        if is_rejoin_only:
            st.info(
                "🔄 **نافذة إعادة الدخول فقط:** مضى أكثر من 20 دقيقة على بداية القاعة الموازية؛ "
                "يمكن فقط لمن سجّل حضوره مسبقاً الليلة إعادة الدخول (وجميع أعضاء الأحد معفيّون من الغياب الليلة)."
            )
        else:
            st.caption(
                "لأعضاء اجتماع الأحد غير المسجّلين في «بوتقة التعافي»: أدخل بريدك المسجّل للدخول مباشرة إلى قاعة Zoom المخصّصة لليوم."
            )
    else:
        meeting_label = "اجتماع الأحد (المغلق)" if selected_meeting == "الأحد" else "اجتماع الأربعاء (المفتوح)"
        st.markdown(f"#### 🚪 الدخول المباشر — {meeting_label}")
        if is_rejoin_only:
            st.info(
                "🔄 **نافذة إعادة الدخول (Re-join):** أُغلقت البوابة أمام الدخول الجديد بعد مرور 20 دقيقة؛ "
                "يمكن فقط للأعضاء الذين سجّلوا حضورهم اليوم إعادة الدخول إذا انقطع الاتصال."
            )
        else:
            st.caption("أدخل بريدك الإلكتروني المسجّل لدينا لتسجيل حضورك والانتقال مباشرة إلى قاعة الاجتماع.")

    # 3. Email verification & entry form
    user_email = (
        st.text_input(
            "البريد الإلكتروني المسجّل:",
            placeholder="example@email.com",
            key=f"join_email_input_{selected_meeting}",
        )
        .strip()
        .lower()
    )

    submit_label = (
        "🔄 التحقق وإعادة الدخول"
        if is_rejoin_only
        else (
            "🤝 الدخول إلى القاعة المخصّصة (الاجتماع الموازي)"
            if is_parallel_room
            else "✅ تسجيل الحضور والحصول على رابط القاعة"
        )
    )

    if st.button(submit_label, type="primary", use_container_width=True, key=f"join_submit_btn_{selected_meeting}"):
        if not user_email:
            st.warning("يرجى إدخال بريدك الإلكتروني أولاً.")
        elif not portal_data.is_valid_email_format(user_email):
            st.warning("يرجى إدخال صيغة بريد إلكتروني صحيحة (مثل: name@example.com).")
        else:
            with st.spinner("جاري التحقق من تسجيلك..."):
                try:
                    registered = _is_member_registered(target_sheet_id, user_email)
                except Exception as exc:
                    st.error(f"⚠️ تعذر التحقق من سجل التسجيل مؤقتاً: {exc}")
                    registered = None

            if registered is None:
                pass
            elif not registered:
                st.session_state.pop("join_verified_access", None)
                if selected_meeting == "الأحد":
                    st.error(
                        "❌ هذا البريد غير مسجّل في **اجتماع الأحد (المغلق)**.\n\n"
                        "للانضمام إلى اجتماع الأحد، يجب التسجيل أولاً في اجتماع الأربعاء المفتوح ثم استيفاء شرط الحضور وفحص الأهلية."
                    )
                    if callable(on_navigate):
                        c1, c2 = st.columns(2)
                        with c1:
                            if st.button(
                                "🔒 فحص أهليتي والتسجيل للأحد",
                                use_container_width=True,
                                key="join_unreg_go_sun",
                            ):
                                on_navigate("sunday", prefill_email=user_email)
                        with c2:
                            if st.button(
                                "📝 التسجيل للأربعاء (المفتوح)",
                                use_container_width=True,
                                key="join_unreg_go_wed_from_sun",
                            ):
                                on_navigate("wednesday", prefill_email=user_email)
                else:
                    st.error(
                        "❌ هذا البريد غير مسجّل في **اجتماع الأربعاء (المفتوح)** بعد.\n\n"
                        "يمكنك التسجيل خلال ثوانٍ ثم العودة مباشرة للدخول إلى القاعة."
                    )
                    if callable(on_navigate):
                        if st.button(
                            "📝 التسجيل الآن في اجتماع الأربعاء (المفتوح)",
                            type="primary",
                            use_container_width=True,
                            key="join_unreg_go_wed",
                        ):
                            on_navigate("wednesday", prefill_email=user_email)
            else:
                # Registered member! Check Re-join vs Normal Check-in
                canon_email = portal_data.canonicalize_email(user_email)
                if is_rejoin_only:
                    try:
                        todays_attendees = portal_data.get_todays_attendees(target_sheet_id, today_date_str)
                    except Exception as exc:
                        st.error(f"⚠️ تعذر التحقق من سجل حضور اليوم مؤقتاً: {exc}")
                        todays_attendees = None

                    if todays_attendees is None:
                        pass
                    elif (user_email in todays_attendees) or (canon_email in todays_attendees):
                        confirmed_crucible = (
                            _is_confirmed_in_tonights_crucible(target_sheet_id, user_email, today_date_str)
                            if is_parallel_room
                            else False
                        )
                        st.session_state["join_verified_access"] = {
                            "email": user_email,
                            "meeting": selected_meeting,
                            "date": today_date_str,
                            "room_url": room_url,
                            "is_parallel": is_parallel_room,
                            "is_rejoin": True,
                            "newly_recorded": False,
                            "confirmed_crucible": confirmed_crucible,
                        }
                    else:
                        st.session_state.pop("join_verified_access", None)
                        extra_exempt = (
                            "\n\n✅ **تذكير:** جميع أعضاء الأحد معفيّون تماماً من احتساب الغياب في ليلة البوتقة."
                            if is_parallel_room
                            else ""
                        )
                        st.warning(
                            "⏰ **عذراً، تم إغلاق بوابة الدخول الجديد بعد مرور 20 دقيقة من بداية الاجتماع.**\n\n"
                            "لم نجد لك تسجيل حضور مسبق لهذا اليوم؛ نلقاك على خير في الاجتماع القادم بإذن الله."
                            f"{extra_exempt}"
                        )
                else:
                    try:
                        newly_recorded = portal_data.record_attendance_checkin(
                            target_sheet_id, user_email, baghdad_tz
                        )
                        confirmed_crucible = (
                            _is_confirmed_in_tonights_crucible(target_sheet_id, user_email, today_date_str)
                            if is_parallel_room
                            else False
                        )
                        st.session_state["join_verified_access"] = {
                            "email": user_email,
                            "meeting": selected_meeting,
                            "date": today_date_str,
                            "room_url": room_url,
                            "is_parallel": is_parallel_room,
                            "is_rejoin": False,
                            "newly_recorded": bool(newly_recorded),
                            "confirmed_crucible": confirmed_crucible,
                        }
                    except Exception as exc:
                        st.error(f"⚠️ تعذر تسجيل الحضور حالياً بسبب ضغط الاتصال: {exc}")

    # 4. Persistent verified access box (survives reruns without re-writing attendance)
    verified = st.session_state.get("join_verified_access")
    if (
        verified
        and verified.get("meeting") == selected_meeting
        and verified.get("date") == today_date_str
        and (not user_email or verified.get("email") == user_email)
    ):
        st.markdown("---")
        if verified.get("confirmed_crucible"):
            st.warning(
                "🔥 **تنبيه مهم:** بريدك مؤكَّد الليلة في **«بوتقة التعافي»**! "
                "يُرجى الدخول مباشرة عبر روابط **Google Meet** الخاصة المرسلة إلى بريدك الإلكتروني. "
                "(أما إذا كنت تفضّل حضور القاعة الموازية بدلاً منها، فيمكنك استخدام الزر أدناه)."
            )

        if verified.get("is_parallel"):
            if verified.get("is_rejoin") or not verified.get("newly_recorded"):
                st.success("✅ **أهلاً بعودتك!** تم التحقق من حضورك الليلة — يمكنك الدخول إلى القاعة الموازية مباشرة:")
            else:
                st.success(
                    "✅ **أهلاً بك!** تم تسجيل حضورك في **القاعة الموازية لليلة البوتقة** — اضغط الزر أدناه للدخول:"
                )
            _render_room_link_button(
                verified["room_url"],
                "🚀 الدخول الآن إلى قاعة Zoom المخصّصة لليلة البوتقة (الاجتماع الموازي)",
                is_parallel=True,
            )
        else:
            if verified.get("is_rejoin") or not verified.get("newly_recorded"):
                st.success("✅ **أهلاً بعودتك!** تم التحقق من حضورك اليوم — يمكنك إعادة الدخول إلى القاعة مباشرة:")
            else:
                st.success("✅ **تم تسجيل حضورك بنجاح!** أهلاً بك في زمالة الخليج — اضغط الزر أدناه للدخول:")
            _render_room_link_button(
                verified["room_url"],
                "🚀 الدخول إلى قاعة الاجتماع الآن",
                is_parallel=False,
            )

    if show_self_delete:
        render_self_delete_section(baghdad_tz)


# ==========================================
# 🗑️ SELF-DELETE ACCOUNT SECTION
# ==========================================
def render_self_delete_section(baghdad_tz):
    """Render the self-service account deletion expander (logs Sunday removals automatically)."""
    _inject_join_css()
    with st.expander("🗑️ مسح الحساب وإلغاء التسجيل من الاجتماعات", expanded=False):
        st.caption(
            "إذا كنت ترغب في إيقاف استلام الدعوات وحذف بريدك الإلكتروني من سجلات اجتماعي الأربعاء والأحد، يمكنك ذلك من هنا."
        )
        st.warning(
            "⚠️ **تنبيه مهم لأعضاء اجتماع الأحد:** حذف حسابك من اجتماع الأحد يوثَّق تلقائياً، "
            "وللعودة لاحقاً إلى اجتماع الأحد سيلزمك إعادة التسجيل في اجتماع الأربعاء واستيفاء شرط حضور **4 اجتماعات أربعاء** مجدداً."
        )

        del_email = (
            st.text_input(
                "أدخل البريد الإلكتروني المراد حذفه:",
                placeholder="example@email.com",
                key="self_delete_email_input",
            )
            .strip()
            .lower()
        )
        confirm_del = st.checkbox(
            "أؤكد رغبتي في حذف بريدي الإلكتروني من سجلات التسجيل وإيقاف الدعوات.",
            value=False,
            key="self_delete_confirm_cb",
        )

        st.markdown("<div class='danger-delete-marker'></div>", unsafe_allow_html=True)
        if st.button("🗑️ تأكيد مسح الحساب نهائياً", use_container_width=True, key="self_delete_submit_btn"):
            if not del_email:
                st.warning("يرجى إدخال البريد الإلكتروني أولاً.")
            elif not portal_data.is_valid_email_format(del_email):
                st.warning("يرجى إدخال صيغة بريد إلكتروني صحيحة.")
            elif not confirm_del:
                st.warning("يرجى تحديد مربع التأكيد أعلاه قبل إتمام الحذف.")
            else:
                with st.spinner("جاري حذف السجل من جميع الاجتماعات..."):
                    try:
                        res = portal_data.delete_email_from_all_meetings(del_email, baghdad_tz)
                    except Exception as exc:
                        st.error(f"⚠️ تعذر إتمام الحذف حالياً: {exc}")
                        return

                if res.get("deleted_from_any"):
                    st.session_state.pop("join_verified_access", None)
                    st.session_state.pop("hub_lookup_result", None)
                    st.success("✅ تم حذف بريدك الإلكتروني من سجلات التسجيل بنجاح. نرجو لك كل الخير والسلامة.")
                    for w in res.get("warnings", []):
                        st.warning(f"⚠️ {w}")
                else:
                    st.info("ℹ️ لم يتم العثور على هذا البريد الإلكتروني في قوائم التسجيل الحالية.")

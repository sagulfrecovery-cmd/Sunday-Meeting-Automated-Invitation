from datetime import datetime, time as dt_time, timedelta
import html

import streamlit as st

import portal_config
import portal_data


# ==========================================
# 🧰 VALIDATION & DISPLAY HELPERS
# ==========================================
def _is_valid_email_format(email_str):
    em = str(email_str or "").strip()
    if not em or " " in em or em.count("@") != 1:
        return False
    local, domain = em.split("@", 1)
    return bool(local) and "." in domain and not domain.startswith(".") and not domain.endswith(".")


def _format_arabic_date(iso_date_str):
    parts = str(iso_date_str or "").split("-")
    if len(parts) == 3:
        try:
            return f"{int(parts[2])} / {int(parts[1])} / {int(parts[0])}"
        except ValueError:
            return iso_date_str
    return iso_date_str


def _reset_crucible_member_state():
    for k in (
        "crucible_verified_email",
        "crucible_member_status",
        "crucible_verified_sheet_id",
        "crucible_verified_date",
    ):
        st.session_state.pop(k, None)


def _render_capacity_cards(alloc, crucible_cfg):
    """Render mobile-friendly live seat availability counters."""
    max_speakers = int(crucible_cfg.get("MAX_SPEAKERS_TOTAL", 5))
    min_1y = int(crucible_cfg.get("MIN_EVALUATORS_1Y", 3))
    eff_max_6m = int(alloc["effective_max_6m"])
    max_listeners = int(crucible_cfg.get("MAX_LISTENERS", 10))

    c_1y = len(alloc["confirmed_1y"])
    c_6m = len(alloc["confirmed_6m"])
    c_spk_total = alloc["total_confirmed_speakers"]
    c_lst = len(alloc["confirmed_listeners"])
    c_fup = len(alloc["confirmed_followup"])
    c_p2 = len(alloc["p2_waitlist"])

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric(
            label="🎙️ المتحدثون (P1)",
            value=f"{c_spk_total} / {max_speakers}",
            delta=f"متاح: {alloc['speaker_seats_left_total']}",
            delta_color="normal",
        )
    with col2:
        status_6m = "مغلق (مكتمل)" if alloc["is_6m_locked"] else f"متاح: {alloc['speaker_seats_left_6m']}"
        st.metric(
            label="🎙️ مقاعد 6 أشهر+",
            value=f"{c_6m} / {eff_max_6m}",
            delta=status_6m,
            delta_color="off" if alloc["is_6m_locked"] else "normal",
        )
    with col3:
        status_lst = "مكتمل" if alloc["is_listeners_full"] else f"متاح: {alloc['listener_seats_left']}"
        st.metric(
            label="🎧 المستمعون الصامتون",
            value=f"{c_lst} / {max_listeners}",
            delta=status_lst,
            delta_color="off" if alloc["is_listeners_full"] else "normal",
        )

    quorum_note = (
        f"✅ نصاب المقيّمين (سنة+): **{c_1y} / {min_1y}**"
        if c_1y >= min_1y
        else f"📌 نصاب المقيّمين (سنة+): **{c_1y} / {min_1y}** (مطلوب {min_1y - c_1y} إضافي لنصاب التقييم)"
    )
    extra_parts = [quorum_note]
    if crucible_cfg.get("ALLOW_FOLLOWUP_TRACK", True):
        extra_parts.append(f"🔁 مسار المتابعة (أول 15 دقيقة): **{c_fup}**")
    if c_p2 > 0:
        extra_parts.append(f"⏳ احتياط الأولوية الثانية (P2): **{c_p2}**")
    st.caption(" | ".join(extra_parts))


def _render_crucible_overview_expander(crucible_cfg):
    """Collapsible brotherly summary of Crucible rules and optional guide link."""
    guide_url = str(crucible_cfg.get("CRUCIBLE_GUIDE_URL", "")).strip()
    max_speakers = int(crucible_cfg.get("MAX_SPEAKERS_TOTAL", 5))
    min_1y = int(crucible_cfg.get("MIN_EVALUATORS_1Y", 3))
    max_6m = min(int(crucible_cfg.get("MAX_SPEAKERS_6M", 2)), max(0, max_speakers - min_1y))
    max_listeners = int(crucible_cfg.get("MAX_LISTENERS", 10))
    total_main = max_speakers + max_listeners

    with st.expander("📘 ضوابط الحضور والأولوية في «بوتقة التعافي» (اقرأ قبل الحجز)", expanded=False):
        st.markdown(
            f"""
* **شرط الأهلية الأساسي:** الحجز متاح فقط للأعضاء المسجّلين والفاعلين في قائمة **اجتماع الأحد المغلق**.
* **المدة والمنصة:** ساعتان كاملتان (120 دقيقة) عبر رابطَي **Google Meet** متتاليين يُرسلان مساء يوم البوتقة إلى إيميلات المؤكدين.
* **السعة ({total_main} مقعداً أساسياً):**
  * **متحدث ومُقيّم (رصانة سنة+ وموجّه):** {min_1y} مقاعد مضمونة على الأقل (من أصل {max_speakers}) لحفظ نصاب التقييم المتبادل.
  * **متحدث (رصانة 6 أشهر+ وموجّه):** {max_6m} مقعداً كحد أقصى؛ يُغلق هذا الخيار فور اكتماله لحماية مقاعد المقيّمين.
  * **مستمع صامت (رصانة 3 أشهر+ وموجّه):** حتى {max_listeners} مقاعد مباشرة للحضور الصامت فقط (بدون قائمة احتياط).
  * **متابعة الشهر السابق:** مسار مستقل خارج الـ {total_main} مقعداً لمتحدثي الجلسة الماضية لحضور أول 15 دقيقة.
* **أولوية الحديث:** الأولوية الأولى (**P1**) لمن لم يتحدث في الشهر السابق؛ ومن تحدث الشهر الماضي يُدرج في احتياط الأولوية الثانية (**P2**) ويُرقّى تلقائياً الساعة 7:00 مساء الأحد إن بقي مقعد شاغر.
* **أمانة الـ 48 ساعة:** يظل الحجز والإلغاء متاحين هنا حتى الساعة **7:00 مساء الأحد**، لكن نرجو إشعار الإلغاء قبل 48 ساعة أخلاقياً لإتاحة الفرصة لبديل يستعد للمحاور الثمانية.
"""
        )
        if guide_url.startswith("http://") or guide_url.startswith("https://"):
            st.link_button("📖 فتح دليل بوتقة التعافي الكامل والمحاور الثمانية", guide_url, use_container_width=True)


def _get_role_pledge_text(role_code):
    pledges = {
        "SPEAKER_1Y": (
            "🤝 أُقرّ بصدق أنني أتممتُ سنة كاملة+ من الرصانة الجنسية المتواصلة ولديّ موجّه (Sponsor)، "
            "وألتزم بإعداد المحاور الثمانية، وبأمانة الإلغاء قبل 48 ساعة عند الاعتذار، وبحضور أول 15 دقيقة الشهر القادم للمتابعة."
        ),
        "SPEAKER_6M": (
            "🤝 أُقرّ بصدق أنني أتممتُ 6 أشهر+ من الرصانة الجنسية المتواصلة ولديّ موجّه (Sponsor)، "
            "وألتزم بإعداد المحاور الثمانية، وبأمانة الإلغاء قبل 48 ساعة عند الاعتذار، وبحضور أول 15 دقيقة الشهر القادم للمتابعة."
        ),
        "LISTENER": (
            "🤝 أُقرّ بصدق أنني أتممتُ 3 أشهر+ من الرصانة الجنسية المتواصلة ولديّ موجّه (Sponsor)، "
            "وألتزم بالحضور بصمت تام طوال الجلسة دون مداخلة أو تعليق."
        ),
        "FOLLOWUP": (
            "🤝 أُقرّ أنني كنتُ ضمن متحدثي جلسة بوتقة التعافي الماضية، وألتزم بحضور أول 15 دقيقة بعد الافتتاح "
            "لتقديم تقرير المتابعة السريع (3 دقائق)."
        ),
    }
    return pledges.get(role_code, "🤝 ألتزم بضوابط اجتماع بوتقة التعافي.")


# ==========================================
# 🔥 MAIN TAB RENDERER
# ==========================================
def render(time_state, baghdad_tz, is_testing=False):
    """Render Tab: Crucible Registration, Live Seat Status & Self-Cancellation."""
    now_baghdad = time_state["now"]
    today_date_str = time_state["today_date_str"]
    today_date_obj = now_baghdad.date()

    # Display persisted feedback messages cleanly across st.rerun()
    if st.session_state.get("crucible_flash_success"):
        st.success(st.session_state.pop("crucible_flash_success"))
    if st.session_state.get("crucible_flash_info"):
        st.info(st.session_state.pop("crucible_flash_info"))

    st.markdown(
        """
        <div style="background: linear-gradient(135deg, #1b365d 0%, #0f172a 100%); color: #ffffff;
                    padding: 14px 16px; border-radius: 10px; margin-bottom: 12px;
                    border-right: 5px solid #f59e0b;">
            <div style="font-size: 16.5px; font-weight: 800; margin-bottom: 4px;">
                🔥 بوتقة التعافي: تمرين مَسْك المرآة
            </div>
            <div style="font-size: 13.5px; color: #cbd5e1; line-height: 1.55;">
                اللقاء الشهري الخاص للإشراف الجماعي والمساءلة الأخوية بالمحبة — مخصص لأعضاء اجتماع الأحد الفاعلين بالتسجيل المسبق.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        meetings_data = portal_data.get_meetings_data()
        sun_info = portal_data.get_meeting_info(meetings_data, "الأحد")
    except Exception as exc:
        st.error(f"⚠️ تعذر تحميل إعدادات الاجتماعات حالياً: {exc}")
        return

    if sun_info is None:
        st.error("⚠️ لم يتم العثور على إعدادات اجتماع الأحد في الملف الرئيسي.")
        return

    sun_sheet_id = str(sun_info.get("Target Sheet ID", "")).strip()
    sun_max_abs = portal_data._parse_int(sun_info.get("Max Absences", 4), 4)
    if not sun_sheet_id or sun_sheet_id.lower() == "nan":
        st.error("⚠️ معرّف شيت اجتماع الأحد غير مضبوط.")
        return

    try:
        schedule_records = portal_data.get_sunday_schedule_records(sun_sheet_id)
        crucible_cfg = portal_data.load_crucible_config(sun_sheet_id)
    except Exception as exc:
        st.error(f"⚠️ تعذر قراءة جدول أو إعدادات بوتقة التعافي مؤقتاً: {exc}")
        return

    _render_crucible_overview_expander(crucible_cfg)

    next_crucible, prev_crucible_date = portal_data.get_upcoming_and_previous_crucible(
        schedule_records, today_date_str
    )
    if not next_crucible:
        st.info("📅 لا توجد جلسة «بوتقة تعافي» مجدولة قادماً في تبويب `Schedule` حالياً.")
        return

    crucible_date_str = next_crucible["Date"]
    crucible_date_obj = datetime.strptime(crucible_date_str, "%Y-%m-%d").date()
    hijri_str = next_crucible.get("Hijri_Date", "")
    holiday_note = next_crucible.get("Holiday_Note", "")
    display_title = next_crucible.get("Display_Title") or "اجتماع بوتقة التعافي"
    days_until = (crucible_date_obj - today_date_obj).days

    # Session Info Card (pure HTML inside unsafe_allow_html=True)
    hijri_part = f" — الموافق <b>{html.escape(hijri_str)}</b>" if hijri_str else ""
    holiday_html = (
        f"<div style='color:#92400e; background:#fffbeb; padding:6px 10px; border-radius:6px; margin-top:6px; font-size:13px;'>"
        f"🌙 <b>ملاحظة التقويم:</b> {html.escape(holiday_note)}</div>"
        if holiday_note
        else ""
    )
    st.markdown(
        f"""
        <div style="background-color: var(--secondary-background-color); border: 1px solid rgba(128,128,128,0.3);
                    border-right: 4px solid #2563eb; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px;">
            <div style="font-weight: 800; font-size: 15px; margin-bottom: 4px;">
                📅 الجلسة القادمة: {html.escape(display_title)} — الأحد {_format_arabic_date(crucible_date_str)}
            </div>
            <div style="font-size: 13.5px; opacity: 0.9;">
                🗓️ التاريخ: <code>{crucible_date_str}</code>{hijri_part} &nbsp;|&nbsp; ⏱️ المدة: ساعتان (120 دقيقة)
            </div>
            {holiday_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Check Booking Opening Window (BOOKING_OPEN_DAYS_BEFORE)
    open_days_before = int(crucible_cfg.get("BOOKING_OPEN_DAYS_BEFORE", 30))
    if days_until > open_days_before and not is_testing:
        open_date = crucible_date_obj - timedelta(days=open_days_before)
        st.info(
            f"⏳ **التسجيل لهذه الجلسة لم يُفتح بعد.**\n\n"
            f"يُفتح باب التسجيل تلقائياً قبل موعد البوتقة بـ **{open_days_before} يوماً** "
            f"(بتاريخ **{_format_arabic_date(open_date.strftime('%Y-%m-%d'))}**)."
        )
        return

    # Check 7:00 PM Baghdad cutoff on Crucible Sunday itself
    dispatch_cutoff_dt = baghdad_tz.localize(datetime.combine(crucible_date_obj, dt_time(19, 0)))
    is_dispatch_closed = (now_baghdad >= dispatch_cutoff_dt) and not is_testing

    # Load bookings & compute LIVE seat availability (include_p2_promotion=False during booking!)
    try:
        all_bookings = portal_data.get_crucible_bookings_records(sun_sheet_id)
    except Exception as exc:
        st.error(f"⚠️ تعذر تحميل قائمة الحجوزات الحالية مؤقتاً: {exc}")
        return

    date_bookings = [b for b in all_bookings if b["Crucible_Date"] == crucible_date_str]
    prev_speakers_set = portal_data.get_previous_crucible_confirmed_speakers(all_bookings, prev_crucible_date)
    alloc = portal_data.evaluate_crucible_allocation(
        date_bookings,
        prev_speakers_set=prev_speakers_set,
        crucible_cfg=crucible_cfg,
        include_p2_promotion=is_dispatch_closed,
    )

    _render_capacity_cards(alloc, crucible_cfg)

    if is_dispatch_closed:
        st.warning(
            "🔒 **أُغلق باب الحجز والإلغاء لجلسة الليلة عند الساعة 7:00 مساءً بتوقيت بغداد.**\n\n"
            "يمكنك إدخال بريدك أدناه للاستعلام عن حالة مقعدك. إذا كان مقعدك مؤكداً، ستصلك روابط Google Meet عبر البريد الإلكتروني."
        )
    elif 0 <= days_until < 2:
        st.caption("⚠️ تذكير أخوي: تبقى أقل من 48 ساعة على الجلسة؛ نرجو مراعاة أمانة التحضير والإلغاء لإتاحة الفرصة للبديل.")

    st.markdown("---")

    # Reset verified state if Crucible date changed
    if (
        st.session_state.get("crucible_verified_date")
        and st.session_state.get("crucible_verified_date") != crucible_date_str
    ):
        _reset_crucible_member_state()

    # Step 1: Member Email Verification
    st.markdown("##### 1️⃣ التحقق من عضوية اجتماع الأحد")
    user_email = (
        st.text_input(
            "أدخل بريدك الإلكتروني المسجل في اجتماع الأحد:",
            placeholder="example@email.com",
            key="crucible_email_input",
        )
        .strip()
        .lower()
    )

    if st.session_state.get("crucible_verified_email") and user_email != st.session_state["crucible_verified_email"]:
        _reset_crucible_member_state()

    if st.button("🔍 التحقق من الأهلية وعرض حالتي", type="primary", use_container_width=True, key="crucible_verify_btn"):
        if not user_email:
            st.warning("يرجى إدخال بريدك الإلكتروني.")
        elif not _is_valid_email_format(user_email):
            st.warning("يرجى إدخال صيغة بريد إلكتروني صحيحة (مثل: name@example.com).")
        else:
            with st.spinner("جاري التحقق من قائمة أعضاء الأحد..."):
                try:
                    member_status = portal_data.get_sunday_member_status(
                        sun_sheet_id, user_email, max_absences=sun_max_abs
                    )
                    st.session_state["crucible_verified_email"] = user_email
                    st.session_state["crucible_member_status"] = member_status
                    st.session_state["crucible_verified_sheet_id"] = sun_sheet_id
                    st.session_state["crucible_verified_date"] = crucible_date_str
                    st.rerun()
                except Exception as exc:
                    st.error(f"⚠️ تعذر التحقق من العضوية حالياً: {exc}")

    verified_email = st.session_state.get("crucible_verified_email")
    member_status = st.session_state.get("crucible_member_status")
    if not verified_email or not member_status:
        return

    # Gate on Active Sunday Membership
    if not member_status.get("registered", False):
        st.error(
            "❌ هذا البريد غير مسجل في قائمة **اجتماع الأحد المغلق**.\n\n"
            "يقتصر التسجيل في بوتقة التعافي على أعضاء اجتماع الأحد الفاعلين. "
            "يمكنك التحقق من أهليتك للانضمام للأحد من تبويب **«🔒 التسجيل للأحد (المغلق)»**."
        )
        return

    if not member_status.get("is_active", False):
        st.error(
            f"⛔ عضويتك في اجتماع الأحد موقوفة مؤقتاً بسبب بلوغ حد الغيابات "
            f"({member_status['absences']} / {member_status['max_absences']}).\n\n"
            "لتفعيل عضويتك مجدداً والتمكن من الحجز في البوتقة، يكفي حضور اجتماع الأحد المفتوح القادم عبر البوابة."
        )
        return

    # Member is Active! Show their existing active bookings for this Crucible date
    is_prev_speaker = verified_email in prev_speakers_set
    my_active_bookings = [
        b for b in date_bookings
        if b["Email"] == verified_email and b["Status"] != "CANCELLED"
    ]
    my_main_bookings = [b for b in my_active_bookings if b["Role"] in ("SPEAKER_1Y", "SPEAKER_6M", "LISTENER")]
    my_followup_bookings = [b for b in my_active_bookings if b["Role"] == "FOLLOWUP"]

    st.success(f"✅ مرحباً! عضويتك في اجتماع الأحد فعّالة (`{verified_email}`).")

    if is_prev_speaker:
        st.info(
            "🔁 **ملاحظة لمتحدث الشهر الماضي:** "
            "يُرجى حجز مسار **«متابعة الشهر السابق (أول 15 دقيقة)»** لتقديم تقرير المساءلة السريع. "
            "وإذا رغبت في التحدث مجدداً هذا الشهر، سيضعك النظام في **قائمة احتياط الأولوية الثانية (P2)** لإفساح المجال للجدد وترقيتك تلقائياً الساعة 7:00 مساء الأحد عند وجود شاغر."
        )

    # Display Current Bookings + Self-Cancellation
    if my_active_bookings:
        st.markdown("##### 📋 حجوزاتك الحالية لهذه الجلسة")
        for b in my_active_bookings:
            role_label = portal_config.CRUCIBLE_ROLE_LABELS.get(b["Role"], b["Role"])
            live_status = alloc["computed_status_by_row"].get(b["row_num"], b["Status"])
            status_label = portal_config.CRUCIBLE_STATUS_LABELS.get(live_status, live_status)
            prio_badge = (
                "الأولوية الثانية (P2 — ترقية تلقائية الساعة 7:00 مساءً عند وجود شاغر)"
                if b["Priority"] == "P2"
                else "الأولوية الأولى (P1)"
            )

            st.markdown(
                f"""
                <div style="background-color: var(--secondary-background-color); border: 1px solid rgba(128,128,128,0.35);
                            border-right: 4px solid {'#16a34a' if live_status == 'CONFIRMED' else '#f59e0b'};
                            border-radius: 8px; padding: 10px 14px; margin-bottom: 8px;">
                    <div style="font-weight: 800; font-size: 14.5px;">{html.escape(role_label)}</div>
                    <div style="font-size: 13.5px; margin-top: 4px;">
                        الحالة المتوقعة: <b>{html.escape(status_label)}</b> &nbsp;|&nbsp; {html.escape(prio_badge)}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if not is_dispatch_closed:
                with st.expander(f"❌ إلغاء هذا الحجز — {role_label}", expanded=False):
                    if b["Role"] in ("SPEAKER_1Y", "SPEAKER_6M") and days_until < 2:
                        st.warning(
                            "⚠️ بقي أقل من 48 ساعة على الجلسة؛ سيُقبل الإلغاء تقنياً لكن نرجو إشعار رفاق المجموعة عند الاضطرار."
                        )
                    confirm_cancel = st.checkbox(
                        "أؤكد رغبتي في إلغاء هذا المقعد لإتاحته لرفيق آخر.",
                        key=f"cancel_chk_{b['row_num']}",
                    )
                    if st.button(
                        "تأكيد الإلغاء الآن",
                        type="secondary",
                        use_container_width=True,
                        key=f"cancel_btn_{b['row_num']}",
                    ):
                        if not confirm_cancel:
                            st.warning("يرجى وضع علامة (✓) لتأكيد الإلغاء.")
                        else:
                            with st.spinner("جاري إلغاء الحجز..."):
                                try:
                                    cancelled_n = portal_data.cancel_crucible_booking(
                                        sun_sheet_id, crucible_date_str, verified_email, role=b["Role"]
                                    )
                                    if cancelled_n > 0:
                                        st.session_state["crucible_flash_info"] = "✅ تم إلغاء حجزك بنجاح وإتاحة المقعد للرفاق."
                                    else:
                                        st.session_state["crucible_flash_info"] = "ℹ️ الحجز ملغى مسبقاً."
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"⚠️ تعذر إلغاء الحجز مؤقتاً: {exc}")

    if is_dispatch_closed:
        return

    # Step 2: New Booking Form (allows Main track if none active, and/or Follow-up track if none active)
    allow_followup = bool(crucible_cfg.get("ALLOW_FOLLOWUP_TRACK", True))
    can_book_main = len(my_main_bookings) == 0
    can_book_followup = allow_followup and len(my_followup_bookings) == 0

    if not can_book_main and not can_book_followup:
        st.info("✅ لديك حجز فعّال بالفعل. لتغيير المسار الأساسي، يرجى إلغاء الحجز الحالي أعلاه أولاً.")
        return

    st.markdown("---")
    st.markdown("##### 2️⃣ اختيار مسار الحجز")

    available_roles = []
    locked_notes = []

    if can_book_main:
        # 1. SPEAKER_1Y (Always open for P1 or P2 waitlist — protects minimum 3 evaluators)
        available_roles.append("SPEAKER_1Y")

        # 2. SPEAKER_6M (Locks once 2 P1 6M seats OR all 5 P1 speaker seats are filled)
        if not alloc["is_6m_locked"]:
            available_roles.append("SPEAKER_6M")
        else:
            locked_notes.append(
                f"🔒 **مسار المتحدث (6 أشهر+)** مغلق لاكتمال حصة هذه الفئة ({alloc['effective_max_6m']} مقاعد) حفاظاً على نصاب المقيّمين (سنة+)."
            )

        # 3. LISTENER (Direct 10 seats, NO waitlist)
        if not alloc["is_listeners_full"]:
            available_roles.append("LISTENER")
        else:
            locked_notes.append(
                f"🔒 **مسار المستمع الصامت (3 أشهر+)** مكتمل ({crucible_cfg['MAX_LISTENERS']} / {crucible_cfg['MAX_LISTENERS']} مقعد — بدون قائمة احتياط)."
            )

    if can_book_followup:
        available_roles.append("FOLLOWUP")

    for note in locked_notes:
        st.caption(note)

    if not available_roles:
        st.warning("😔 جميع مسارات الحجز المتاحة لك مكتملة حالياً لهذه الجلسة.")
        return

    selected_role = st.radio(
        "اختر صفتك في الجلسة:",
        options=available_roles,
        format_func=lambda r: portal_config.CRUCIBLE_ROLE_LABELS.get(r, r),
        key="crucible_role_radio",
    )

    # Preview expected priority & status for selected role
    if selected_role in ("SPEAKER_1Y", "SPEAKER_6M"):
        if is_prev_speaker:
            st.warning(
                "⏳ لأنك تحدثت في البوتقة السابقة، سيُسجَّل طلبك في **قائمة احتياط الأولوية الثانية (P2)**؛ "
                "وسيُرقّى تلقائياً الساعة 7:00 مساء الأحد إذا بقي مقعد شاغر."
            )
        elif alloc["is_speakers_full"]:
            st.warning(
                "⏳ مقاعد المتحدثين الخمسة ممتلئة حالياً؛ سيُسجَّل طلبك في **قائمة الاحتياط (P1)** "
                "وسيُرقّى تلقائياً في حال اعتذار أحد المتحدثين قبل الساعة 7:00 مساء الأحد."
            )
        else:
            st.success("✅ يوجد مقعد متاح حالياً — سيُحجز مقعدك كـ **مؤكد (P1)** فوراً.")
    elif selected_role == "LISTENER":
        st.success(f"✅ يوجد **{alloc['listener_seats_left']}** مقعد متاح للمستمعين الصامتين — سيُحجز مقعدك كـ **مؤكد** فوراً.")
    elif selected_role == "FOLLOWUP":
        st.info("🔁 مسار المتابعة مستقل خارج الـ 15 مقعداً — سيصلك رابط الساعة الأولى لحضور أول 15 دقيقة.")

    member_name = st.text_input(
        "الاسم الأول أو اللقب داخل الجلسة (اختياري — لحماية المجهولية):",
        placeholder="مثلاً: أبو فلان أو اسمك الأول فقط",
        max_chars=50,
        key="crucible_member_name",
    ).strip()

    pledge_ok = st.checkbox(_get_role_pledge_text(selected_role), key=f"crucible_role_pledge_{selected_role}")

    if st.button("✅ تثبيت الحجز في بوتقة التعافي", type="primary", use_container_width=True, key="crucible_submit_btn"):
        if not pledge_ok:
            st.warning("يرجى تأكيد الإقرار بوضع علامة (✓) أعلاه قبل تثبيت الحجز.")
            return

        with st.spinner("جاري التحقق المباشر من المقاعد وتثبيت حجزك..."):
            try:
                # Re-fetch LIVE bookings to eliminate race conditions between concurrent members
                live_all = portal_data.get_live_crucible_bookings_records(sun_sheet_id)
                live_date_bookings = [b for b in live_all if b["Crucible_Date"] == crucible_date_str]
                live_prev_speakers = portal_data.get_previous_crucible_confirmed_speakers(live_all, prev_crucible_date)
                live_alloc = portal_data.evaluate_crucible_allocation(
                    live_date_bookings,
                    prev_speakers_set=live_prev_speakers,
                    crucible_cfg=crucible_cfg,
                    include_p2_promotion=False,
                )

                # Guard against duplicate active bookings on double-click / multi-tab
                live_mine = [
                    b for b in live_date_bookings
                    if b["Email"] == verified_email and b["Status"] != "CANCELLED"
                ]
                if selected_role == "FOLLOWUP" and any(b["Role"] == "FOLLOWUP" for b in live_mine):
                    st.warning("ℹ️ لديك حجز فعّال بالفعل في مسار المتابعة لهذه الجلسة.")
                    return
                if selected_role != "FOLLOWUP" and any(b["Role"] in ("SPEAKER_1Y", "SPEAKER_6M", "LISTENER") for b in live_mine):
                    st.warning("ℹ️ لديك حجز أساسي فعّال بالفعل لهذه الجلسة. قم بإلغائه أولاً لتغيير مسارك.")
                    return

                # Final live capacity enforcement
                if selected_role == "LISTENER" and live_alloc["is_listeners_full"]:
                    st.error("😔 عذراً، اكتمل آخر مقعد للمستمعين الصامتين للتو (لا توجد قائمة احتياط للمستمعين).")
                    portal_data.get_crucible_bookings_records.clear()
                    return

                if selected_role == "SPEAKER_6M" and live_alloc["is_6m_locked"]:
                    st.error("🔒 عذراً، اكتملت حصة متحدثي (6 أشهر+) للتو حفاظاً على نصاب المقيّمين (سنة+).")
                    portal_data.get_crucible_bookings_records.clear()
                    return

                # Compute exact Priority & Initial Status
                if selected_role in ("SPEAKER_1Y", "SPEAKER_6M"):
                    if verified_email in live_prev_speakers:
                        computed_priority = "P2"
                        computed_status = "WAITLIST"
                    else:
                        computed_priority = "P1"
                        computed_status = "WAITLIST" if live_alloc["is_speakers_full"] else "CONFIRMED"
                else:
                    computed_priority = "P1"
                    computed_status = "CONFIRMED"

                portal_data.submit_crucible_booking(
                    target_sheet_id=sun_sheet_id,
                    crucible_date=crucible_date_str,
                    email=verified_email,
                    member_name=member_name,
                    role=selected_role,
                    priority=computed_priority,
                    status=computed_status,
                    notes="",
                    baghdad_tz=baghdad_tz,
                )

                if computed_status == "CONFIRMED":
                    st.session_state["crucible_flash_success"] = (
                        f"🎉 تم تثبيت حجزك بنجاح كـ **{portal_config.CRUCIBLE_ROLE_LABELS[selected_role]}** "
                        f"لجلسة الأحد **{_format_arabic_date(crucible_date_str)}**. "
                        "ستصلك روابط Google Meet مساء يوم البوتقة عبر البريد الإلكتروني."
                    )
                else:
                    st.session_state["crucible_flash_info"] = (
                        f"⏳ تم تسجيل طلبك في **قائمة الاحتياط ({computed_priority})** لجلسة **{_format_arabic_date(crucible_date_str)}**. "
                        "سيقوم النظام بترقيتك تلقائياً وإرسال الروابط مساء الأحد الساعة 7:00 في حال توفر مقعد شاغر."
                    )
                st.rerun()
            except Exception as exc:
                st.error(f"⚠️ حدث خطأ أثناء حفظ الحجز: {exc}")

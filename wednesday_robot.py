import html
import re

import gspread
import pandas as pd

import config
import templates
import utils


_SCHEDULE_TAB_NAME = "Schedule"


# ==========================================
# 📅 SCHEDULE READER, CLASSIFIER & CANCELLATION TEMPLATE
# ==========================================
def _normalize_arabic(text):
    """Normalize Arabic letters, diacritics, and whitespace for reliable matching."""
    cleaned = str(text or "").strip()
    cleaned = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", cleaned)
    cleaned = cleaned.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    cleaned = cleaned.replace("ة", "ه").replace("ى", "ي")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _classify_wednesday_session(session_type_raw, display_title="", reading_details=""):
    """
    Map Wednesday Schedule Session_Type / title text into a clean Run Log session code:
    CANCELLED, STEP_WORKSHOP, WHITE_BOOK, BIG_BOOK, SPECIAL, or REGULAR.
    """
    raw_upper = str(session_type_raw or "").strip().upper()
    norm_type = _normalize_arabic(session_type_raw)
    norm_combined = _normalize_arabic(f"{session_type_raw} {display_title}")

    if raw_upper in ("CANCELLED", "CANCELED") or "ملغى" in norm_combined or "ملغي" in norm_combined:
        return "CANCELLED"
    if raw_upper in ("STEP_WORKSHOP", "WORKSHOP") or "ورشه الخطوات" in norm_combined or "ورشه" in norm_type:
        return "STEP_WORKSHOP"
    if raw_upper == "WHITE_BOOK" or "الكتاب الابيض" in norm_combined:
        return "WHITE_BOOK"
    if raw_upper == "BIG_BOOK" or "الكتاب الكبير" in norm_combined:
        return "BIG_BOOK"
    if raw_upper == "SPECIAL" or "جلسه خاصه" in norm_combined or "خاصه" in norm_type:
        return "SPECIAL"
    return "REGULAR"


def _row_matches_iso_date(raw_date_val, target_date_str):
    """Return True if a sheet cell date value matches target_date_str ('YYYY-MM-DD')."""
    raw = str(raw_date_val or "").strip()
    if not raw:
        return False
    if raw[:10] == target_date_str:
        return True
    parsed_dt = utils.parse_baghdad_dt(raw)
    return bool(parsed_dt and parsed_dt.strftime("%Y-%m-%d") == target_date_str)


def _build_cancellation_notice_email(meeting_name, day_name, date_str, sched_entry):
    """Build a clean RTL HTML cancellation notice draft for eligible members."""
    display_title = str(sched_entry.get("display_title", "")).strip() or "اجتماع ملغى"
    reading_details = str(sched_entry.get("reading_details", "")).strip()
    holiday_note = str(sched_entry.get("holiday_note", "")).strip()
    hijri_date = str(sched_entry.get("hijri_date", "")).strip()

    esc_name = html.escape(meeting_name)
    esc_day = html.escape(day_name)
    esc_date = html.escape(date_str)
    esc_title = html.escape(display_title)
    esc_details = html.escape(reading_details)
    esc_holiday = html.escape(holiday_note)
    esc_hijri = html.escape(hijri_date)

    date_line = f"{esc_date} ({esc_hijri})" if esc_hijri else esc_date
    holiday_row = (
        f'<div style="margin-top:8px;font-size:14px;color:#065f46;font-weight:700;">🌙 المناسبة: {esc_holiday}</div>'
        if esc_holiday
        else ""
    )
    details_row = (
        f'<div style="margin-top:8px;font-size:14px;color:#334155;line-height:1.7;">📝 <b>التفاصيل:</b> {esc_details}</div>'
        if esc_details
        else ""
    )

    subject = f"⏸️ إشعار إلغاء {meeting_name} اليوم ({date_str}) — إعفاء تام من الغياب"
    body_html = f"""
<div dir="rtl" style="direction:rtl;text-align:right;font-family:Tahoma,Arial,sans-serif;max-width:600px;margin:0 auto;color:#0f172a;line-height:1.8;">
  <div style="background:#fef2f2;border:1px solid #fecaca;border-right:5px solid #dc2626;border-radius:10px;padding:16px 18px;margin-bottom:14px;">
    <div style="font-size:18px;font-weight:800;color:#991b1b;margin-bottom:6px;">⏸️ {esc_title}</div>
    <div style="font-size:14.5px;color:#1e293b;">
      الإخوة والأخوات الأعزاء في <b>زمالة الخليج</b>،<br>
      نحيطكم علماً بأن <b>{esc_name}</b> المقرر اليوم ({esc_day} — <b>{date_line}</b>) <b>ملغى لهذا الأسبوع</b>، وستبقى قاعة الدخول مغلقة اليوم.
    </div>
    {holiday_row}
    {details_row}
  </div>
  <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-right:5px solid #16a34a;border-radius:10px;padding:14px 16px;margin-bottom:14px;font-size:14px;color:#14532d;">
    ✅ <b>إعفاء تام من الغياب:</b> جميع الأعضاء المسجلين معفيّون تلقائياً من احتساب الغياب لهذا الأسبوع، ولن يتأثر سجل الحضور أو العضوية لأي عضو.
  </div>
  <div style="font-size:14px;color:#334155;">
    نلقاكم على خير في الاجتماع القادم بإذن الله.<br>
    <b>مع خالص التحية،<br>خدمة زمالة الخليج</b>
  </div>
</div>
""".strip()
    return subject, body_html


def _lookup_wednesday_schedule_entry(target_db, target_date_str, policy):
    """
    Single-source-of-truth lookup for a Wednesday date:
      1) Primary: Read flat 'Schedule' tab by header name (header-safe get_all_values).
      2) Fallback: ONLY if 'Schedule' tab does not exist (WorksheetNotFound), fall back
         to legacy policy['topic_tab'] ('Meetings').
    """
    try:
        sched_tab = utils.safe_execute(
            lambda: target_db.worksheet(_SCHEDULE_TAB_NAME),
            label=f"open Wednesday {_SCHEDULE_TAB_NAME} tab",
        )
        sched_values = utils.safe_execute(
            lambda: sched_tab.get_all_values(),
            label=f"read Wednesday {_SCHEDULE_TAB_NAME} values",
        )
    except gspread.exceptions.WorksheetNotFound:
        sched_values = None

    if sched_values is not None:
        if len(sched_values) >= 2:
            headers = [str(h).strip() for h in sched_values[0]]
            idx_map = {h: i for i, h in enumerate(headers)}

            def _cell(row_vals, col_name):
                idx = idx_map.get(col_name)
                return str(row_vals[idx]).strip() if idx is not None and idx < len(row_vals) else ""

            if "Date" in idx_map:
                for row_vals in sched_values[1:]:
                    if not _row_matches_iso_date(_cell(row_vals, "Date"), target_date_str):
                        continue

                    raw_type = _cell(row_vals, "Session_Type")
                    display_title = _cell(row_vals, "Display_Title") or raw_type
                    reading_details = _cell(row_vals, "Reading_Details")
                    holiday_note = _cell(row_vals, "Holiday_Note")
                    hijri_date = _cell(row_vals, "Hijri_Date")

                    if display_title and reading_details and reading_details not in display_title:
                        combined_topic = f"{display_title} — {reading_details}"
                    else:
                        combined_topic = display_title or reading_details

                    session_type = _classify_wednesday_session(raw_type, display_title, reading_details)
                    return {
                        "found": bool(combined_topic or session_type == "CANCELLED"),
                        "source": _SCHEDULE_TAB_NAME,
                        "missing_tab": False,
                        "topic": combined_topic,
                        "session_type": session_type,
                        "display_title": display_title,
                        "reading_details": reading_details,
                        "holiday_note": holiday_note,
                        "hijri_date": hijri_date,
                    }

        return {
            "found": False,
            "source": _SCHEDULE_TAB_NAME,
            "missing_tab": False,
            "topic": "",
            "session_type": "REGULAR",
            "display_title": "",
            "reading_details": "",
            "holiday_note": "",
            "hijri_date": "",
        }

    # Fallback: legacy 'Meetings' tab (only when 'Schedule' tab is absent)
    topic_tab_name = policy.get("topic_tab", "Meetings")
    try:
        meet_tab = utils.safe_execute(
            lambda: target_db.worksheet(topic_tab_name),
            label=f"open legacy {topic_tab_name} tab",
        )
        meet_values = utils.safe_execute(
            lambda: meet_tab.get_all_values(),
            label=f"read legacy {topic_tab_name} values",
        )
    except gspread.exceptions.WorksheetNotFound:
        return {
            "found": False,
            "source": topic_tab_name,
            "missing_tab": True,
            "topic": "",
            "session_type": "REGULAR",
            "display_title": "",
            "reading_details": "",
            "holiday_note": "",
            "hijri_date": "",
        }

    for row in meet_values[1:]:
        if row and len(row) >= 2 and _row_matches_iso_date(row[0], target_date_str):
            meeting_topic = str(row[1]).strip()
            session_type = _classify_wednesday_session(meeting_topic)
            if meeting_topic or session_type == "CANCELLED":
                return {
                    "found": True,
                    "source": topic_tab_name,
                    "missing_tab": False,
                    "topic": meeting_topic,
                    "session_type": session_type,
                    "display_title": meeting_topic,
                    "reading_details": "",
                    "holiday_note": "",
                    "hijri_date": "",
                }
            break

    return {
        "found": False,
        "source": topic_tab_name,
        "missing_tab": False,
        "topic": "",
        "session_type": "REGULAR",
        "display_title": "",
        "reading_details": "",
        "holiday_note": "",
        "hijri_date": "",
    }


def _read_table_header_safe(ws, label):
    """
    Read a worksheet using get_all_values() into a DataFrame while tracking each column's
    true 1-based sheet index (immune to blank or duplicate extra columns).
    Returns (df, col_1based_map).
    """
    values = utils.safe_execute(lambda: ws.get_all_values(), label=label)
    if not values or len(values) < 2:
        return pd.DataFrame(), {}

    raw_headers = [str(h).strip() for h in values[0]]
    seen = set()
    keep_cols = []
    col_1based_map = {}

    for idx, hdr in enumerate(raw_headers):
        if not hdr or hdr in seen:
            continue
        seen.add(hdr)
        keep_cols.append((idx, hdr))
        col_1based_map[hdr] = idx + 1

    if not keep_cols:
        return pd.DataFrame(), {}

    rows = []
    for row_vals in values[1:]:
        row_dict = {}
        has_any = False
        for idx, hdr in keep_cols:
            val = row_vals[idx] if idx < len(row_vals) else ""
            if str(val).strip():
                has_any = True
            row_dict[hdr] = val
        if has_any:
            rows.append(row_dict)

    return pd.DataFrame(rows, columns=[hdr for _, hdr in keep_cols]), col_1based_map


# ==========================================
# 🛠️ WEDNESDAY MAINTENANCE (120-DAY LOG CLEANUP ONLY)
# ==========================================
def run_maintenance(client, meeting_info, baghdad_ctx):
    """Clean attendance logs older than 120 days for Wednesday (no 90-day member deletion)."""
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    if not target_id:
        return

    try:
        target_db = utils.open_spreadsheet_safe(client, target_id)
        try:
            utils.safe_execute(
                lambda: target_db.worksheet(config.REGISTRATION_TAB_NAME),
                label="maintenance check Registration",
            )
        except gspread.exceptions.WorksheetNotFound:
            return  # Silent skip in maintenance; daily operations send Fail-Fast alerts

        utils.cleanup_old_attendance_logs(target_db, baghdad_ctx["now"])
    except Exception as exc:
        print(f"⚠️ Wednesday maintenance error on {target_id}: {exc}")


# ==========================================
# 📩 WEDNESDAY INVITATION DRAFTS (INVITE DAY)
# ==========================================
def run_invites(client, master_spreadsheet, meeting_info, baghdad_ctx):
    """Prepare Wednesday Gmail invitation (or cancellation notice) drafts from Schedule and send admin report."""
    today_str = baghdad_ctx["today_str"]
    today_name = baghdad_ctx["today_name"]

    meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
    meeting_day = str(meeting_info.get("Meeting Day", today_name)).strip()
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    policy = config.get_meeting_policy(meeting_day)

    max_abs = int(meeting_info.get("Max Absences", policy["default_max_absences"]))
    invite_method = str(meeting_info.get("Invite Method", "BCC")).strip()
    utc_time_str = str(meeting_info.get("Meeting Time UTC", policy["default_utc_time"])).strip() or policy["default_utc_time"]

    # Idempotency guard: prevent duplicate drafts if cron retries or runs twice
    if utils.has_completed_run(master_spreadsheet, today_str, meeting_day, "INVITE"):
        print(f"⏭️ Skipping Wednesday invites for {meeting_name} ({today_str}): already completed in Run Log.")
        return

    try:
        target_db = utils.open_spreadsheet_safe(client, target_id)
    except Exception:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "لا يمكن الوصول للملف (قد يكون محذوفاً أو غير مصرح به)",
            "تأكد من وجود الملف وصلاحيات حساب الخدمة (GCP).",
        )
        return

    try:
        reg_tab = utils.safe_execute(
            lambda: target_db.worksheet(config.REGISTRATION_TAB_NAME),
            label="open Registration tab",
        )
        reg_df, _ = _read_table_header_safe(reg_tab, label="read Registration values")
    except gspread.exceptions.WorksheetNotFound:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "لم يتم العثور على شيت (Registration).",
            "يرجى التأكد من اسم شيت التسجيل وأن يكون مطابقاً حرفياً لـ Registration",
        )
        return

    # Read today's schedule entry (Schedule first, legacy Meetings fallback)
    sched_entry = _lookup_wednesday_schedule_entry(target_db, today_str, policy)
    if sched_entry["missing_tab"]:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            f"لم يتم العثور على شيت ({_SCHEDULE_TAB_NAME}) أو الشيت الاحتياطي ({sched_entry['source']}).",
            f"يرجى التأكد من وجود تبويب ({_SCHEDULE_TAB_NAME}) أو ({sched_entry['source']}) في ملف الاجتماع.",
        )
        return

    if not sched_entry["found"]:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            f"لم يتم العثور على موضوع لاجتماع اليوم ({today_str}) في شيت {sched_entry['source']}.",
            f"يرجى إضافة تاريخ اليوم والموضوع المقابل له في جدول {sched_entry['source']}.",
        )
        return

    session_type = sched_entry["session_type"]
    meeting_topic = sched_entry["topic"]

    valid_emails, warned_emails, suspended_emails = [], [], []
    if not reg_df.empty:
        email_col = utils.resolve_column_name(reg_df.columns, "email")
        abs_col = utils.resolve_column_name(reg_df.columns, "absences")
        if not email_col:
            utils.send_halt_alert(
                meeting_name,
                target_id,
                "لم يتم العثور على عمود البريد الإلكتروني (Email Address / Email) في شيت Registration.",
                "يرجى التأكد من وجود عمود بعنوان Email Address أو Email في الصف الأول من شيت Registration.",
            )
            return

        for _, row in reg_df.iterrows():
            email_addr = utils.extract_email_from_row(row, email_col)
            if not email_addr:
                continue
            absences = utils.get_safe_absences(row, abs_col)
            if absences >= max_abs:
                suspended_emails.append(email_addr)
            else:
                valid_emails.append(email_addr)
                if absences > 0:
                    warned_emails.append(email_addr)

    # Automatic Cancellation Flow: draft a cancellation notice to eligible members & notify admins
    if session_type == "CANCELLED":
        reason_line = sched_entry["reading_details"] or sched_entry["display_title"] or "اجتماع ملغى"
        holiday_line = f"\nالمناسبة: {sched_entry['holiday_note']}" if sched_entry["holiday_note"] else ""
        draft_result = {"drafted": [], "failed": [], "errors": []}

        if valid_emails:
            cancel_subject, cancel_body_html = _build_cancellation_notice_email(
                meeting_name, today_name, today_str, sched_entry
            )
            draft_result = utils.create_drafts_in_batches(
                cancel_subject,
                cancel_body_html,
                valid_emails,
                invite_method,
                is_html=True,
                static_to=config.STATIC_DRAFT_TO,
            )

        err_section = ""
        if draft_result["errors"]:
            err_lines = "\n".join([f"- {e}" for e in draft_result["errors"]])
            err_section = f"\n\n⚠️ أخطاء أثناء إنشاء مسودة الإلغاء:\n{err_lines}"

        admin_subject = f"⏸️ تم تجهيز إشعار إلغاء {meeting_name} ({today_str}) — اجتماع ملغى"
        admin_body = (
            f"مرحباً فريق الإدارة،\n\n"
            f"تم رصد أن اجتماع {meeting_name} بتاريخ ({today_str}) محدّد كـ «اجتماع ملغى» في تبويب {sched_entry['source']}.\n"
            f"التفاصيل: {reason_line}{holiday_line}\n\n"
            f"الإجراءات المتخذة تلقائياً:\n"
            f"1) لم يتم إنشاء دعوات زوم.\n"
            f"2) تم إنشاء مسودة «إشعار إلغاء الاجتماع وإعفاء الغياب» في Gmail لعدد ({len(draft_result['drafted'])}) عضواً مؤهلاً (يرجى مراجعتها وإرسالها من المسودات).\n"
            f"3) سيتم إعفاء جميع الأعضاء تلقائياً من احتساب الغياب والحذف في متابعة الغد."
            f"{err_section}\n"
        )
        utils.send_email(admin_subject, admin_body, config.ADMIN_EMAILS)

        run_status = "SUCCESS" if not draft_result["failed"] else "PARTIAL"
        utils.record_run_log(
            master_spreadsheet,
            today_str,
            meeting_day,
            meeting_name,
            "INVITE",
            session_type="CANCELLED",
            status=run_status,
            details=(
                f"CancellationDrafted={len(draft_result['drafted'])}, "
                f"Failed={len(draft_result['failed'])}, "
                f"Source={sched_entry['source']}, Reason={reason_line[:60]}"
            ),
        )
        print(
            f"⏸️ Wednesday meeting cancelled ({today_str}) — prepared cancellation notice draft for "
            f"{len(draft_result['drafted'])} eligible members."
        )
        return

    if not valid_emails:
        print(f"ℹ️ No eligible Wednesday invite recipients for {meeting_name} ({today_str}).")
        utils.record_run_log(
            master_spreadsheet,
            today_str,
            meeting_day,
            meeting_name,
            "INVITE",
            session_type=session_type,
            status="SUCCESS",
            details="No eligible recipients",
        )
        return

    print(f"🏷️ Wednesday session [{session_type}] from '{sched_entry['source']}': {meeting_topic}")
    dyn_time_html = utils.get_dynamic_time_html(utc_time_str, today_str)
    subject, body_html = templates.build_wednesday_invite(today_name, today_str, meeting_topic, dyn_time_html)

    draft_result = utils.create_drafts_in_batches(
        subject,
        body_html,
        valid_emails,
        invite_method,
        is_html=True,
        static_to=config.STATIC_DRAFT_TO,
    )

    admin_subject, admin_body = templates.build_admin_invite_report(
        meeting_name,
        today_str,
        valid_emails,
        warned_emails,
        suspended_emails,
        failure_entries=draft_result["errors"],
    )
    utils.send_email(admin_subject, admin_body, config.ADMIN_EMAILS)

    run_status = "SUCCESS" if not draft_result["failed"] else "PARTIAL"
    utils.record_run_log(
        master_spreadsheet,
        today_str,
        meeting_day,
        meeting_name,
        "INVITE",
        session_type=session_type,
        status=run_status,
        details=f"Source={sched_entry['source']}, Drafted={len(draft_result['drafted'])}, Failed={len(draft_result['failed'])}, Topic={meeting_topic[:80]}",
    )


# ==========================================
# 📊 THURSDAY FOLLOW-UP (ABSENCES & IMMEDIATE DELETION)
# ==========================================
def run_followup(client, master_spreadsheet, meeting_info, baghdad_ctx):
    """Process yesterday's Wednesday attendance, update absences, delete max-absence rows, and notify."""
    yesterday_date_str = baghdad_ctx["yesterday_date_str"]
    yesterday_name = baghdad_ctx["yesterday_name"]

    meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
    meeting_day = str(meeting_info.get("Meeting Day", yesterday_name)).strip()
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    policy = config.get_meeting_policy(meeting_day)
    max_abs = int(meeting_info.get("Max Absences", policy["default_max_absences"]))

    # Idempotency guard: prevent double absence penalties on retry
    if utils.has_completed_run(master_spreadsheet, yesterday_date_str, meeting_day, "FOLLOWUP"):
        print(f"⏭️ Skipping Wednesday follow-up for {meeting_name} ({yesterday_date_str}): already completed in Run Log.")
        return

    logged_session_type = (
        utils.get_logged_session_type(
            master_spreadsheet,
            yesterday_date_str,
            meeting_day,
            task_type="INVITE",
        )
        or ""
    ).strip().upper()

    try:
        target_db = utils.open_spreadsheet_safe(client, target_id)
    except Exception:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "تعذر فتح ملف الاجتماع أثناء فحص الغيابات.",
            "تأكد من وجود الملف وصلاحيات حساب الخدمة (GCP).",
        )
        return

    # Check yesterday's Schedule entry for cancellation protection (Schedule + Run Log backup)
    sched_entry = _lookup_wednesday_schedule_entry(target_db, yesterday_date_str, policy)
    resolved_session_type = (
        sched_entry["session_type"]
        if sched_entry["found"]
        else (logged_session_type or "REGULAR")
    )

    if resolved_session_type == "CANCELLED" or logged_session_type == "CANCELLED":
        reason_line = sched_entry["reading_details"] or sched_entry["display_title"] or "اجتماع ملغى"
        admin_subject = f"✅ إعفاء تلقائي من غيابات {meeting_name} ({yesterday_date_str}) — اجتماع ملغى"
        admin_body = (
            f"مرحباً فريق الإدارة،\n\n"
            f"نظراً لأن اجتماع {meeting_name} بتاريخ ({yesterday_date_str}) كان ملغى ({reason_line})، "
            f"تم تخطي احتساب الغيابات بالكامل ولم يتم تعديل سجل الأعضاء أو حذف أي عضو.\n"
        )
        utils.send_email(admin_subject, admin_body, config.ADMIN_EMAILS)
        utils.record_run_log(
            master_spreadsheet,
            yesterday_date_str,
            meeting_day,
            meeting_name,
            "FOLLOWUP",
            session_type="CANCELLED",
            status="SUCCESS",
            details=f"Exempted absences & removals (cancelled): {reason_line[:80]}",
        )
        print(f"⏸️ Wednesday follow-up exempted ({yesterday_date_str}): session was CANCELLED.")
        return

    try:
        reg_tab = utils.safe_execute(
            lambda: target_db.worksheet(config.REGISTRATION_TAB_NAME),
            label="open Registration tab (followup)",
        )
        reg_df, reg_col_map = _read_table_header_safe(reg_tab, label="read Registration (followup)")
    except gspread.exceptions.WorksheetNotFound:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "شيت التسجيل مفقود أثناء فحص الغيابات.",
            "مطابقة الاسم مع Registration",
        )
        return

    check_in_tab = utils.get_attendance_worksheet(target_db)
    if check_in_tab is None:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "شيت سجل الحضور (Attendance) مفقود.",
            "إنشاء الشيت أو تسميته بـ Attendance حرفياً لمنع مسح بيانات الأعضاء.",
        )
        return

    check_in_df, _ = _read_table_header_safe(check_in_tab, label="read Attendance (followup)")

    yesterday_attendees = set()
    all_historical_attendees = set()

    if not check_in_df.empty:
        att_email_col = utils.resolve_column_name(check_in_df.columns, "email")
        att_ts_col = utils.resolve_column_name(check_in_df.columns, "timestamp")

        if att_email_col:
            all_historical_attendees = set(
                check_in_df[att_email_col].astype(str).str.lower().str.strip().tolist()
            )

        if att_email_col and att_ts_col:
            for _, att_row in check_in_df.iterrows():
                ts_raw = str(att_row.get(att_ts_col, "")).strip()
                em = str(att_row.get(att_email_col, "")).strip().lower()
                if not em or em == "nan":
                    continue
                if yesterday_date_str in ts_raw:
                    yesterday_attendees.add(em)
                else:
                    parsed_ts = utils.parse_baghdad_dt(ts_raw)
                    if parsed_ts and parsed_ts.strftime("%Y-%m-%d") == yesterday_date_str:
                        yesterday_attendees.add(em)

    valid_attendees = sorted([e for e in yesterday_attendees if e and e != "nan" and "@" in e])

    absent_yesterday = []
    deleted_wednesday_emails = []
    wed_rows_to_delete = []

    if not reg_df.empty:
        reg_email_col = utils.resolve_column_name(reg_df.columns, "email")
        abs_col_name = utils.resolve_column_name(reg_df.columns, "absences")

        if not reg_email_col or not abs_col_name:
            utils.send_halt_alert(
                meeting_name,
                target_id,
                "أحد الأعمدة الأساسية مفقود في شيت Registration (البريد الإلكتروني أو الغيابات).",
                "تأكد من وجود عمود Email Address/Email وعمود Absences/الغيابات في الصف الأول.",
            )
            return

        abs_col_idx = reg_col_map[abs_col_name]
        num_rows = len(reg_df)

        cells_to_update = utils.safe_execute(
            lambda: reg_tab.range(2, abs_col_idx, num_rows + 1, abs_col_idx),
            label="fetch Absences column range",
        )

        for idx, (_, row) in enumerate(reg_df.iterrows()):
            email_addr = utils.extract_email_from_row(row, reg_email_col)
            if not email_addr:
                continue

            current_absences = utils.get_safe_absences(row, abs_col_name)
            new_absences = current_absences

            if email_addr not in yesterday_attendees:
                new_absences = current_absences + 1
                # Smart filter: only send "we miss you" if they attended at least once before
                if new_absences < max_abs and email_addr in all_historical_attendees:
                    absent_yesterday.append(email_addr)
            elif current_absences > 0:
                new_absences = 0

            cells_to_update[idx].value = new_absences

            if new_absences >= max_abs:
                deleted_wednesday_emails.append(email_addr)
                wed_rows_to_delete.append(idx + 2)

        utils.safe_execute(
            lambda: reg_tab.update_cells(cells_to_update, value_input_option="RAW"),
            label="update Wednesday Absences",
        )

        if wed_rows_to_delete:
            utils.delete_rows_bottom_up(reg_tab, wed_rows_to_delete)

    failure_entries = []

    # 1) Thank-you & 7th Tradition contribution email to all attendees
    if valid_attendees:
        contrib_subject, contrib_body = templates.build_contribution_email(yesterday_name)
        res = utils.send_bcc_in_batches(contrib_subject, contrib_body, valid_attendees, is_html=True)
        failure_entries.extend([f"[إيميل المساهمة] {e}" for e in res["errors"]])

    # 2) Immediate removal notice for members hitting max absences
    if deleted_wednesday_emails:
        rem_subject, rem_body = templates.build_wednesday_removal_email()
        res = utils.send_bcc_in_batches(rem_subject, rem_body, deleted_wednesday_emails, is_html=False)
        failure_entries.extend([f"[إشعار حذف الأربعاء] {e}" for e in res["errors"]])

    # 3) "We miss you" notice for active historical members who were absent
    if absent_yesterday:
        miss_subject, miss_body = templates.build_we_miss_you_email(yesterday_name)
        res = utils.send_bcc_in_batches(miss_subject, miss_body, absent_yesterday, is_html=False)
        failure_entries.extend([f"[رسالة نفتقدك] {e}" for e in res["errors"]])

    # 4) Admin follow-up report
    admin_subject, admin_body = templates.build_admin_followup_report(
        meeting_name,
        yesterday_name,
        valid_attendees,
        absent_yesterday,
        policy_type="immediate_delete",
        deleted_emails=deleted_wednesday_emails,
        failure_entries=failure_entries,
    )
    utils.send_email(admin_subject, admin_body, config.ADMIN_EMAILS)

    run_status = "SUCCESS" if not failure_entries else "PARTIAL"
    utils.record_run_log(
        master_spreadsheet,
        yesterday_date_str,
        meeting_day,
        meeting_name,
        "FOLLOWUP",
        session_type=resolved_session_type,
        status=run_status,
        details=f"Attended={len(valid_attendees)}, AbsentNotified={len(absent_yesterday)}, Deleted={len(deleted_wednesday_emails)}",
    )

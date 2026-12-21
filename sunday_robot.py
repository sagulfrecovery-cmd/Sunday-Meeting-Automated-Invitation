import re
from datetime import timedelta

import gspread
import pandas as pd

import config
import templates
import utils


# ==========================================
# 🏷️ SUNDAY SESSION CLASSIFIER (READY FOR PHASE 3)
# ==========================================
def _normalize_arabic(text):
    """Normalize Arabic letters and whitespace for reliable keyword matching."""
    cleaned = str(text or "").strip()
    # Remove Arabic diacritics (tashkeel) and tatweel
    cleaned = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", cleaned)
    cleaned = cleaned.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    cleaned = cleaned.replace("ة", "ه").replace("ى", "ي")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def classify_sunday_session(topic_text):
    """
    Classify today's Sunday topic into CRUCIBLE, BUSINESS, GULF_DAY, CANCELLED, or REGULAR.
    In Phase 1, this classification is logged to Run Log while routing to the standard handler.
    In Phase 3, CRUCIBLE will route directly to sunday_crucible.py.
    """
    norm_topic = _normalize_arabic(topic_text)
    for session_type, keywords in config.SUNDAY_SESSION_KEYWORDS.items():
        for kw in keywords:
            if _normalize_arabic(kw) in norm_topic:
                return session_type
    return "REGULAR"


def _format_display_date(raw_date, fallback_str):
    """Safely format YYYY-MM-DD from D9 into 'D / M / YYYY' (matching live formatting)."""
    date_val = str(raw_date).strip() if raw_date is not None and str(raw_date).strip() else fallback_str
    parts = date_val.split("-")
    if len(parts) == 3:
        try:
            return f"{int(parts[2])} / {int(parts[1])} / {int(parts[0])}"
        except ValueError:
            return date_val
    return date_val


# ==========================================
# 🛠️ SUNDAY MAINTENANCE (120-DAY LOGS + 90-DAY INACTIVE MEMBERS)
# ==========================================
def run_maintenance(client, meeting_info, baghdad_ctx):
    """Clean >120-day attendance logs and delete Sunday members inactive for >90 days at max absences."""
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    if not target_id:
        return

    meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
    meeting_day = str(meeting_info.get("Meeting Day", "الأحد")).strip()
    policy = config.get_meeting_policy(meeting_day)
    max_abs = int(meeting_info.get("Max Absences", policy["default_max_absences"]))
    today_str = baghdad_ctx["today_str"]
    now_baghdad = baghdad_ctx["now"]

    try:
        target_db = utils.open_spreadsheet_safe(client, target_id)

        # Strict Registration check (silent skip during maintenance; daily ops send Fail-Fast alerts)
        try:
            reg_tab = utils.safe_execute(
                lambda: target_db.worksheet(config.REGISTRATION_TAB_NAME),
                label="Sunday maintenance open Registration",
            )
        except gspread.exceptions.WorksheetNotFound:
            return

        # Clean >120-day attendance logs and obtain Baghdad-aware last_seen map
        last_seen = utils.cleanup_old_attendance_logs(target_db, now_baghdad)
        if last_seen is None:
            return  # Attendance tab missing; silent skip to protect member data

        if not policy.get("enable_90d_maintenance", True):
            return

        reg_records = utils.safe_execute(lambda: reg_tab.get_all_records(), label="Sunday maintenance read Registration")
        if not reg_records:
            return

        columns = list(reg_records[0].keys())
        email_col = utils.resolve_column_name(columns, "email")
        abs_col = utils.resolve_column_name(columns, "absences")
        if not email_col:
            print(f"⚠️ Sunday maintenance skipped on {target_id}: could not resolve Email column.")
            return

        cutoff_90 = now_baghdad - timedelta(days=config.MAINTENANCE_INACTIVE_MEMBER_DAYS)
        rows_to_delete = []
        deleted_maintenance_emails = []

        for i, row in enumerate(reg_records):
            em = utils.extract_email_from_row(row, email_col)
            if not em:
                continue
            absences = utils.get_safe_absences(row, abs_col)
            if absences >= max_abs:
                last_active = last_seen.get(em)
                if not last_active or last_active < cutoff_90:
                    rows_to_delete.append(i + 2)
                    if "@" in em:
                        deleted_maintenance_emails.append(em)

        if rows_to_delete:
            utils.delete_rows_bottom_up(reg_tab, rows_to_delete)

        if deleted_maintenance_emails:
            unique_deleted = sorted(list(set(deleted_maintenance_emails)))
            maint_subject, maint_body = templates.build_maintenance_removal_email(meeting_day)
            res = utils.send_bcc_in_batches(maint_subject, maint_body, unique_deleted, is_html=False)
            failure_entries = [f"[إشعار حذف الصيانة] {e}" for e in res["errors"]]

            admin_subject, admin_body = templates.build_admin_maintenance_report(
                meeting_name,
                today_str,
                unique_deleted,
                failure_entries=failure_entries,
            )
            utils.send_email(admin_subject, admin_body, config.ADMIN_EMAILS)

    except Exception as exc:
        print(f"⚠️ Sunday maintenance error on {target_id}: {exc}")


# ==========================================
# 📩 SUNDAY INVITATION DRAFTS (INVITE DAY)
# ==========================================
def run_invites(client, master_spreadsheet, meeting_info, baghdad_ctx):
    """Prepare Sunday Gmail invitation drafts from 'اجتماع اليوم' and send admin summary."""
    today_str = baghdad_ctx["today_str"]
    today_name = baghdad_ctx["today_name"]

    meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
    meeting_day = str(meeting_info.get("Meeting Day", today_name)).strip()
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    policy = config.get_meeting_policy(meeting_day)

    max_abs = int(meeting_info.get("Max Absences", policy["default_max_absences"]))
    invite_method = str(meeting_info.get("Invite Method", "BCC")).strip()
    utc_time_str = str(meeting_info.get("Meeting Time UTC", policy["default_utc_time"])).strip() or policy["default_utc_time"]

    # Idempotency guard: prevent duplicate Sunday drafts on retry
    if utils.has_completed_run(master_spreadsheet, today_str, meeting_day, "INVITE"):
        print(f"⏭️ Skipping Sunday invites for {meeting_name} ({today_str}): already completed in Run Log.")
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
            label="open Sunday Registration tab",
        )
        reg_records = utils.safe_execute(lambda: reg_tab.get_all_records(), label="read Sunday Registration records")
        reg_df = pd.DataFrame(reg_records)
    except gspread.exceptions.WorksheetNotFound:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "لم يتم العثور على شيت (Registration).",
            "يرجى التأكد من اسم شيت التسجيل وأن يكون مطابقاً حرفياً لـ Registration",
        )
        return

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

    if not valid_emails:
        print(f"ℹ️ No eligible Sunday invite recipients for {meeting_name} ({today_str}).")
        utils.record_run_log(
            master_spreadsheet,
            today_str,
            meeting_day,
            meeting_name,
            "INVITE",
            session_type="REGULAR",
            status="SUCCESS",
            details="No eligible recipients",
        )
        return

    topic_tab_name = policy.get("topic_tab", "اجتماع اليوم")
    topic_cell_ref = policy.get("topic_cell", "F9")
    date_cell_ref = policy.get("date_cell", "D9")

    try:
        sun_tab = utils.safe_execute(
            lambda: target_db.worksheet(topic_tab_name),
            label=f"open {topic_tab_name} tab",
        )
    except gspread.exceptions.WorksheetNotFound:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            f"لم يتم العثور على شيت ({topic_tab_name}).",
            f"يرجى تعديل اسم الشيت ليكون مطابقاً حرفياً لـ ({topic_tab_name}) بدون مسافات إضافية.",
        )
        return

    topic_cell = utils.safe_execute(lambda: sun_tab.acell(topic_cell_ref), label=f"read {topic_tab_name}!{topic_cell_ref}")
    topic_val = topic_cell.value if topic_cell else None
    if not topic_val or str(topic_val).strip() == "":
        utils.send_halt_alert(
            meeting_name,
            target_id,
            f"الخلية {topic_cell_ref} في شيت ({topic_tab_name}) فارغة.",
            f"يرجى إضافة موضوع الاجتماع في الخلية {topic_cell_ref}.",
        )
        return

    meeting_topic = str(topic_val).strip()
    date_cell = utils.safe_execute(lambda: sun_tab.acell(date_cell_ref), label=f"read {topic_tab_name}!{date_cell_ref}")
    raw_date = date_cell.value if date_cell else None
    display_date = _format_display_date(raw_date, today_str)

    # Classify session type (logged to Run Log now; Phase 3 will plug in Crucible dispatch here)
    session_type = classify_sunday_session(meeting_topic)
    print(f"🏷️ Sunday session classified as [{session_type}] for topic: {meeting_topic}")

    dyn_time_html = utils.get_dynamic_time_html(utc_time_str, today_str)
    subject, body_html = templates.build_sunday_invite(
        today_name,
        today_str,
        display_date,
        meeting_topic,
        dyn_time_html,
    )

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
        details=f"Drafted={len(draft_result['drafted'])}, Failed={len(draft_result['failed'])}, Topic={meeting_topic[:80]}",
    )


# ==========================================
# 📊 MONDAY FOLLOW-UP (ABSENCES & TEMPORARY SUSPENSION)
# ==========================================
def run_followup(client, master_spreadsheet, meeting_info, baghdad_ctx):
    """Process yesterday's Sunday attendance, update absences, send suspension/reminder notices."""
    yesterday_date_str = baghdad_ctx["yesterday_date_str"]
    yesterday_name = baghdad_ctx["yesterday_name"]

    meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
    meeting_day = str(meeting_info.get("Meeting Day", yesterday_name)).strip()
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    policy = config.get_meeting_policy(meeting_day)
    max_abs = int(meeting_info.get("Max Absences", policy["default_max_absences"]))

    # Idempotency guard: prevent double absence penalties on retry
    if utils.has_completed_run(master_spreadsheet, yesterday_date_str, meeting_day, "FOLLOWUP"):
        print(f"⏭️ Skipping Sunday follow-up for {meeting_name} ({yesterday_date_str}): already completed in Run Log.")
        return

    # Retrieve yesterday's logged session type safely (protects against Monday F9 rollover in Phase 3)
    logged_session_type = utils.get_logged_session_type(
        master_spreadsheet,
        yesterday_date_str,
        meeting_day,
        task_type="INVITE",
    ) or "REGULAR"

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

    try:
        reg_tab = utils.safe_execute(
            lambda: target_db.worksheet(config.REGISTRATION_TAB_NAME),
            label="open Sunday Registration tab (followup)",
        )
        reg_df = pd.DataFrame(
            utils.safe_execute(lambda: reg_tab.get_all_records(), label="read Sunday Registration (followup)")
        )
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

    check_in_df = pd.DataFrame(
        utils.safe_execute(lambda: check_in_tab.get_all_records(), label="read Sunday Attendance (followup)")
    )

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
    suspended_emails = []
    newly_suspended_emails = []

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

        abs_col_idx = reg_df.columns.get_loc(abs_col_name) + 1
        num_rows = len(reg_df)

        cells_to_update = utils.safe_execute(
            lambda: reg_tab.range(2, abs_col_idx, num_rows + 1, abs_col_idx),
            label="fetch Sunday Absences column range",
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
                suspended_emails.append(email_addr)
                if current_absences < max_abs:
                    newly_suspended_emails.append(email_addr)

        utils.safe_execute(lambda: reg_tab.update_cells(cells_to_update), label="update Sunday Absences")

    failure_entries = []

    # 1) Thank-you & 7th Tradition contribution email to all attendees
    if valid_attendees:
        contrib_subject, contrib_body = templates.build_contribution_email(yesterday_name)
        res = utils.send_bcc_in_batches(contrib_subject, contrib_body, valid_attendees, is_html=True)
        failure_entries.extend([f"[إيميل المساهمة] {e}" for e in res["errors"]])

    # 2) One-time suspension notice for members who hit max absences today
    if newly_suspended_emails:
        susp_subject, susp_body = templates.build_sunday_suspension_email(yesterday_name)
        res = utils.send_bcc_in_batches(susp_subject, susp_body, newly_suspended_emails, is_html=False)
        failure_entries.extend([f"[إشعار إيقاف الدعوات] {e}" for e in res["errors"]])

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
        policy_type="suspend_then_90d_delete",
        newly_suspended_emails=newly_suspended_emails,
        suspended_emails=suspended_emails,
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
        session_type=logged_session_type,
        status=run_status,
        details=f"Attended={len(valid_attendees)}, AbsentNotified={len(absent_yesterday)}, NewlySuspended={len(newly_suspended_emails)}",
    )
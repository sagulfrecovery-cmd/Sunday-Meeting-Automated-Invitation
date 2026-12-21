import gspread
import pandas as pd

import config
import templates
import utils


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
    """Prepare Wednesday Gmail invitation drafts and send the admin summary report."""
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
        reg_records = utils.safe_execute(lambda: reg_tab.get_all_records(), label="read Registration records")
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
        print(f"ℹ️ No eligible Wednesday invite recipients for {meeting_name} ({today_str}).")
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

    topic_tab_name = policy.get("topic_tab", "Meetings")
    try:
        meet_tab = utils.safe_execute(
            lambda: target_db.worksheet(topic_tab_name),
            label=f"open {topic_tab_name} tab",
        )
        meet_values = utils.safe_execute(lambda: meet_tab.get_all_values(), label=f"read {topic_tab_name} values")
    except gspread.exceptions.WorksheetNotFound:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            f"لم يتم العثور على شيت ({topic_tab_name}).",
            f"يرجى تعديل اسم الشيت ليكون مطابقاً حرفياً لـ ({topic_tab_name}) بدون مسافات إضافية.",
        )
        return

    meeting_topic = ""
    found_topic = False
    for row in meet_values[1:]:
        if row and len(row) >= 2:
            parsed_dt = utils.parse_baghdad_dt(row[0])
            if parsed_dt and parsed_dt.strftime("%Y-%m-%d") == today_str:
                meeting_topic = str(row[1]).strip()
                if meeting_topic:
                    found_topic = True
                break

    if not found_topic:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            f"لم يتم العثور على موضوع لاجتماع اليوم ({today_str}) في شيت {topic_tab_name}.",
            f"يرجى إضافة تاريخ اليوم والموضوع المقابل له في جدول {topic_tab_name}.",
        )
        return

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
        session_type="REGULAR",
        status=run_status,
        details=f"Drafted={len(draft_result['drafted'])}, Failed={len(draft_result['failed'])}, Topic={meeting_topic[:80]}",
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
            label="open Registration tab (followup)",
        )
        reg_df = pd.DataFrame(
            utils.safe_execute(lambda: reg_tab.get_all_records(), label="read Registration (followup)")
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
        utils.safe_execute(lambda: check_in_tab.get_all_records(), label="read Attendance (followup)")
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

        abs_col_idx = reg_df.columns.get_loc(abs_col_name) + 1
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

        utils.safe_execute(lambda: reg_tab.update_cells(cells_to_update), label="update Wednesday Absences")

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
        session_type="REGULAR",
        status=run_status,
        details=f"Attended={len(valid_attendees)}, AbsentNotified={len(absent_yesterday)}, Deleted={len(deleted_wednesday_emails)}",
    )
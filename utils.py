import imaplib
import json
import smtplib
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import gspread
import pandas as pd
import pytz
from google.oauth2.service_account import Credentials

import config


# ==========================================
# 🛡️ RETRY & ERROR HANDLING ENGINE
# ==========================================
def _is_retryable_error(exc):
    """Return True only for transient API/network errors (never for missing sheets/tabs)."""
    if isinstance(exc, (gspread.exceptions.WorksheetNotFound, gspread.exceptions.SpreadsheetNotFound)):
        return False
    msg = str(exc).lower()
    retry_signals = [
        "429",
        "500",
        "502",
        "503",
        "504",
        "resource_exhausted",
        "quota",
        "rate limit",
        "timed out",
        "timeout",
        "connection reset",
        "temporarily unavailable",
    ]
    return any(sig in msg for sig in retry_signals)


def safe_execute(action_fn, max_retries=None, base_backoff=None, label="API call"):
    """Execute a Google Sheets/API call with exponential backoff on transient failures."""
    retries = max_retries if max_retries is not None else config.API_MAX_RETRIES
    backoff = base_backoff if base_backoff is not None else config.API_BASE_BACKOFF_SEC

    for attempt in range(retries):
        try:
            return action_fn()
        except Exception as exc:
            if attempt < retries - 1 and _is_retryable_error(exc):
                sleep_sec = backoff * (attempt + 1)
                print(f"⚠️ Transient error during {label} (attempt {attempt + 1}/{retries}): {exc}. Retrying in {sleep_sec:.1f}s...")
                time.sleep(sleep_sec)
                continue
            raise


# ==========================================
# 🔐 GOOGLE SHEETS AUTHENTICATION
# ==========================================
def get_gspread_client():
    """Authenticate and return an authorized gspread client using GCP_SERVICE_ACCOUNT."""
    if not config.GCP_SA:
        raise ValueError("Missing GCP_SERVICE_ACCOUNT environment variable.")
    creds_dict = json.loads(config.GCP_SA)
    if "private_key" in creds_dict and "\\n" in creds_dict["private_key"]:
        creds_dict["private_key"] = creds_dict["private_key"].replace("\\n", "\n")
    creds = Credentials.from_service_account_info(creds_dict, scopes=config.SCOPES)
    return gspread.authorize(creds)


def open_spreadsheet_safe(client, sheet_id):
    """Open a Google Spreadsheet by key with retry protection."""
    return safe_execute(lambda: client.open_by_key(str(sheet_id).strip()), label=f"open_by_key({sheet_id})")


# ==========================================
# 🕒 BAGHDAD TIMEZONE & DATE PARSING
# ==========================================
def get_baghdad_context():
    """Return a consistent dictionary of current Baghdad time, date strings, and Arabic day names."""
    baghdad_tz = pytz.timezone(config.BAGHDAD_TZ_NAME)
    utc_now = datetime.now(pytz.utc)
    baghdad_now = utc_now.astimezone(baghdad_tz)
    today_str = baghdad_now.strftime("%Y-%m-%d")
    yesterday_date_str = (baghdad_now - timedelta(days=1)).strftime("%Y-%m-%d")
    today_name = config.DAYS_AR[baghdad_now.weekday()]
    yesterday_name = config.DAYS_AR[(baghdad_now.weekday() - 1) % 7]

    return {
        "tz": baghdad_tz,
        "now": baghdad_now,
        "today_str": today_str,
        "yesterday_date_str": yesterday_date_str,
        "today_name": today_name,
        "yesterday_name": yesterday_name,
    }


def parse_baghdad_dt(value):
    """Safely parse any timestamp value into a timezone-aware Asia/Baghdad datetime (or None)."""
    if value is None:
        return None
    val_str = str(value).strip()
    if not val_str:
        return None
    ts = pd.to_datetime(val_str, errors="coerce")
    if pd.isna(ts):
        return None
    dt_obj = ts.to_pydatetime()
    baghdad_tz = pytz.timezone(config.BAGHDAD_TZ_NAME)
    if dt_obj.tzinfo is None:
        return baghdad_tz.localize(dt_obj)
    return dt_obj.astimezone(baghdad_tz)


def get_dynamic_time_html(utc_time_str, today_str):
    """Format a UTC HH:MM time string into the regional Arabic schedule HTML block."""
    try:
        clean_utc = str(utc_time_str).strip()
        utc_dt = pytz.utc.localize(datetime.strptime(f"{today_str} {clean_utc}:00", "%Y-%m-%d %H:%M:%S"))
        lines = []
        for tz_name, tz_label in config.DISPLAY_TIMEZONES:
            local_str = utc_dt.astimezone(pytz.timezone(tz_name)).strftime("%I:%M %p").upper().lstrip("0")
            lines.append(f"{local_str} -- {tz_label}<br>")
        return "".join(lines)
    except Exception as exc:
        return f"Error calculating time: {exc}"


# ==========================================
# 📊 HEADER-BASED COLUMN & WORKSHEET HELPERS
# ==========================================
def resolve_column_name(columns, alias_key):
    """Find a column name using config.COLUMN_ALIASES (case-insensitive, whitespace-safe)."""
    candidates = config.COLUMN_ALIASES.get(alias_key, [])
    normalized_map = {str(col).strip().lower(): col for col in columns}
    for cand in candidates:
        cand_norm = cand.strip().lower()
        if cand_norm in normalized_map:
            return normalized_map[cand_norm]
    return None


def get_safe_absences(row, abs_col_name=None):
    """Safely convert a row's absence value to an integer (defaulting to 0 on blanks/errors)."""
    raw_abs = None
    if abs_col_name and abs_col_name in row:
        raw_abs = row.get(abs_col_name, 0)
    else:
        for cand in config.COLUMN_ALIASES["absences"]:
            if cand in row:
                raw_abs = row.get(cand, 0)
                break
    try:
        if raw_abs is None or str(raw_abs).strip() == "":
            return 0
        return int(float(raw_abs))
    except (ValueError, TypeError):
        return 0


def extract_email_from_row(row, email_col_name=None):
    """Extract and normalize an email address from a pandas row/dict by header name."""
    raw_val = ""
    if email_col_name and email_col_name in row:
        raw_val = row.get(email_col_name, "")
    else:
        for cand in config.COLUMN_ALIASES["email"]:
            if cand in row:
                raw_val = row.get(cand, "")
                break
    return str(raw_val).strip().lower()


def get_attendance_worksheet(target_db):
    """Return the Attendance / Check-In Log worksheet, or None if not found."""
    for tab_name in config.ATTENDANCE_TAB_CANDIDATES:
        try:
            return safe_execute(lambda name=tab_name: target_db.worksheet(name), label=f"worksheet({tab_name})")
        except gspread.exceptions.WorksheetNotFound:
            continue
    return None


def delete_rows_bottom_up(worksheet, row_numbers):
    """Delete 1-indexed spreadsheet rows safely from bottom to top with rate-limit sleep."""
    for row_num in sorted(list(set(row_numbers)), reverse=True):
        safe_execute(lambda r=row_num: worksheet.delete_rows(r), label=f"delete_rows({row_num})")
        time.sleep(config.ROW_DELETE_SLEEP_SEC)


def wake_up_portal():
    """Send a lightweight ping to wake Streamlit Community Cloud on invitation days."""
    try:
        url = f"{config.PORTAL_LINK.rstrip('/')}/?wake={int(time.time())}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        urllib.request.urlopen(req, timeout=15)
        print("🌐 Portal wake-up ping sent.")
    except Exception as exc:
        print(f"⚠️ Portal wake-up ping skipped/failed (non-blocking): {exc}")


# ==========================================
# 📧 EMAIL & GMAIL DRAFT HELPERS (WITH ACCOUNTABILITY)
# ==========================================
def send_email(subject, html_body, to_emails):
    """Send an HTML email via Gmail SMTP SSL. Returns (success: bool, error_msg: str|None)."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config.SENDER_EMAIL
    msg["To"] = to_emails
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    try:
        server = smtplib.SMTP_SSL("smtp.gmail.com", 465)
        server.login(config.SENDER_EMAIL, config.APP_PASSWORD)
        server.send_message(msg)
        server.quit()
        print(f"📧 Email sent successfully: {subject}")
        return True, None
    except Exception as exc:
        print(f"❌ Failed to send email '{subject}': {exc}")
        return False, str(exc)


def send_bcc_email(subject, body, bcc_emails, is_html=False):
    """Send a single BCC batch via Gmail SMTP SSL. Returns (success: bool, error_msg: str|None)."""
    if not bcc_emails:
        return True, None
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config.SENDER_EMAIL
    msg["To"] = config.SENDER_EMAIL
    msg["Bcc"] = ", ".join(bcc_emails)
    msg.attach(MIMEText(body, "html" if is_html else "plain", "utf-8"))
    try:
        server = smtplib.SMTP_SSL("smtp.gmail.com", 465)
        server.login(config.SENDER_EMAIL, config.APP_PASSWORD)
        server.send_message(msg)
        server.quit()
        print(f"📧 BCC Email sent successfully: {subject} to {len(bcc_emails)} recipients.")
        return True, None
    except Exception as exc:
        print(f"❌ Failed to send BCC email '{subject}': {exc}")
        return False, str(exc)


def send_bcc_in_batches(subject, body, recipients, is_html=False):
    """Send BCC emails in rate-limited batches and report any failed recipients."""
    result = {"sent": [], "failed": [], "errors": []}
    if not recipients:
        return result

    batch_size = config.EMAIL_BATCH_SIZE
    for i in range(0, len(recipients), batch_size):
        batch = recipients[i : i + batch_size]
        ok, err = send_bcc_email(subject, body, batch, is_html=is_html)
        if ok:
            result["sent"].extend(batch)
        else:
            result["failed"].extend(batch)
            result["errors"].append(f"Batch {i // batch_size + 1} ({len(batch)} recipients): {err}")
        time.sleep(config.EMAIL_BATCH_SLEEP_SEC)

    return result


def create_draft(subject, body, emails, invite_method, is_html=False, static_to=None):
    """Append a single Gmail draft via IMAP SSL. Returns (success: bool, error_msg: str|None)."""
    if not emails:
        return True, None

    msg = MIMEMultipart("alternative") if is_html else MIMEText(body, "plain", "utf-8")
    if is_html:
        msg.attach(MIMEText(body, "html", "utf-8"))

    msg["Subject"] = subject
    msg["From"] = config.SENDER_EMAIL

    if static_to:
        msg["To"] = static_to

    method_upper = str(invite_method).strip().upper()
    if method_upper == "BCC":
        msg["Bcc"] = ", ".join(emails)
    elif method_upper == "CC":
        msg["Cc"] = ", ".join(emails)
    elif method_upper == "TO":
        msg["To"] = f"{static_to}, " + ", ".join(emails) if static_to else ", ".join(emails)
    else:
        msg["Cc"] = ", ".join(emails)

    try:
        imap = imaplib.IMAP4_SSL("imap.gmail.com")
        imap.login(config.SENDER_EMAIL, config.APP_PASSWORD)
        imap.append("[Gmail]/Drafts", "", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
        imap.logout()
        print(f"✅ Draft created '{subject}' for {len(emails)} recipients.")
        return True, None
    except Exception as exc:
        print(f"❌ Failed to create draft '{subject}': {exc}")
        return False, str(exc)


def create_drafts_in_batches(subject, body, recipients, invite_method, is_html=False, static_to=None):
    """Create Gmail drafts in batches and track any failed batches."""
    result = {"drafted": [], "failed": [], "errors": []}
    if not recipients:
        return result

    to_addr = static_to if static_to is not None else config.STATIC_DRAFT_TO
    batch_size = config.EMAIL_BATCH_SIZE
    for i in range(0, len(recipients), batch_size):
        batch = recipients[i : i + batch_size]
        ok, err = create_draft(subject, body, batch, invite_method, is_html=is_html, static_to=to_addr)
        if ok:
            result["drafted"].extend(batch)
        else:
            result["failed"].extend(batch)
            result["errors"].append(f"Draft batch {i // batch_size + 1} ({len(batch)} recipients): {err}")

    return result


# ==========================================
# 🚨 FAIL-FAST & ISOLATED ERROR ALERTS
# ==========================================
def send_halt_alert(meeting_name, sheet_id, issue_desc, solution_desc):
    """Send an immediate Fail-Fast alert to admins when sheet configuration is invalid."""
    sheet_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"
    subject = f"🚨 توقف طارئ: خطأ في إعدادات اجتماع ({meeting_name})"
    body = f"""<div dir="rtl" style="font-family: Arial; font-size: 16px; line-height: 1.6; color: #333;">
        <h2 style="color: #c62828;">توقف طارئ (Fail-Fast) 🛑</h2>
        <p>مرحباً،<br>توقف الروبوت عن أداء مهام اجتماع <b>{meeting_name}</b> لحماية البيانات بسبب وجود خطأ في ملف الإكسل.</p>
        <p><b>وصف المشكلة:</b> {issue_desc}</p>
        <p><b>الحل المطلوب:</b> <span style="color: #1565c0; font-weight: bold;">{solution_desc}</span></p>
        <p><b>رابط الملف المباشر للإصلاح:</b><br><a href="{sheet_url}">{sheet_url}</a></p>
        <hr>
        <small style="color: gray;">الروبوت لن يقوم بأي عمل يخص هذا الاجتماع حتى يتم تصحيح الخطأ.</small>
    </div>"""
    send_email(subject, body, config.ADMIN_EMAILS)
    print(f"🛑 HALT TRIGGERED: {issue_desc}")


def send_error_alert(context_title, exc):
    """Send an isolated runtime error alert without halting unrelated meeting modules."""
    tb_short = traceback.format_exc()[-1200:]
    subject = f"⚠️ تنبيه خطأ تقني معزول: {context_title}"
    body = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6; color: #333;">
        <h3 style="color: #c62828;">⚠️ حدث خطأ غير متوقع في وحدة ({context_title})</h3>
        <p>تم عزل الخطأ لمنع تأثر باقي الاجتماعات، وتفاصيله كالتالي:</p>
        <pre dir="ltr" style="background: #f5f5f5; padding: 10px; border-radius: 6px; overflow-x: auto; text-align: left;">{exc}\n\n{tb_short}</pre>
    </div>"""
    send_email(subject, body, config.ADMIN_EMAILS)
    print(f"⚠️ ISOLATED ERROR [{context_title}]: {exc}")


# ==========================================
# 🧾 AUTO-CREATED RUN LOG (IDEMPOTENCY LEDGER)
# ==========================================
def get_or_create_run_log_tab(master_spreadsheet):
    """Open the Master Sheet 'Run Log' tab, creating it automatically if it does not exist."""
    try:
        return safe_execute(
            lambda: master_spreadsheet.worksheet(config.RUN_LOG_TAB_NAME),
            label="get Run Log tab",
        )
    except gspread.exceptions.WorksheetNotFound:
        try:
            print(f"📝 Creating '{config.RUN_LOG_TAB_NAME}' tab in Master Sheet...")
            ws = safe_execute(
                lambda: master_spreadsheet.add_worksheet(
                    title=config.RUN_LOG_TAB_NAME,
                    rows=1000,
                    cols=len(config.RUN_LOG_HEADERS),
                ),
                label="create Run Log tab",
            )
            safe_execute(
                lambda: ws.update("A1:H1", [config.RUN_LOG_HEADERS]),
                label="init Run Log headers",
            )
            print(f"✅ '{config.RUN_LOG_TAB_NAME}' tab created successfully.")
            return ws
        except Exception as exc:
            print(f"⚠️ Could not create '{config.RUN_LOG_TAB_NAME}' tab (continuing safely): {exc}")
            return None
    except Exception as exc:
        print(f"⚠️ Could not access '{config.RUN_LOG_TAB_NAME}' tab (continuing safely): {exc}")
        return None


def _get_run_log_records(master_spreadsheet):
    ws = get_or_create_run_log_tab(master_spreadsheet)
    if ws is None:
        return ws, []
    try:
        records = safe_execute(lambda: ws.get_all_records(), label="read Run Log")
        return ws, records
    except Exception as exc:
        print(f"⚠️ Failed reading Run Log (continuing safely): {exc}")
        return ws, []


def has_completed_run(master_spreadsheet, run_date, meeting_day, task_type):
    """Return True if a SUCCESS entry already exists in Run Log for (run_date, meeting_day, task_type)."""
    _, records = _get_run_log_records(master_spreadsheet)
    for row in records:
        if (
            str(row.get("Run_Date", "")).strip() == str(run_date).strip()
            and str(row.get("Meeting_Day", "")).strip() == str(meeting_day).strip()
            and str(row.get("Task_Type", "")).strip().upper() == str(task_type).strip().upper()
            and str(row.get("Status", "")).strip().upper() == "SUCCESS"
        ):
            return True
    return False


def get_logged_session_type(master_spreadsheet, run_date, meeting_day, task_type="INVITE"):
    """Fetch the Session_Type previously logged for a meeting date (protects against F9 rollover)."""
    _, records = _get_run_log_records(master_spreadsheet)
    for row in reversed(records):
        if (
            str(row.get("Run_Date", "")).strip() == str(run_date).strip()
            and str(row.get("Meeting_Day", "")).strip() == str(meeting_day).strip()
            and str(row.get("Task_Type", "")).strip().upper() == str(task_type).strip().upper()
            and str(row.get("Status", "")).strip().upper() == "SUCCESS"
        ):
            session_type = str(row.get("Session_Type", "")).strip().upper()
            if session_type:
                return session_type
    return None


def record_run_log(
    master_spreadsheet,
    run_date,
    meeting_day,
    meeting_name,
    task_type,
    session_type="REGULAR",
    status="SUCCESS",
    details="",
):
    """Append a structured audit/idempotency row to the Master Sheet 'Run Log' tab."""
    ws = get_or_create_run_log_tab(master_spreadsheet)
    if ws is None:
        return
    try:
        now_str = get_baghdad_context()["now"].strftime("%Y-%m-%d %H:%M:%S")
        row_values = [
            now_str,
            str(run_date).strip(),
            str(meeting_day).strip(),
            str(meeting_name).strip(),
            str(task_type).strip().upper(),
            str(session_type).strip().upper(),
            str(status).strip().upper(),
            str(details).strip()[:300],
        ]
        safe_execute(
            lambda: ws.append_row(row_values, value_input_option="RAW"),
            label="append Run Log",
        )
    except Exception as exc:
        print(f"⚠️ Failed writing Run Log entry (non-blocking): {exc}")


def cleanup_old_run_logs(master_spreadsheet, now_baghdad):
    """Delete Run Log entries older than config.RUN_LOG_RETENTION_DAYS."""
    ws, records = _get_run_log_records(master_spreadsheet)
    if ws is None or not records:
        return
    cutoff = now_baghdad - timedelta(days=config.RUN_LOG_RETENTION_DAYS)
    rows_to_delete = []
    for idx, row in enumerate(records):
        dt_obj = parse_baghdad_dt(row.get("Timestamp") or row.get("Run_Date"))
        if dt_obj and dt_obj < cutoff:
            rows_to_delete.append(idx + 2)
    if rows_to_delete:
        delete_rows_bottom_up(ws, rows_to_delete)
        print(f"🧹 Cleaned {len(rows_to_delete)} old rows from '{config.RUN_LOG_TAB_NAME}'.")


# ==========================================
# 🛠️ SHARED 120-DAY ATTENDANCE LOG CLEANUP
# ==========================================
def cleanup_old_attendance_logs(target_db, now_baghdad):
    """
    Remove attendance rows older than 120 days (Baghdad time) and return a dict
    mapping lowercase email -> latest attendance datetime (Baghdad-aware).
    Returns None if the Attendance tab does not exist.
    """
    check_in_tab = get_attendance_worksheet(target_db)
    if check_in_tab is None:
        return None

    check_in_records = safe_execute(lambda: check_in_tab.get_all_records(), label="read Attendance for maintenance")
    if not check_in_records:
        return {}

    columns = list(check_in_records[0].keys())
    ts_col = resolve_column_name(columns, "timestamp")
    email_col = resolve_column_name(columns, "email")

    cutoff_120 = now_baghdad - timedelta(days=config.MAINTENANCE_ATTENDANCE_RETENTION_DAYS)
    rows_to_delete = []
    last_seen = {}
    parse_errors = 0

    for j, ci_row in enumerate(check_in_records):
        ts_val = ci_row.get(ts_col, "") if ts_col else ""
        dt_obj = parse_baghdad_dt(ts_val)
        if ts_val and dt_obj is None:
            parse_errors += 1

        if dt_obj and dt_obj < cutoff_120:
            rows_to_delete.append(j + 2)

        em = extract_email_from_row(ci_row, email_col)
        if em and dt_obj:
            if em not in last_seen or dt_obj > last_seen[em]:
                last_seen[em] = dt_obj

    if parse_errors:
        print(f"⚠️ Skipped {parse_errors} unparseable attendance timestamp(s) during maintenance.")

    if rows_to_delete:
        delete_rows_bottom_up(check_in_tab, rows_to_delete)
        print(f"🧹 Deleted {len(rows_to_delete)} attendance rows older than {config.MAINTENANCE_ATTENDANCE_RETENTION_DAYS} days.")

    return last_seen


# ==========================================
# 🧩 HTML FORMATTING HELPERS
# ==========================================
def format_html_list(items):
    """Render a sorted HTML <li> list or a fallback Arabic 'لا يوجد' item."""
    if not items:
        return "<li>لا يوجد</li>"
    return "".join([f"<li>{item}</li>" for item in sorted(items)])


def format_delivery_failures_html(failure_entries):
    """
    Render a red admin warning block if any email or draft batch failed.
    Returns an empty string when all deliveries succeeded.
    """
    if not failure_entries:
        return ""
    items_html = "".join([f"<li>{entry}</li>" for entry in failure_entries])
    return f"""
    <div style="background-color: #ffebee; border: 1px solid #ef9a9a; border-right: 4px solid #c62828; padding: 10px 14px; border-radius: 6px; margin-top: 12px;">
        <h4 style="color: #b71c1c; margin-top: 0;">🚨 تنبيه: فشل إرسال/تجهيز بعض الدفعات:</h4>
        <ul>{items_html}</ul>
    </div>
    """
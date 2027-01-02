from datetime import date, datetime, timedelta
import html
import math
import re

import gspread
import pandas as pd

import config
import templates
import utils


_SCHEDULE_TAB_NAME = "Schedule"
_CRUCIBLE_CONFIG_TAB_NAME = "Crucible_Config"
_AUTO_TOPUP_THRESHOLD_WEEKS = 8
_AUTO_TOPUP_WEEKS_TO_ADD = 52

_KNOWN_SUNDAY_SCHEDULE_TYPES = {
    "STEP_1",
    "STEP_10",
    "LITERATURE",
    "CRUCIBLE",
    "BUSINESS",
    "GULF_DAY",
    "CANCELLED",
    "REGULAR",
}

# Exact approved 52-week fellowship cycle (13 STEP_1, 13 STEP_10, 11 CRUCIBLE, 10 LITERATURE, 4 BUSINESS, 1 GULF_DAY)
_SUN_CYCLE_52_PATTERN = [
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "BUSINESS",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "BUSINESS",
    "STEP_1", "STEP_10", "GULF_DAY",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "BUSINESS",
    "STEP_10", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "LITERATURE", "CRUCIBLE",
    "STEP_1", "STEP_10", "BUSINESS",
]

_SUN_DEFAULT_TITLES = {
    "STEP_1": "اجتماع تطبيق الخطوة الأولى",
    "STEP_10": "اجتماع تطبيق الخطوة العاشرة",
    "LITERATURE": "اجتماع دراسة الأدبيات",
    "CRUCIBLE": "اجتماع بوتقة التعافي",
    "BUSINESS": "اجتماع العمل",
    "GULF_DAY": "يوم الخليج",
    "CANCELLED": "اجتماع ملغى",
}

_SUN_DEFAULT_READINGS = {
    "STEP_1": "تُقرأ أسئلة جرد الشهوة الباطنة الـ 18 (تطبيق الخطوة الأولى)",
    "STEP_10": "تُقرأ الخطوة العاشرة كاملة من الكتاب الكبير مع مشاركة حيّة حول العيوب الأربعة",
    "LITERATURE": "قراءة متسلسلة من الكتاب المختار حالياً من قِبل المجموعة حتى إنهائه",
    "CRUCIBLE": "جلسة خاصة بالتسجيل المسبق عبر Google Meet (ساعتان) — مع إتاحة قاعة Zoom مخصّصة للاجتماع الموازي وإعفاء الغياب",
    "BUSINESS": "اجتماع العمل الربع سنوي لضمير المجموعة وتحديث الخدمة",
    "GULF_DAY": "اجتماع غير تقليدي للاحتفال بتأسيس زمالة الخليج والتحول من اجتماع إلى مجموعة",
    "CANCELLED": "الاجتماع ملغى لهذا الأسبوع مع إعفاء تام من الغياب",
}

_SUN_DEFAULT_DURATIONS = {
    "CRUCIBLE": "ساعتان (120 دقيقة)",
    "CANCELLED": "0 دقيقة",
}


# ==========================================
# 🌙 PURE-PYTHON HIJRI CONVERTER (UMM AL-QURA)
# ==========================================
_HIJRI_MONTHS_AR = [
    "محرم", "صفر", "ربيع الأول", "ربيع الثاني",
    "جمادى الأولى", "جمادى الآخرة", "رجب", "شعبان",
    "رمضان", "شوال", "ذو القعدة", "ذو الحجة",
]
_MAKKAH_LAT = math.radians(21.4225)
_MAKKAH_LON = 39.8262


def _new_moon_jde(k):
    t = k / 1236.85
    t2, t3, t4 = t * t, t * t * t, t ** 4
    jde = (
        2451550.09766
        + 29.530588861 * k
        + 0.00015437 * t2
        - 0.000000150 * t3
        + 0.00000000073 * t4
    )
    e = 1 - 0.002516 * t - 0.0000074 * t2
    m = math.radians((2.5534 + 29.10535670 * k - 0.0000014 * t2 - 0.00000011 * t3) % 360)
    mp = math.radians((201.5643 + 385.81693528 * k + 0.0107582 * t2 + 0.00001238 * t3 - 0.000000058 * t4) % 360)
    f = math.radians((160.7108 + 390.67050284 * k - 0.0016118 * t2 - 0.00000227 * t3 + 0.000000011 * t4) % 360)
    om = math.radians((124.7746 - 1.56375588 * k + 0.0020672 * t2 + 0.00000215 * t3) % 360)
    corr = (
        -0.40720 * math.sin(mp)
        + 0.17241 * e * math.sin(m)
        + 0.01608 * math.sin(2 * mp)
        + 0.01039 * math.sin(2 * f)
        + 0.00739 * e * math.sin(mp - m)
        - 0.00514 * e * math.sin(mp + m)
        + 0.00208 * e * e * math.sin(2 * m)
        - 0.00111 * math.sin(mp - 2 * f)
        - 0.00057 * math.sin(mp + 2 * f)
        + 0.00056 * e * math.sin(2 * mp + m)
        - 0.00042 * math.sin(3 * mp)
        + 0.00042 * e * math.sin(m + 2 * f)
        + 0.00038 * e * math.sin(m - 2 * f)
        - 0.00024 * e * math.sin(2 * mp - m)
        - 0.00017 * math.sin(om)
        - 0.00007 * math.sin(mp + 2 * m)
        + 0.00004 * math.sin(2 * mp - 2 * f)
        + 0.00004 * math.sin(3 * m)
        + 0.00003 * math.sin(mp + m - 2 * f)
        + 0.00003 * math.sin(2 * mp + 2 * f)
        - 0.00003 * math.sin(mp + m + 2 * f)
        + 0.00003 * math.sin(mp - m + 2 * f)
        - 0.00002 * math.sin(mp - m - 2 * f)
        - 0.00002 * math.sin(3 * mp + m)
        + 0.00002 * math.sin(4 * mp)
    )
    return jde + corr


def _jd_from_utc(dt_obj):
    y, m, d = dt_obj.year, dt_obj.month, dt_obj.day
    day_frac = (dt_obj.hour + dt_obj.minute / 60.0 + dt_obj.second / 3600.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + day_frac + b - 1524.5


def _alt_at_utc(dt_utc, is_moon=False):
    jd = _jd_from_utc(dt_utc)
    t = (jd - 2451545.0) / 36525.0
    eps = math.radians(23.439291 - 0.0130042 * t)
    if not is_moon:
        l0 = (280.46646 + 36000.76983 * t) % 360
        m = math.radians((357.52911 + 35999.05029 * t) % 360)
        c = (1.914602 - 0.004817 * t) * math.sin(m) + 0.019993 * math.sin(2 * m) + 0.000289 * math.sin(3 * m)
        lam = math.radians((l0 + c) % 360)
        ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))) % 360
        dec = math.asin(math.sin(eps) * math.sin(lam))
    else:
        lp = (218.3164477 + 481267.88123421 * t) % 360
        d_ang = math.radians((297.8501921 + 445267.1114034 * t) % 360)
        m = math.radians((357.5291092 + 35999.0502909 * t) % 360)
        mp = math.radians((134.9633964 + 477198.8675055 * t) % 360)
        f = math.radians((93.2720950 + 483202.0175233 * t) % 360)
        lon = lp + (
            6.289 * math.sin(mp)
            + 1.274 * math.sin(2 * d_ang - mp)
            + 0.658 * math.sin(2 * d_ang)
            + 0.214 * math.sin(2 * mp)
            - 0.186 * math.sin(m)
            - 0.114 * math.sin(2 * f)
            + 0.059 * math.sin(2 * d_ang - 2 * mp)
            + 0.057 * math.sin(2 * d_ang - m - mp)
            + 0.053 * math.sin(2 * d_ang + mp)
            + 0.046 * math.sin(2 * d_ang - m)
            + 0.041 * math.sin(mp - m)
            - 0.035 * math.sin(d_ang)
            - 0.031 * math.sin(mp + m)
        )
        lat = (
            5.128 * math.sin(f)
            + 0.281 * math.sin(mp + f)
            + 0.278 * math.sin(mp - f)
            + 0.173 * math.sin(2 * d_ang - f)
            + 0.055 * math.sin(2 * d_ang + f - mp)
            + 0.046 * math.sin(2 * d_ang - f - mp)
            + 0.033 * math.sin(2 * d_ang + f)
        )
        lam, beta = math.radians(lon % 360), math.radians(lat)
        ra = math.degrees(
            math.atan2(math.sin(lam) * math.cos(eps) - math.tan(beta) * math.sin(eps), math.cos(lam))
        ) % 360
        dec = math.asin(math.sin(beta) * math.cos(eps) + math.cos(beta) * math.sin(eps) * math.sin(lam))
    gmst = (280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * t * t) % 360
    hour_angle = math.radians(((gmst + _MAKKAH_LON) % 360 - ra + 180) % 360 - 180)
    return math.degrees(
        math.asin(
            math.sin(_MAKKAH_LAT) * math.sin(dec)
            + math.cos(_MAKKAH_LAT) * math.cos(dec) * math.cos(hour_angle)
        )
    )


def _makkah_sunset_utc(d_obj):
    t0 = datetime(d_obj.year, d_obj.month, d_obj.day, 14, 0, 0)
    t1 = datetime(d_obj.year, d_obj.month, d_obj.day, 17, 0, 0)
    for _ in range(22):
        tm = t0 + (t1 - t0) / 2
        if _alt_at_utc(tm, is_moon=False) > -0.833:
            t0 = tm
        else:
            t1 = tm
    return t0


def _greg_to_hijri_makkah(d_obj):
    """Pure-Python astronomical Umm al-Qura Hijri date converter (zero external packages)."""
    est_k = int((d_obj.year + (d_obj.month - 0.5) / 12.0 - 2000.0) * 12.3685)
    starts = []
    for k in range(est_k - 2, est_k + 2):
        idx = k - 327
        hy = 1448 + idx // 12
        hm = idx % 12 + 1
        nm_utc = datetime(2000, 1, 1, 12, 0, 0) + timedelta(
            days=(_new_moon_jde(k) - 69.0 / 86400.0 - 2451545.0)
        )
        d_nm = nm_utc.date()
        ss0 = _makkah_sunset_utc(d_nm)
        first_day = (
            d_nm + timedelta(days=1)
            if (nm_utc < ss0 and _alt_at_utc(ss0, is_moon=True) > 0.13)
            else d_nm + timedelta(days=2)
        )
        starts.append((first_day, hy, hm, _HIJRI_MONTHS_AR[hm - 1]))
    chosen = starts[0]
    for item in starts:
        if d_obj >= item[0]:
            chosen = item
    fd, hy, hm, hname = chosen
    return hy, hm, (d_obj - fd).days + 1, hname


def _get_hijri_holiday_note(hm, hd):
    """Return an Arabic holiday/Ramadan note for a Hijri (month, day), or ''."""
    if hm == 9:
        return "العشر الأواخر من رمضان (محتمل ليلة قدر)" if hd >= 21 else "شهر رمضان المبارك"
    if hm == 10 and hd <= 3:
        return "أيام عيد الفطر المبارك"
    if hm == 12 and hd == 9:
        return "يوم عرفة"
    if hm == 12 and 10 <= hd <= 13:
        return "أيام عيد الأضحى المبارك"
    if hm == 1 and hd == 1:
        return "رأس السنة الهجرية"
    if hm == 1 and hd == 10:
        return "يوم عاشوراء"
    return ""


# ==========================================
# 🏷️ SUNDAY SESSION CLASSIFIER, SCHEDULE & CRUCIBLE PARALLEL READER
# ==========================================
def _normalize_arabic(text):
    """Normalize Arabic letters and whitespace for reliable keyword matching."""
    cleaned = str(text or "").strip()
    cleaned = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", cleaned)
    cleaned = cleaned.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    cleaned = cleaned.replace("ة", "ه").replace("ى", "ي")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _parse_bool_flag(value, default=True):
    if isinstance(value, bool):
        return value
    raw = str(value or "").strip().upper()
    if raw in ("TRUE", "1", "YES", "Y", "نعم"):
        return True
    if raw in ("FALSE", "0", "NO", "N", "لا"):
        return False
    return default


def _is_valid_http_url(url):
    low = str(url or "").strip().lower()
    return low.startswith("https://") or low.startswith("http://")


def _resolve_parallel_link_from_meeting_info(meeting_info):
    """Extract the parallel meeting URL from Master Sheet row using flexible column aliases."""
    aliases = {"parallel meeting link", "parallel zoom link", "parallel link", "رابط الاجتماع الموازي"}
    for key, val in (meeting_info or {}).items():
        if str(key).strip().lower() in aliases:
            cleaned = str(val or "").strip()
            if cleaned and cleaned.lower() != "nan":
                return cleaned
    return ""


def _load_sunday_crucible_parallel_settings(target_db, today_str, meeting_info):
    """
    Read Crucible_Config (if present) and Master Sheet to determine:
      - allow_parallel (bool): whether the portal stays OPEN for the dedicated parallel Zoom room.
      - parallel_link (str): per-date PARALLEL_LINK_OVERRIDE if active for today_str,
        else Master Sheet's Parallel Meeting Link.
      - link_source (str): 'Crucible_Config Override', 'Master Sheet', or 'MISSING'.
    """
    allow_parallel = True
    override_for_date = ""
    parallel_override = ""

    try:
        cfg_ws = utils.safe_execute(
            lambda: target_db.worksheet(_CRUCIBLE_CONFIG_TAB_NAME),
            label="open Sunday Crucible_Config tab",
        )
        cfg_values = utils.safe_execute(
            lambda: cfg_ws.get_all_values(),
            label="read Sunday Crucible_Config values",
        )
        for row in cfg_values[1:]:
            if not row:
                continue
            k = str(row[0]).strip()
            v = str(row[1]).strip() if len(row) > 1 else ""
            if k == "PARALLEL_ZOOM_ENABLED":
                allow_parallel = _parse_bool_flag(v, default=True)
            elif k == "OVERRIDE_FOR_DATE":
                override_for_date = _extract_iso_date(v)
            elif k == "PARALLEL_LINK_OVERRIDE":
                parallel_override = v
    except gspread.exceptions.WorksheetNotFound:
        pass
    except Exception as exc:
        print(f"⚠️ Could not read Crucible_Config (defaulting to parallel=True): {exc}")

    master_parallel = _resolve_parallel_link_from_meeting_info(meeting_info)
    if _is_valid_http_url(parallel_override) and (not override_for_date or override_for_date == today_str):
        return {
            "allow_parallel": allow_parallel,
            "parallel_link": parallel_override,
            "link_source": "Crucible_Config Override",
        }
    if _is_valid_http_url(master_parallel):
        return {
            "allow_parallel": allow_parallel,
            "parallel_link": master_parallel,
            "link_source": "Master Sheet",
        }
    return {
        "allow_parallel": allow_parallel,
        "parallel_link": "",
        "link_source": "MISSING",
    }


def classify_sunday_session(topic_text):
    """
    Classify a Sunday topic into CRUCIBLE, BUSINESS, GULF_DAY, CANCELLED, or REGULAR.
    Used when reading legacy 'اجتماع اليوم' or normalizing free-text session titles.
    """
    raw_upper = str(topic_text or "").strip().upper()
    if raw_upper in _KNOWN_SUNDAY_SCHEDULE_TYPES:
        return raw_upper
    if raw_upper == "CANCELED":
        return "CANCELLED"

    norm_topic = _normalize_arabic(topic_text)
    if "ملغى" in norm_topic or "ملغي" in norm_topic:
        return "CANCELLED"

    for session_type, keywords in getattr(config, "SUNDAY_SESSION_KEYWORDS", {}).items():
        for kw in keywords:
            if _normalize_arabic(kw) in norm_topic:
                return session_type
    return "REGULAR"


def _format_display_date(raw_date, fallback_str):
    """Safely format YYYY-MM-DD into 'D / M / YYYY' (matching live formatting)."""
    date_val = str(raw_date).strip() if raw_date is not None and str(raw_date).strip() else fallback_str
    parts = date_val[:10].split("-")
    if len(parts) == 3:
        try:
            return f"{int(parts[2])} / {int(parts[1])} / {int(parts[0])}"
        except ValueError:
            return date_val
    return date_val


def _extract_iso_date(raw_date_val):
    """Extract canonical 'YYYY-MM-DD' from a sheet cell date value (or '' if invalid)."""
    raw = str(raw_date_val or "").strip()
    if not raw:
        return ""
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        candidate = raw[:10]
        try:
            datetime.strptime(candidate, "%Y-%m-%d")
            return candidate
        except ValueError:
            pass
    parsed_dt = utils.parse_baghdad_dt(raw)
    return parsed_dt.strftime("%Y-%m-%d") if parsed_dt else ""


def _row_matches_iso_date(raw_date_val, target_date_str):
    """Return True if a sheet cell date value matches target_date_str ('YYYY-MM-DD')."""
    return _extract_iso_date(raw_date_val) == target_date_str


def _build_cancellation_notice_email(meeting_name, day_name, date_str, sched_entry):
    """Build a clean RTL HTML full-cancellation notice draft for eligible Sunday members."""
    if hasattr(templates, "build_cancellation_notice_email"):
        return templates.build_cancellation_notice_email(meeting_name, day_name, date_str, sched_entry)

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
    ✅ <b>إعفاء تام من الغياب:</b> جميع أعضاء اجتماع الأحد معفيّون تلقائياً من احتساب الغياب لهذا الأسبوع، ولن يتأثر سجل الحضور أو العضوية لأي عضو.
  </div>
  <div style="font-size:14px;color:#334155;">
    نلقاكم على خير في الاجتماع القادم بإذن الله.<br>
    <b>مع خالص التحية،<br>خدمة زمالة الخليج</b>
  </div>
</div>
""".strip()
    return subject, body_html


def _render_sunday_crucible_invite_email(today_name, today_str, display_date, dyn_time_html, sched_entry, allow_parallel):
    """Build Sunday Crucible night notice (regular meeting cancelled + portal open for parallel Zoom room if enabled)."""
    if hasattr(templates, "build_sunday_crucible_invite"):
        return templates.build_sunday_crucible_invite(
            today_name=today_name,
            today_str=today_str,
            display_date=display_date,
            dyn_time_html=dyn_time_html,
            allow_parallel=allow_parallel,
            display_title=sched_entry.get("display_title", ""),
            reading_details=sched_entry.get("reading_details", ""),
            holiday_note=sched_entry.get("holiday_note", ""),
            hijri_date=sched_entry.get("hijri_date", ""),
            duration=sched_entry.get("duration", ""),
        )
    return _render_sunday_invite_email(
        today_name,
        today_str,
        display_date,
        sched_entry.get("topic", "اجتماع بوتقة التعافي"),
        dyn_time_html,
        sched_entry,
        allow_parallel=allow_parallel,
    )


def _render_sunday_invite_email(
    today_name,
    today_str,
    display_date,
    meeting_topic,
    dyn_time_html,
    sched_entry,
    allow_parallel=True,
):
    """Call templates.build_sunday_invite with rich Schedule metadata when supported, else 5-arg fallback."""
    try:
        return templates.build_sunday_invite(
            today_name,
            today_str,
            display_date,
            meeting_topic,
            dyn_time_html,
            session_type=sched_entry.get("session_type", "REGULAR"),
            display_title=sched_entry.get("display_title", ""),
            reading_details=sched_entry.get("reading_details", ""),
            holiday_note=sched_entry.get("holiday_note", ""),
            hijri_date=sched_entry.get("hijri_date", ""),
            duration=sched_entry.get("duration", ""),
            allow_parallel=allow_parallel,
        )
    except TypeError:
        return templates.build_sunday_invite(
            today_name,
            today_str,
            display_date,
            meeting_topic,
            dyn_time_html,
        )


def _lookup_sunday_schedule_entry(target_db, target_date_str, policy, allow_legacy_fallback=True):
    """
    Single-source-of-truth lookup for a Sunday date:
      1) Primary: Read flat 'Schedule' tab by header name (header-safe get_all_values).
      2) Fallback (Invite Day only): ONLY if 'Schedule' tab does not exist (WorksheetNotFound),
         fall back to legacy policy['topic_tab'] ('اجتماع اليوم', F9/D9).
    """
    try:
        sched_tab = utils.safe_execute(
            lambda: target_db.worksheet(_SCHEDULE_TAB_NAME),
            label=f"open Sunday {_SCHEDULE_TAB_NAME} tab",
        )
        sched_values = utils.safe_execute(
            lambda: sched_tab.get_all_values(),
            label=f"read Sunday {_SCHEDULE_TAB_NAME} values",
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
                    duration = _cell(row_vals, "Duration")

                    if display_title and reading_details and reading_details not in display_title:
                        combined_topic = f"{display_title} — {reading_details}"
                    else:
                        combined_topic = display_title or reading_details

                    raw_type_upper = raw_type.upper()
                    if raw_type_upper in _KNOWN_SUNDAY_SCHEDULE_TYPES:
                        session_type = raw_type_upper
                    elif raw_type_upper == "CANCELED":
                        session_type = "CANCELLED"
                    else:
                        session_type = classify_sunday_session(f"{raw_type} {display_title}")

                    return {
                        "found": bool(combined_topic or session_type == "CANCELLED"),
                        "source": _SCHEDULE_TAB_NAME,
                        "missing_tab": False,
                        "empty_cell": False,
                        "topic": combined_topic,
                        "session_type": session_type,
                        "display_title": display_title,
                        "reading_details": reading_details,
                        "holiday_note": holiday_note,
                        "hijri_date": hijri_date,
                        "duration": duration,
                        "display_date": _format_display_date(target_date_str, target_date_str),
                    }

        return {
            "found": False,
            "source": _SCHEDULE_TAB_NAME,
            "missing_tab": False,
            "empty_cell": False,
            "topic": "",
            "session_type": "REGULAR",
            "display_title": "",
            "reading_details": "",
            "holiday_note": "",
            "hijri_date": "",
            "duration": "",
            "display_date": _format_display_date(target_date_str, target_date_str),
        }

    if not allow_legacy_fallback:
        return {
            "found": False,
            "source": _SCHEDULE_TAB_NAME,
            "missing_tab": True,
            "empty_cell": False,
            "topic": "",
            "session_type": "REGULAR",
            "display_title": "",
            "reading_details": "",
            "holiday_note": "",
            "hijri_date": "",
            "duration": "",
            "display_date": _format_display_date(target_date_str, target_date_str),
        }

    topic_tab_name = policy.get("topic_tab", "اجتماع اليوم")
    topic_cell_ref = policy.get("topic_cell", "F9")
    date_cell_ref = policy.get("date_cell", "D9")

    try:
        sun_tab = utils.safe_execute(
            lambda: target_db.worksheet(topic_tab_name),
            label=f"open legacy {topic_tab_name} tab",
        )
    except gspread.exceptions.WorksheetNotFound:
        return {
            "found": False,
            "source": topic_tab_name,
            "missing_tab": True,
            "empty_cell": False,
            "topic": "",
            "session_type": "REGULAR",
            "display_title": "",
            "reading_details": "",
            "holiday_note": "",
            "hijri_date": "",
            "duration": "",
            "display_date": _format_display_date(target_date_str, target_date_str),
        }

    topic_cell = utils.safe_execute(
        lambda: sun_tab.acell(topic_cell_ref),
        label=f"read {topic_tab_name}!{topic_cell_ref}",
    )
    topic_val = topic_cell.value if topic_cell else None
    if not topic_val or str(topic_val).strip() == "":
        return {
            "found": False,
            "source": topic_tab_name,
            "missing_tab": False,
            "empty_cell": True,
            "topic": "",
            "session_type": "REGULAR",
            "display_title": "",
            "reading_details": "",
            "holiday_note": "",
            "hijri_date": "",
            "duration": "",
            "display_date": _format_display_date(target_date_str, target_date_str),
        }

    meeting_topic = str(topic_val).strip()
    date_cell = utils.safe_execute(
        lambda: sun_tab.acell(date_cell_ref),
        label=f"read {topic_tab_name}!{date_cell_ref}",
    )
    raw_date = date_cell.value if date_cell else None
    display_date = _format_display_date(raw_date, target_date_str)
    session_type = classify_sunday_session(meeting_topic)

    return {
        "found": True,
        "source": topic_tab_name,
        "missing_tab": False,
        "empty_cell": False,
        "topic": meeting_topic,
        "session_type": session_type,
        "display_title": meeting_topic,
        "reading_details": "",
        "holiday_note": "",
        "hijri_date": "",
        "duration": "",
        "display_date": display_date,
    }


def _auto_top_up_sunday_schedule(target_db, meeting_name, baghdad_ctx):
    """
    Evergreen maintenance guard: if Sunday's 'Schedule' tab has fewer than 8 upcoming
    Sundays remaining, automatically append the next 52-week fellowship cycle with
    Umm al-Qura Hijri dates & Ramadan/Eid holiday notes, and email admins.
    """
    today_str = baghdad_ctx["today_str"]
    try:
        ws = utils.safe_execute(
            lambda: target_db.worksheet(_SCHEDULE_TAB_NAME),
            label="Sunday auto-top-up open Schedule",
        )
        values = utils.safe_execute(
            lambda: ws.get_all_values(),
            label="Sunday auto-top-up read Schedule",
        )
    except gspread.exceptions.WorksheetNotFound:
        return

    if not values or len(values) < 2:
        return

    headers = [str(h).strip() for h in values[0]]
    idx_map = {h: i for i, h in enumerate(headers)}
    if "Date" not in idx_map:
        return

    d_idx = idx_map["Date"]
    existing_dates_list = []
    for row_vals in values[1:]:
        iso_d = _extract_iso_date(row_vals[d_idx] if d_idx < len(row_vals) else "")
        if iso_d:
            existing_dates_list.append(iso_d)

    if not existing_dates_list:
        return

    existing_dates_list.sort()
    upcoming_count = sum(1 for d in existing_dates_list if d >= today_str)
    if upcoming_count >= _AUTO_TOPUP_THRESHOLD_WEEKS:
        return

    existing_dates_set = set(existing_dates_list)
    latest_d = datetime.strptime(existing_dates_list[-1], "%Y-%m-%d").date()
    start_sunday = latest_d + timedelta(days=7)
    if start_sunday.weekday() != 6:
        start_sunday = start_sunday + timedelta(days=(6 - start_sunday.weekday()) % 7)

    business_names = ["اجتماع العمل الأول", "اجتماع العمل الثاني", "اجتماع العمل الثالث", "اجتماع العمل الرابع"]
    business_idx = 0
    new_rows = []

    for i in range(_AUTO_TOPUP_WEEKS_TO_ADD):
        d_obj = start_sunday + timedelta(days=7 * i)
        iso_d = d_obj.strftime("%Y-%m-%d")
        if iso_d in existing_dates_set:
            continue

        hy, hm, hd, hname = _greg_to_hijri_makkah(d_obj)
        hijri_str = f"{hd} {hname} {hy}"
        holiday_note = _get_hijri_holiday_note(hm, hd)
        stype = _SUN_CYCLE_52_PATTERN[i % len(_SUN_CYCLE_52_PATTERN)]

        if stype == "BUSINESS":
            title = business_names[business_idx % len(business_names)]
            business_idx += 1
        else:
            title = _SUN_DEFAULT_TITLES[stype]

        reading = _SUN_DEFAULT_READINGS[stype]
        duration = _SUN_DEFAULT_DURATIONS.get(stype, "المدة الاعتيادية")
        quarter = f"Q{((i % 52) // 13) + 1}"

        new_rows.append([iso_d, hijri_str, holiday_note, stype, title, reading, duration, quarter])

    if not new_rows:
        return

    utils.safe_execute(
        lambda: ws.append_rows(new_rows, value_input_option="RAW"),
        label="Sunday auto-top-up append 52 weeks",
    )

    start_iso, end_iso = new_rows[0][0], new_rows[-1][0]
    admin_subject = f"🗓️ تمديد تلقائي لجدول {meeting_name} ({start_iso} → {end_iso})"
    admin_body = (
        f"مرحباً فريق الإدارة،\n\n"
        f"نظراً لبقاء أقل من ({_AUTO_TOPUP_THRESHOLD_WEEKS}) أسابيع قادمة في جدول {meeting_name}، "
        f"قام النظام تلقائياً بتوليد وإضافة ({len(new_rows)}) أحداً جديداً في نهاية تبويب {_SCHEDULE_TAB_NAME}:\n"
        f"• من: {start_iso}\n"
        f"• إلى: {end_iso}\n"
        f"• وفق الدورة السنوية المعتمدة (52 أسبوعاً — Q1 إلى Q4) مع التواريخ الهجرية وملاحظات رمضان والأعياد.\n\n"
        f"يمكنكم مراجعة الجدول أو تعديل أي أسبوع/عطلة أو تبديل موعد بوتقة التعافي من لوحة المشرفين في البوابة.\n"
    )
    utils.send_email(admin_subject, admin_body, config.ADMIN_EMAILS)
    print(f"🗓️ Auto-topped up Sunday Schedule with {len(new_rows)} weeks ({start_iso} -> {end_iso}).")


def _read_table_header_safe(ws, label, preserve_row_positions=False):
    """Read a worksheet via get_all_values() with exact 1-based column indices."""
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
        if preserve_row_positions or has_any:
            rows.append(row_dict)

    return pd.DataFrame(rows, columns=[hdr for _, hdr in keep_cols]), col_1based_map


# ==========================================
# 🛠️ SUNDAY MAINTENANCE (120-DAY LOGS + 90-DAY INACTIVE MEMBERS + AUTO SCHEDULE TOP-UP)
# ==========================================
def run_maintenance(client, meeting_info, baghdad_ctx):
    """Clean >120-day logs, delete >90-day inactive max-absence members, and auto-extend Schedule if <8 weeks remain."""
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

        try:
            reg_tab = utils.safe_execute(
                lambda: target_db.worksheet(config.REGISTRATION_TAB_NAME),
                label="Sunday maintenance open Registration",
            )
        except gspread.exceptions.WorksheetNotFound:
            return

        _auto_top_up_sunday_schedule(target_db, meeting_name, baghdad_ctx)

        last_seen = utils.cleanup_old_attendance_logs(target_db, now_baghdad)
        if last_seen is None:
            return

        if not policy.get("enable_90d_maintenance", True):
            return

        reg_df, _ = _read_table_header_safe(
            reg_tab,
            label="Sunday maintenance read Registration",
            preserve_row_positions=True,
        )
        if reg_df.empty:
            return

        email_col = utils.resolve_column_name(reg_df.columns, "email")
        abs_col = utils.resolve_column_name(reg_df.columns, "absences")
        if not email_col:
            print(f"⚠️ Sunday maintenance skipped on {target_id}: could not resolve Email column.")
            return

        cutoff_90 = now_baghdad - timedelta(days=config.MAINTENANCE_INACTIVE_MEMBER_DAYS)
        rows_to_delete = []
        deleted_maintenance_emails = []

        for idx, (_, row) in enumerate(reg_df.iterrows()):
            em = utils.extract_email_from_row(row, email_col)
            if not em:
                continue
            absences = utils.get_safe_absences(row, abs_col)
            if absences >= max_abs:
                last_active = last_seen.get(em)
                if not last_active or last_active < cutoff_90:
                    rows_to_delete.append(idx + 2)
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
    """Prepare Sunday Gmail invitation, Crucible parallel-room notice, or cancellation drafts from Schedule."""
    today_str = baghdad_ctx["today_str"]
    today_name = baghdad_ctx["today_name"]

    meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
    meeting_day = str(meeting_info.get("Meeting Day", today_name)).strip()
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    policy = config.get_meeting_policy(meeting_day)

    max_abs = int(meeting_info.get("Max Absences", policy["default_max_absences"]))
    invite_method = str(meeting_info.get("Invite Method", "BCC")).strip()
    utc_time_str = str(meeting_info.get("Meeting Time UTC", policy["default_utc_time"])).strip() or policy["default_utc_time"]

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
        reg_df, _ = _read_table_header_safe(reg_tab, label="read Sunday Registration values")
    except gspread.exceptions.WorksheetNotFound:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "لم يتم العثور على شيت (Registration).",
            "يرجى التأكد من اسم شيت التسجيل وأن يكون مطابقاً حرفياً لـ Registration",
        )
        return

    sched_entry = _lookup_sunday_schedule_entry(
        target_db, today_str, policy, allow_legacy_fallback=True
    )
    if sched_entry["missing_tab"]:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            f"لم يتم العثور على شيت ({_SCHEDULE_TAB_NAME}) أو الشيت الاحتياطي ({sched_entry['source']}).",
            f"يرجى التأكد من وجود تبويب ({_SCHEDULE_TAB_NAME}) أو ({sched_entry['source']}) في ملف الاجتماع.",
        )
        return

    if not sched_entry["found"]:
        if sched_entry["empty_cell"]:
            topic_cell_ref = policy.get("topic_cell", "F9")
            utils.send_halt_alert(
                meeting_name,
                target_id,
                f"الخلية {topic_cell_ref} في شيت ({sched_entry['source']}) فارغة.",
                f"يرجى إضافة موضوع الاجتماع في الخلية {topic_cell_ref}.",
            )
        else:
            utils.send_halt_alert(
                meeting_name,
                target_id,
                f"لم يتم العثور على موضوع لاجتماع اليوم ({today_str}) في شيت {sched_entry['source']}.",
                f"يرجى إضافة تاريخ اليوم والموضوع المقابل له في جدول {sched_entry['source']}.",
            )
        return

    session_type = sched_entry["session_type"]
    meeting_topic = sched_entry["topic"]
    display_date = sched_entry["display_date"]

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

    # Branch 1: Full CANCELLED (holidays/emergencies — portal gate completely closed)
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
            f"3) سيتم إعفاء جميع الأعضاء تلقائياً من احتساب الغياب والإيقاف في متابعة الغد."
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
            f"⏸️ Sunday meeting cancelled ({today_str}) — prepared cancellation notice draft for "
            f"{len(draft_result['drafted'])} eligible members."
        )
        return

    # Branch 2: CRUCIBLE night (regular meeting cancelled; portal stays OPEN for dedicated parallel Zoom room if enabled)
    if session_type == "CRUCIBLE":
        parallel_cfg = _load_sunday_crucible_parallel_settings(target_db, today_str, meeting_info)
        allow_parallel = parallel_cfg["allow_parallel"]
        parallel_link = parallel_cfg["parallel_link"]
        link_source = parallel_cfg["link_source"]

        dyn_time_html = utils.get_dynamic_time_html(utc_time_str, today_str)
        draft_result = {"drafted": [], "failed": [], "errors": []}

        if valid_emails:
            cruc_subject, cruc_body_html = _render_sunday_crucible_invite_email(
                today_name,
                today_str,
                display_date,
                dyn_time_html,
                sched_entry,
                allow_parallel=allow_parallel,
            )
            draft_result = utils.create_drafts_in_batches(
                cruc_subject,
                cruc_body_html,
                valid_emails,
                invite_method,
                is_html=True,
                static_to=config.STATIC_DRAFT_TO,
            )

        if allow_parallel and parallel_link:
            parallel_status_line = f"مفتوحة (القاعة المخصّصة جاهزة عبر {link_source}: {parallel_link})"
        elif allow_parallel and not parallel_link:
            parallel_status_line = (
                "⚠️ تنبيه عاجل: القاعة الموازية مفعّلة في Crucible_Config، لكن رابط Parallel Meeting Link "
                "(أو PARALLEL_LINK_OVERRIDE) غير مضبوط! يُرجى إضافته قبل موعد الاجتماع."
            )
        else:
            parallel_status_line = "مغلقة (PARALLEL_ZOOM_ENABLED = FALSE في Crucible_Config)"

        err_section = ""
        if draft_result["errors"]:
            err_lines = "\n".join([f"- {e}" for e in draft_result["errors"]])
            err_section = f"\n\n⚠️ أخطاء أثناء إنشاء المسودات:\n{err_lines}"

        admin_subject = f"🔥 تقرير مسودات ليلة البوتقة: {meeting_name} ({today_str})"
        admin_body = (
            f"مرحباً فريق الإدارة،\n\n"
            f"تم رصد أن اجتماع {meeting_name} بتاريخ ({today_str}) هو ليلة «بوتقة التعافي» (CRUCIBLE) في تبويب {sched_entry['source']}.\n"
            f"• حالة بوابة القاعة الموازية لبقية الأعضاء: {parallel_status_line}\n"
            f"• عدد الأعضاء المؤهلين الذين تم تجهيز المسودة لهم في Gmail: ({len(draft_result['drafted'])})\n"
            f"• ملاحظة: تم توضيح إلغاء الاجتماع الاعتيادي، وحالة البوابة للقاعة المخصّصة، والإعفاء التام من الغياب في نص المسودة.\n"
            f"• في متابعة صباح الغد (الإثنين): سيتم إعفاء جميع الأعضاء تلقائياً من الغياب مع شكر من حضر في القاعة الموازية."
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
            session_type="CRUCIBLE",
            status=run_status,
            details=(
                f"CrucibleNoticeDrafted={len(draft_result['drafted'])}, "
                f"Failed={len(draft_result['failed'])}, "
                f"ParallelEnabled={allow_parallel}, LinkSource={link_source}"
            ),
        )
        print(
            f"🔥 Sunday CRUCIBLE ({today_str}) — prepared notice draft for "
            f"{len(draft_result['drafted'])} eligible members (allow_parallel={allow_parallel}, link={link_source})."
        )
        return

    # Branch 3: Regular / Step / Literature / Business / Gulf Day Sunday
    if not valid_emails:
        print(f"ℹ️ No eligible Sunday invite recipients for {meeting_name} ({today_str}).")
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

    print(f"🏷️ Sunday session [{session_type}] from '{sched_entry['source']}': {meeting_topic}")
    dyn_time_html = utils.get_dynamic_time_html(utc_time_str, today_str)
    subject, body_html = _render_sunday_invite_email(
        today_name,
        today_str,
        display_date,
        meeting_topic,
        dyn_time_html,
        sched_entry,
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
        details=f"Source={sched_entry['source']}, Drafted={len(draft_result['drafted'])}, Failed={len(draft_result['failed'])}, Topic={meeting_topic[:80]}",
    )


# ==========================================
# 📊 MONDAY FOLLOW-UP (ABSENCES, SUSPENSION & AUTOMATIC EXEMPTIONS)
# ==========================================
def _extract_yesterday_attendees(target_db, yesterday_date_str):
    """Read Attendance safely and return (yesterday_attendees_set, all_historical_attendees_set, tab_exists)."""
    check_in_tab = utils.get_attendance_worksheet(target_db)
    if check_in_tab is None:
        return set(), set(), False

    check_in_df, _ = _read_table_header_safe(check_in_tab, label="read Sunday Attendance (followup)")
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

    return yesterday_attendees, all_historical_attendees, True


def run_followup(client, master_spreadsheet, meeting_info, baghdad_ctx):
    """Process yesterday's Sunday attendance, honor CANCELLED/CRUCIBLE exemptions, update absences, and notify."""
    yesterday_date_str = baghdad_ctx["yesterday_date_str"]
    yesterday_name = baghdad_ctx["yesterday_name"]

    meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
    meeting_day = str(meeting_info.get("Meeting Day", yesterday_name)).strip()
    target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
    policy = config.get_meeting_policy(meeting_day)
    max_abs = int(meeting_info.get("Max Absences", policy["default_max_absences"]))

    if utils.has_completed_run(master_spreadsheet, yesterday_date_str, meeting_day, "FOLLOWUP"):
        print(f"⏭️ Skipping Sunday follow-up for {meeting_name} ({yesterday_date_str}): already completed in Run Log.")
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

    sched_entry = _lookup_sunday_schedule_entry(
        target_db, yesterday_date_str, policy, allow_legacy_fallback=False
    )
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
            f"تم تخطي احتساب الغيابات بالكامل ولم يتم تعديل سجل الأعضاء أو إيقاف دعوات أي عضو.\n"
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
            details=f"Exempted absences & suspensions (cancelled): {reason_line[:80]}",
        )
        print(f"⏸️ Sunday follow-up exempted ({yesterday_date_str}): session was CANCELLED.")
        return

    if resolved_session_type == "CRUCIBLE" or logged_session_type == "CRUCIBLE":
        yesterday_attendees, _, _ = _extract_yesterday_attendees(target_db, yesterday_date_str)
        valid_attendees = sorted([e for e in yesterday_attendees if e and e != "nan" and "@" in e])
        failure_entries = []

        if valid_attendees:
            contrib_subject, contrib_body = templates.build_contribution_email(yesterday_name)
            res = utils.send_bcc_in_batches(contrib_subject, contrib_body, valid_attendees, is_html=True)
            failure_entries.extend([f"[إيميل المساهمة - القاعة الموازية] {e}" for e in res["errors"]])

        err_section = ""
        if failure_entries:
            err_section = "\n\n⚠️ أخطاء إرسال:\n" + "\n".join([f"- {e}" for e in failure_entries])

        admin_subject = f"🔥 إعفاء تلقائي من غيابات {meeting_name} ({yesterday_date_str}) — بوتقة التعافي"
        admin_body = (
            f"مرحباً فريق الإدارة،\n\n"
            f"نظراً لأن اجتماع {meeting_name} بتاريخ ({yesterday_date_str}) كان جلسة «بوتقة التعافي»، "
            f"تم تطبيق الإعفاء التام من الغياب تلقائياً دون تعديل عداد الغيابات أو إيقاف دعوات أي عضو.\n"
            f"عدد من سجلوا حضورهم في القاعة الموازية وتم شكرهم: ({len(valid_attendees)})."
            f"{err_section}\n"
        )
        utils.send_email(admin_subject, admin_body, config.ADMIN_EMAILS)

        run_status = "SUCCESS" if not failure_entries else "PARTIAL"
        utils.record_run_log(
            master_spreadsheet,
            yesterday_date_str,
            meeting_day,
            meeting_name,
            "FOLLOWUP",
            session_type="CRUCIBLE",
            status=run_status,
            details=f"Exempted absences (CRUCIBLE), ParallelRoomThanked={len(valid_attendees)}",
        )
        print(f"🔥 Sunday follow-up exempted ({yesterday_date_str}): CRUCIBLE night (thanked={len(valid_attendees)}).")
        return

    try:
        reg_tab = utils.safe_execute(
            lambda: target_db.worksheet(config.REGISTRATION_TAB_NAME),
            label="open Sunday Registration tab (followup)",
        )
        reg_df, reg_col_map = _read_table_header_safe(
            reg_tab,
            label="read Sunday Registration (followup)",
            preserve_row_positions=True,
        )
    except gspread.exceptions.WorksheetNotFound:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "شيت التسجيل مفقود أثناء فحص الغيابات.",
            "مطابقة الاسم مع Registration",
        )
        return

    yesterday_attendees, all_historical_attendees, att_exists = _extract_yesterday_attendees(
        target_db, yesterday_date_str
    )
    if not att_exists:
        utils.send_halt_alert(
            meeting_name,
            target_id,
            "شيت سجل الحضور (Attendance) مفقود.",
            "إنشاء الشيت أو تسميته بـ Attendance حرفياً لمنع مسح بيانات الأعضاء.",
        )
        return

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

        abs_col_idx = reg_col_map[abs_col_name]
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
                if new_absences < max_abs and email_addr in all_historical_attendees:
                    absent_yesterday.append(email_addr)
            elif current_absences > 0:
                new_absences = 0

            cells_to_update[idx].value = new_absences

            if new_absences >= max_abs:
                suspended_emails.append(email_addr)
                if current_absences < max_abs:
                    newly_suspended_emails.append(email_addr)

        utils.safe_execute(
            lambda: reg_tab.update_cells(cells_to_update, value_input_option="RAW"),
            label="update Sunday Absences",
        )

    failure_entries = []

    if valid_attendees:
        contrib_subject, contrib_body = templates.build_contribution_email(yesterday_name)
        res = utils.send_bcc_in_batches(contrib_subject, contrib_body, valid_attendees, is_html=True)
        failure_entries.extend([f"[إيميل المساهمة] {e}" for e in res["errors"]])

    if newly_suspended_emails:
        susp_subject, susp_body = templates.build_sunday_suspension_email(yesterday_name)
        res = utils.send_bcc_in_batches(susp_subject, susp_body, newly_suspended_emails, is_html=False)
        failure_entries.extend([f"[إشعار إيقاف الدعوات] {e}" for e in res["errors"]])

    if absent_yesterday:
        miss_subject, miss_body = templates.build_we_miss_you_email(yesterday_name)
        res = utils.send_bcc_in_batches(miss_subject, miss_body, absent_yesterday, is_html=False)
        failure_entries.extend([f"[رسالة نفتقدك] {e}" for e in res["errors"]])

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
        session_type=resolved_session_type,
        status=run_status,
        details=f"Attended={len(valid_attendees)}, AbsentNotified={len(absent_yesterday)}, NewlySuspended={len(newly_suspended_emails)}",
    )

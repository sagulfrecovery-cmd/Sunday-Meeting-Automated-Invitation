import html

import config
import utils


_SUNDAY_TYPE_LABELS = {
    "STEP_1": "تطبيق الخطوة الأولى",
    "STEP_10": "تطبيق الخطوة العاشرة",
    "LITERATURE": "قراءة من الأدبيات",
    "CRUCIBLE": "بوتقة التعافي (مع قاعة موازية لبقية الأعضاء)",
    "BUSINESS": "اجتماع عمل",
    "GULF_DAY": "احتفالية يوم الخليج",
    "CANCELLED": "اجتماع ملغى",
    "REGULAR": "قراءة من",
}


def _resolve_sunday_type_label(session_type):
    """Map Sunday Schedule Session_Type to a natural Arabic label (backward-compatible default)."""
    key = str(session_type or "").strip().upper()
    return _SUNDAY_TYPE_LABELS.get(key, "قراءة من")


# ==========================================
# 📩 INVITATION EMAIL TEMPLATES
# ==========================================
def build_sunday_invite(
    today_name,
    today_str,
    display_date,
    meeting_topic,
    dyn_time_html,
    session_type="REGULAR",
    display_title="",
    reading_details="",
    holiday_note="",
    hijri_date="",
    duration="",
    allow_parallel=True,
):
    """Return (subject, html_body) for the Sunday meeting invitation (routes CRUCIBLE to its dedicated template)."""
    if str(session_type or "").strip().upper() == "CRUCIBLE":
        return build_sunday_crucible_invite(
            today_name=today_name,
            today_str=today_str,
            display_date=display_date,
            dyn_time_html=dyn_time_html,
            allow_parallel=allow_parallel,
            display_title=display_title,
            reading_details=reading_details,
            holiday_note=holiday_note,
            hijri_date=hijri_date,
            duration=duration,
        )

    subject = f"دعوة زمالة الخليج - {today_str}"

    safe_day = html.escape(str(today_name or ""))
    safe_date = html.escape(str(display_date or today_str))
    safe_topic = html.escape(str(meeting_topic or ""))
    safe_title = html.escape(str(display_title or "").strip())
    safe_details = html.escape(str(reading_details or "").strip())
    safe_holiday = html.escape(str(holiday_note or "").strip())
    safe_hijri = html.escape(str(hijri_date or "").strip())
    safe_duration = html.escape(str(duration or "").strip()) or "70 دقيقة"

    type_label = html.escape(_resolve_sunday_type_label(session_type))

    if safe_title and safe_details and safe_details not in safe_title:
        topic_block_html = (
            f"🔵🔷🔹📖 <b>{safe_title}</b> 🔹🔷🔵<br>"
            f"<div style='margin-top:6px;font-size:15px;color:#1e3a8a;'>📚 <b>القراءة / التفاصيل:</b> {safe_details}</div>"
        )
    else:
        topic_block_html = f"🔵🔷🔹📖 <b>{safe_topic}</b> 🔹🔷🔵"

    hijri_line = f"<br>🌙 <b>التاريخ الهجري:</b> {safe_hijri}" if safe_hijri else ""
    holiday_line = (
        f"<br>🕌 <b>المناسبة:</b> <span style='color:#065f46;font-weight:bold;'>{safe_holiday}</span>"
        if safe_holiday
        else ""
    )

    body_html = f"""<div dir="rtl" style="text-align: right; font-family: Arial; font-size: 16px; line-height: 1.6;">
        👨🏻‍💻👩🏻‍💻 <b>يـرجـى قـــراءة الإعـــلان جــيــداً</b><br><br>
        &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;تـــدعـــوكــــم<br>
        &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;༺☆» <b>زمـــالــة الـــخــلـــيـــج</b> »☆༻<br><br>
        &nbsp;&nbsp;&nbsp;&nbsp;«☆«☆«☆«☆📖📚📖☆ »☆»☆»☆»<br><br>
        🌅 <b>الـيـوم:</b> {safe_day}<br>
        🗓 <b>الـتـاريـخ:</b> {safe_date}{hijri_line}{holiday_line}<br><br>
        ✍🏼 <b>نـوع الاجـتمـاع:</b> {type_label}<br><br>
        {topic_block_html}<br><br><br>
        🙋🏻‍♀️🙋🏻 <b>تــنــبــيــه هــام:</b><br>
        الـحـضـور فـقـط وحـصـراً لأعـضـاء مـجـمـوعـة زمـالـة الـخـلـيـج الأم<br><br>
        ༺» مدة الاجـتـمـاع: {safe_duration} «༻<br>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        📟 <b>بداية وقت الاجتماع</b><br>
        <div style="direction: ltr; text-align: right;">{dyn_time_html}</div>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        سـيــتـم غــلــق الـغـرفــة بـعـد «20 دقيقة» من بدء الاجتماع<br>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        🔗 <b>رابط تسجيل الدخول للاجتماع (البوابة):</b><br>
        <a href="{config.PORTAL_LINK}">{config.PORTAL_LINK}</a><br><br>
        بـانتـظـار حضوركم !<br>نـحــن بـالـفــعـل نـتـعـافـى 🙏🏼</div>"""
    return subject, body_html


def build_sunday_crucible_invite(
    today_name,
    today_str,
    display_date,
    dyn_time_html,
    allow_parallel=True,
    display_title="",
    reading_details="",
    holiday_note="",
    hijri_date="",
    duration="",
):
    """
    Return (subject, html_body) for Sunday Crucible night:
      - Clarifies that the regular Sunday meeting is cancelled tonight due to the monthly
        Crucible of Recovery (for pre-registered/confirmed members via their emailed Meet links).
      - When allow_parallel=True: clarifies that the portal stays OPEN at the regular time
        to enter today's dedicated parallel Zoom room for all other Sunday members.
      - When allow_parallel=False: clarifies that the portal gate is closed tonight.
      - Always highlights full absence exemption for all Sunday members.
    """
    safe_day = html.escape(str(today_name or "الأحد"))
    safe_date = html.escape(str(display_date or today_str))
    safe_title = html.escape(str(display_title or "").strip() or "اجتماع بوتقة التعافي")
    safe_holiday = html.escape(str(holiday_note or "").strip())
    safe_hijri = html.escape(str(hijri_date or "").strip())
    safe_portal = html.escape(str(config.PORTAL_LINK), quote=True)

    date_line = f"{safe_date} ({safe_hijri})" if safe_hijri else safe_date
    holiday_row = (
        f'<div style="margin-top:8px;font-size:14px;color:#065f46;font-weight:700;">🌙 المناسبة: {safe_holiday}</div>'
        if safe_holiday
        else ""
    )

    if allow_parallel:
        subject = f"🔥 إشعار اجتماع الأحد ({today_str}) — بوتقة التعافي + قاعة زوم مخصصة لبقية الأعضاء"
        portal_section = f"""
  <div style="background:#eff6ff;border:1px solid #bfdbfe;border-right:5px solid #2563eb;border-radius:10px;padding:15px 17px;margin-bottom:14px;">
    <div style="font-size:16px;font-weight:800;color:#1e40af;margin-bottom:6px;">🤝 لبقية أعضاء الأحد (غير المسجّلين في البوتقة): البوابة مفتوحة!</div>
    <div style="font-size:14.5px;color:#1e293b;">
      سيبقى <b>رابط بوابة زمالة الخليج مفتوحاً</b> في نفس موعد الاجتماع للدخول إلى <b>قاعة Zoom مخصّصة لهذا اليوم (الاجتماع الموازي)</b> للقراءة والمشاركة مع إخوتكم في الزمالة.<br>
      <span style="color:#475569;font-size:13.5px;">⏳ ملاحظة: تُغلق البوابة بعد «20 دقيقة» من بدء الاجتماع كالمعتاد.</span>
    </div>
    <hr style="border:0;border-top:1px solid #cbd5e1;margin:12px 0;">
    <div style="font-size:14.5px;font-weight:700;color:#0f172a;margin-bottom:4px;">📟 بداية وقت القاعة الموازية:</div>
    <div style="direction:ltr;text-align:right;">{dyn_time_html}</div>
    <hr style="border:0;border-top:1px solid #cbd5e1;margin:12px 0;">
    <div style="font-size:14.5px;">
      🔗 <b>رابط الدخول للقاعة المخصّصة اليوم عبر البوابة:</b><br>
      <a href="{safe_portal}" style="color:#1d4ed8;font-weight:bold;">{safe_portal}</a>
    </div>
  </div>
  <div style="background:#fff7ed;border:1px solid #fed7aa;border-right:5px solid #ea580c;border-radius:10px;padding:13px 16px;margin-bottom:14px;font-size:14px;color:#7c2d12;">
    📩 <b>للأعضاء المؤكدين في «بوتقة التعافي»:</b> يُرجى الدخول مباشرة عبر روابط <b>Google Meet</b> الخاصة المرسلة إلى بريدكم الإلكتروني (ولا حاجة للدخول عبر البوابة).
  </div>
"""
    else:
        subject = f"🔥 إشعار اجتماع الأحد ({today_str}) — بوتقة التعافي (إلغاء الاجتماع الاعتيادي وإعفاء الغياب)"
        portal_section = """
  <div style="background:#fff7ed;border:1px solid #fed7aa;border-right:5px solid #ea580c;border-radius:10px;padding:14px 16px;margin-bottom:14px;font-size:14.5px;color:#7c2d12;">
    🔒 <b>قاعة البوابة مغلقة الليلة:</b> لا تتوفر قاعة موازية هذا الشهر.<br>
    📩 <b>للأعضاء المؤكدين في «بوتقة التعافي»:</b> يُرجى الدخول مباشرة عبر روابط <b>Google Meet</b> الخاصة المرسلة إلى بريدكم الإلكتروني.<br>
    🤝 <b>لبقية الإخوة والأخوات:</b> يمكنكم استثمار الوقت في مكالمة تعافٍ مع الموجّه أو أحد رفاق الزمالة أو كتابة جرد شخصي.
  </div>
"""

    body_html = f"""
<div dir="rtl" style="direction:rtl;text-align:right;font-family:Tahoma,Arial,sans-serif;max-width:620px;margin:0 auto;color:#0f172a;line-height:1.8;">
  <div style="background:#fef2f2;border:1px solid #fecaca;border-right:5px solid #dc2626;border-radius:10px;padding:16px 18px;margin-bottom:14px;">
    <div style="font-size:18px;font-weight:800;color:#991b1b;margin-bottom:6px;">🔥 الليلة موعد «{safe_title}» الشهرية</div>
    <div style="font-size:14.5px;color:#1e293b;">
      الإخوة والأخوات الأعزاء في <b>زمالة الخليج</b>،<br>
      نحيطكم علماً بأن <b>اجتماع الأحد الاعتيادي ملغى الليلة</b> ({safe_day} — <b>{date_line}</b>) نظراً لانعقاد الجلسة الشهرية المغلقة لـ <b>«بوتقة التعافي»</b> (المخصّصة للمسجّلين مسبقاً).
    </div>
    {holiday_row}
  </div>
  {portal_section}
  <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-right:5px solid #16a34a;border-radius:10px;padding:14px 16px;margin-bottom:14px;font-size:14px;color:#14532d;">
    ✅ <b>إعفاء تام من الغياب:</b> جميع أعضاء اجتماع الأحد معفيّون تلقائياً من احتساب الغياب لهذه الليلة (سواء حضرتم القاعة الموازية أم لا)، ولن يتأثر سجل الحضور أو العضوية لأي عضو.
  </div>
  <div style="font-size:14px;color:#334155;">
    نلقاكم على خير،<br>
    <b>نحن بالفعل نتعافى! 🙏🏼<br>خدمة زمالة الخليج</b>
  </div>
</div>
""".strip()
    return subject, body_html


def build_wednesday_invite(today_name, today_str, meeting_topic, dyn_time_html):
    """Return (subject, html_body) for the Wednesday (and generic) meeting invitation."""
    subject = f"دعوة زمالة الخليج - {today_str}"
    safe_day = html.escape(str(today_name or ""))
    safe_date = html.escape(str(today_str or "").replace("-", "/"))
    safe_topic = html.escape(str(meeting_topic or ""))

    body_html = f"""<div dir="rtl" style="text-align: right; font-family: Arial; font-size: 16px; line-height: 1.6;">
        ༺ يرجى قراءة الإعلان جيدًا ༻<br><br>
        تدعوكم ༺ زمالة الخليج ༻ إلى اجتماع اليوم: <b>{safe_topic}</b><br>
        {safe_day} الموافق {safe_date}<br><br>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        📟 <b>بداية وقت الاجتماع</b><br>
        <div style="direction: ltr; text-align: right;">{dyn_time_html}</div>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        🔗 <b>للتسجيل والحصول على رابط الدخول، يرجى استخدام بوابة زمالة الخليج:</b><br>
        <a href="{config.PORTAL_LINK}">{config.PORTAL_LINK}</a><br><br>
        نحن بالفعل نتعافى!</div>"""
    return subject, body_html


def build_cancellation_notice_email(meeting_name, day_name, date_str, sched_entry):
    """Return (subject, html_body) for a unified RTL full-cancellation notice draft (gate closed)."""
    sched_entry = sched_entry or {}
    display_title = str(sched_entry.get("display_title", "")).strip() or "اجتماع ملغى"
    reading_details = str(sched_entry.get("reading_details", "")).strip()
    holiday_note = str(sched_entry.get("holiday_note", "")).strip()
    hijri_date = str(sched_entry.get("hijri_date", "")).strip()

    esc_name = html.escape(str(meeting_name or ""))
    esc_day = html.escape(str(day_name or ""))
    esc_date = html.escape(str(date_str or ""))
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


# ==========================================
# 💬 MEMBER FOLLOW-UP & MAINTENANCE EMAILS
# ==========================================
def build_contribution_email(yesterday_name):
    """Return (subject, html_body) for the post-meeting thank-you & 7th Tradition email."""
    subject = "شكراً لحضورك ومساهمتك في استمرار زمالة الخليج"
    safe_day = html.escape(str(yesterday_name or ""))
    body_html = f"""<div dir="rtl" style="text-align: right; font-family: Arial; font-size: 16px; line-height: 1.8; color: #333;">
        <p>مرحباً،</p>
        <p>سعدنا بحضورك معنا في اجتماع أمس (<b>{safe_day}</b>)، ونتمنى لك دوام التعافي والسلامة.</p>
        <p>انطلاقاً من التقليد السابع (الاكتفاء الذاتي)، وبما أن اجتماعاتنا تعتمد على اشتراك مدفوع لبرنامج <b>Zoom</b>، نذكّركم بباب المساهمة الاختيارية لدعم استمرار الغرفة. ونظراً لتواجد أعضائنا في عدة دول، نعتمد حالياً على تغطية الاشتراك عبر متجر <b>Apple Store</b> من خلال شراء بطاقات <b>Apple Gift Cards (للمتجر الأمريكي - US Market)</b>.</p>
        <p><b>للاطلاع على تفاصيل وخطوات المساهمة:</b><br>
        <a href="{config.CONTRIBUTION_LINK}" style="color: #1565c0; font-weight: bold;">اضغط هنا لصفحة المساهمة في زمالة الخليج</a></p>
        <p style="color: #555; font-size: 14px;"><i>(ملاحظة: المساهمة اختيارية تماماً وحسب الاستطاعة، وحضورك معنا هو الأهم دائماً).</i></p>
        <p>شاكرين دعمكم الدائم،<br>نحن بالفعل نتعافى! 🙏🏼</p>
    </div>"""
    return subject, body_html


def build_sunday_suspension_email(yesterday_name):
    """Return (subject, plain_body) sent once when a Sunday member reaches max absences."""
    subject = "تنبيه بخصوص الغيابات وإيقاف الدعوات - زمالة الخليج"
    body = (
        f"نظراً لتجاوز الحد الأقصى للغيابات، تم إيقاف إرسال دعوات اجتماع {yesterday_name} لك مؤقتاً. "
        f"لا يزال تسجيلك فعالاً؛ وللعودة واستئناف استلام الدعوات تلقائياً، يمكنك ببساطة الدخول "
        f"وتسجيل حضورك في الاجتماع القادم عبر بوابة الخليج: {config.PORTAL_LINK}\n"
        f"(علماً بأن الحساب يُحذف تلقائياً في حال استمرار الانقطاع لمدة 90 يوماً)."
    )
    return subject, body


def build_wednesday_removal_email():
    """Return (subject, plain_body) sent when a Wednesday member is deleted on max absences."""
    subject = "تنبيه بخصوص الغيابات - زمالة الخليج"
    body = (
        "نظرا لتجاوز الحد الاقصى للغيابات لن يتم ارسال الدعوات لك مستقبلا وقد تم حذف ايميلك من السجلات. "
        f"تستطيع استلام الدعوات عن طريق اعادة التسجيل في اجتماع الخليج من بوابة الخليج: {config.PORTAL_LINK}"
    )
    return subject, body


def build_we_miss_you_email(yesterday_name):
    """Return (subject, plain_body) for active historical members who missed yesterday's meeting."""
    subject = "نفتقدك في زمالة الخليج"
    body = (
        f"مرحباً،\n\n"
        f"لاحظنا عدم حضورك لاجتماعنا أمس ({yesterday_name})، ونتمنى أن تكون بخير.\n"
        f"نفتقد تواجدك معنا، ونتطلع لرؤيتك في الاجتماع القادم.\n\n"
        f"نحن بالفعل نتعافى!"
    )
    return subject, body


def build_maintenance_removal_email(meeting_day_name):
    """Return (subject, plain_body) sent when an inactive member is deleted after 90 days."""
    subject = "تنبيه بخصوص حذف السجل - زمالة الخليج"
    body = (
        f"نظراً لاستمرار الغياب والانقطاع لمدة 90 يوماً، تم حذف إيميلك من سجلات اجتماع {meeting_day_name}. "
        f"يمكنك العودة واستلام الدعوات مجدداً في أي وقت عن طريق إعادة التسجيل في اجتماع الخليج "
        f"من خلال بوابة الخليج: {config.PORTAL_LINK}"
    )
    return subject, body


# ==========================================
# 📊 ADMIN REPORTS & HEARTBEAT TEMPLATES
# ==========================================
def build_admin_invite_report(
    meeting_name,
    today_str,
    valid_emails,
    warned_emails,
    suspended_emails,
    failure_entries=None,
):
    """Return (subject, html_body) for the admin invitation preparation summary."""
    subject = f"📊 تقرير دعوات: {meeting_name} - {today_str}"
    safe_name = html.escape(str(meeting_name or ""))
    failure_html = utils.format_delivery_failures_html(failure_entries or [])
    body_html = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6;">
        <h3>✅ تم تجهيز مسودات دعوات اجتماع ({safe_name}) بنجاح!</h3>
        <h4 style="color: #2e7d32;">📩 المستلمون للدعوة ({len(valid_emails)}):</h4><ul>{utils.format_html_list(valid_emails)}</ul>
        <h4 style="color: #f57c00;">⚠ أعضاء تحت الإنذار ({len(warned_emails)}):</h4><ul>{utils.format_html_list(warned_emails)}</ul>
        <h4 style="color: #c62828;">⛔ أعضاء تجاوزوا حد الغياب ومُعلقين ({len(suspended_emails)}):</h4><ul>{utils.format_html_list(suspended_emails)}</ul>
        {failure_html}
    </div>"""
    return subject, body_html


def build_admin_followup_report(
    meeting_name,
    yesterday_name,
    valid_attendees,
    absent_yesterday,
    policy_type,
    deleted_emails=None,
    newly_suspended_emails=None,
    suspended_emails=None,
    failure_entries=None,
):
    """Return (subject, html_body) for the post-meeting attendance & absence admin report."""
    deleted_emails = deleted_emails or []
    newly_suspended_emails = newly_suspended_emails or []
    suspended_emails = suspended_emails or []
    safe_name = html.escape(str(meeting_name or ""))
    failure_html = utils.format_delivery_failures_html(failure_entries or [])

    if policy_type == "immediate_delete":
        status_section_html = (
            f'<h4 style="color: #b71c1c;">🗑️ أعضاء تجاوزوا الحد وتم حذفهم وإرسال إشعار لهم ({len(deleted_emails)}):</h4>'
            f"<ul>{utils.format_html_list(deleted_emails)}</ul>"
        )
    else:
        status_section_html = f"""<h4 style="color: #e65100;">🔕 أعضاء بلغوا الحد اليوم وتم إرسال إشعار إيقاف الدعوات لهم ({len(newly_suspended_emails)}):</h4><ul>{utils.format_html_list(newly_suspended_emails)}</ul>
        <h4 style="color: #c62828;">⛔ إجمالي الأعضاء الذين تجاوزوا الحد ومُعلقين ({len(suspended_emails)}):</h4><ul>{utils.format_html_list(suspended_emails)}</ul>"""

    subject = f"📊 تقرير المتابعة (الحضور والغيابات): {meeting_name} - {yesterday_name}"
    body_html = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6;">
        <h3>✅ تم فحص الحضور لاجتماع ({safe_name}) وتحديث الشيت!</h3>
        <h4 style="color: #2e7d32;">💚 أعضاء حضروا وتم إرسال إيميل المساهمة لهم ({len(valid_attendees)}):</h4><ul>{utils.format_html_list(valid_attendees)}</ul>
        <h4 style="color: #1565c0;">⚠️ أعضاء حقيقيون غابوا وتم إرسال رسائل تذكير لهم ({len(absent_yesterday)}):</h4><ul>{utils.format_html_list(absent_yesterday)}</ul>
        {status_section_html}
        {failure_html}
    </div>"""
    return subject, body_html


def build_admin_maintenance_report(meeting_name, today_str, unique_deleted, failure_entries=None):
    """Return (subject, html_body) for the 90-day automatic maintenance deletion report."""
    subject = f"🗑️ تقرير الصيانة (حذف بعد 90 يوماً): {meeting_name} - {today_str}"
    safe_name = html.escape(str(meeting_name or ""))
    failure_html = utils.format_delivery_failures_html(failure_entries or [])
    body_html = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6;">
        <h3>🗑️ تقرير الصيانة التلقائية ({safe_name})</h3>
        <p>تم حذف الأعضاء التالية إيميلاتهم بسبب الانقطاع لمدة 90 يوماً وإرسال إشعار لهم مع رابط البوابة ({len(unique_deleted)}):</p>
        <ul>{utils.format_html_list(unique_deleted)}</ul>
        {failure_html}
    </div>"""
    return subject, body_html


def build_heartbeat_email(today_name, today_str):
    """Return (subject, html_body) sent on idle days to confirm automation health."""
    subject = f"🤖 نبضة الروبوت: النظام مستقر ({today_name})"
    safe_day = html.escape(str(today_name or ""))
    safe_date = html.escape(str(today_str or ""))
    body_html = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6;">
        <h3>🤖 الروبوت يعمل بنجاح!</h3>
        <p>مرحباً،</p>
        <p>الروبوت مستيقظ ويعمل بشكل طبيعي اليوم <b>{safe_day} ({safe_date})</b>.</p>
        <p>لا توجد مهام دعوات أو متابعة غيابات مجدولة لهذا اليوم. جميع الأنظمة مستقرة.</p>
        <hr><small style="color: gray;">هذه رسالة تلقائية للتأكد من عمل الأتمتة.</small>
    </div>"""
    return subject, body_html

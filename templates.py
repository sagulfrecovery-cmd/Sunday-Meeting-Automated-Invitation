import config
import utils


# ==========================================
# 📩 INVITATION EMAIL TEMPLATES
# ==========================================
def build_sunday_invite(today_name, today_str, display_date, meeting_topic, dyn_time_html):
    """Return (subject, html_body) for the regular Sunday meeting invitation."""
    subject = f"دعوة زمالة الخليج - {today_str}"
    body_html = f"""<div dir="rtl" style="text-align: right; font-family: Arial; font-size: 16px; line-height: 1.6;">
        👨🏻‍💻👩🏻‍💻 <b>يـرجـى قـــراءة ا لاعـــلان جــيــدا</b><br><br>
        &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;تـــدعـــوكــــم<br>
        &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;༺☆» <b>زمـــالــة الـــخــلـــيـــج</b> »☆༻<br><br>
        &nbsp;&nbsp;&nbsp;&nbsp;«☆«☆«☆«☆📖📚📖☆ »☆»☆»☆»<br><br>
        🌅 <b>الـيـوم:</b> {today_name}<br>
        🗓 <b>الـتـاريـخ:</b> {display_date}<br><br>
        ✍🏼 <b>نـوع الاجـتمـاع:</b> قـــراءه مـــن<br><br>
        🔵🔷🔹📖 <b>{meeting_topic}</b> 🔹🔷🔵<br><br><br>
        🙋🏻‍♀️🙋🏻 <b>تــنــبــيــه هــام:</b><br>
        الـحـضـوره فـقـط وحـصـرا لاعـضـاء مـجـمـوعـة زمـالـة الـخـلـيـج الام<br><br>
        ༺» مدة الأجـتـمـاع: 70 دقيقة «༻<br>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        📟 <b>بداية وقت الاجتماع</b><br>
        <div style="direction: ltr; text-align: right;">{dyn_time_html}</div>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        سـيــتـم غــلــق الـغـرفــة بـعـد «20 دقيقة» من بدء الاجتماع<br>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        🔗 <b>رابط تسجيل الدخول للاجتماع (البوابة):</b><br>
        <a href="{config.PORTAL_LINK}">{config.PORTAL_LINK}</a><br><br>
        بـأنـتـظـار حضوركم !<br>نـحــن بـالـفــعـل نـتـعـافـى 🙏🏼</div>"""
    return subject, body_html


def build_wednesday_invite(today_name, today_str, meeting_topic, dyn_time_html):
    """Return (subject, html_body) for the Wednesday (and generic) meeting invitation."""
    subject = f"دعوة زمالة الخليج - {today_str}"
    body_html = f"""<div dir="rtl" style="text-align: right; font-family: Arial; font-size: 16px; line-height: 1.6;">
        ༺ يرجى قراءة الإعلان جيدًا ༻<br><br>
        تدعوكم ༺ زمالة الخليج ༻ إلى اجتماع اليوم: <b>{meeting_topic}</b><br>
        {today_name} الموافق {today_str.replace('-', '/')}<br><br>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        📟 <b>بداية وقت الاجتماع</b><br>
        <div style="direction: ltr; text-align: right;">{dyn_time_html}</div>
        <hr style="border: 0; border-top: 1px solid #ccc; margin: 15px 0;">
        🔗 <b>للتسجيل والحصول على رابط الدخول، يرجى استخدام بوابة زمالة الخليج:</b><br>
        <a href="{config.PORTAL_LINK}">{config.PORTAL_LINK}</a><br><br>
        نحن بالفعل نتعافى!</div>"""
    return subject, body_html


# ==========================================
# 💬 MEMBER FOLLOW-UP & MAINTENANCE EMAILS
# ==========================================
def build_contribution_email(yesterday_name):
    """Return (subject, html_body) for the post-meeting thank-you & 7th Tradition email."""
    subject = "شكراً لحضورك ومساهمتك في استمرار زمالة الخليج"
    body_html = f"""<div dir="rtl" style="text-align: right; font-family: Arial; font-size: 16px; line-height: 1.8; color: #333;">
        <p>مرحباً،</p>
        <p>سعدنا بحضورك معنا في اجتماع أمس (<b>{yesterday_name}</b>)، ونتمنى لك دوام التعافي والسلامة.</p>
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
    failure_html = utils.format_delivery_failures_html(failure_entries or [])
    body_html = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6;">
        <h3>✅ تم تجهيز مسودات دعوات اجتماع ({meeting_name}) بنجاح!</h3>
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
        <h3>✅ تم فحص الحضور لاجتماع ({meeting_name}) وتحديث الشيت!</h3>
        <h4 style="color: #2e7d32;">💚 أعضاء حضروا وتم إرسال إيميل المساهمة لهم ({len(valid_attendees)}):</h4><ul>{utils.format_html_list(valid_attendees)}</ul>
        <h4 style="color: #1565c0;">⚠️ أعضاء حقيقيون غابوا وتم إرسال رسائل تذكير لهم ({len(absent_yesterday)}):</h4><ul>{utils.format_html_list(absent_yesterday)}</ul>
        {status_section_html}
        {failure_html}
    </div>"""
    return subject, body_html


def build_admin_maintenance_report(meeting_name, today_str, unique_deleted, failure_entries=None):
    """Return (subject, html_body) for the 90-day automatic maintenance deletion report."""
    subject = f"🗑️ تقرير الصيانة (حذف بعد 90 يوماً): {meeting_name} - {today_str}"
    failure_html = utils.format_delivery_failures_html(failure_entries or [])
    body_html = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6;">
        <h3>🗑️ تقرير الصيانة التلقائية ({meeting_name})</h3>
        <p>تم حذف الأعضاء التالية إيميلاتهم بسبب الانقطاع لمدة 90 يوماً وإرسال إشعار لهم مع رابط البوابة ({len(unique_deleted)}):</p>
        <ul>{utils.format_html_list(unique_deleted)}</ul>
        {failure_html}
    </div>"""
    return subject, body_html


def build_heartbeat_email(today_name, today_str):
    """Return (subject, html_body) sent on idle days to confirm automation health."""
    subject = f"🤖 نبضة الروبوت: النظام مستقر ({today_name})"
    body_html = f"""<div dir="rtl" style="font-family: Arial; font-size: 15px; line-height: 1.6;">
        <h3>🤖 الروبوت يعمل بنجاح!</h3>
        <p>مرحباً،</p>
        <p>الروبوت مستيقظ ويعمل بشكل طبيعي اليوم <b>{today_name} ({today_str})</b>.</p>
        <p>لا توجد مهام دعوات أو متابعة غيابات مجدولة لهذا اليوم. جميع الأنظمة مستقرة.</p>
        <hr><small style="color: gray;">هذه رسالة تلقائية للتأكد من عمل الأتمتة.</small>
    </div>"""
    return subject, body_html
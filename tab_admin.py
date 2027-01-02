from datetime import datetime
import hmac
import re

import pandas as pd
import streamlit as st

import portal_config
import portal_data


# ==========================================
# 🔐 AUTHENTICATION & VALIDATION HELPERS
# ==========================================
def _get_configured_admin_password():
    """Safely read admin_password from Streamlit secrets (returns '' if unset)."""
    try:
        return str(st.secrets.get("admin_password", "") or "").strip()
    except Exception:
        return ""


def _is_valid_hhmm(val):
    m = re.match(r"^(\d{2}):(\d{2})$", str(val or "").strip())
    if not m:
        return False
    return int(m.group(1)) <= 23 and int(m.group(2)) <= 59


def _is_valid_http_url(val):
    low = str(val or "").strip().lower()
    return low.startswith("https://") or low.startswith("http://")


def _format_week_option(row):
    note = f" 🌙 {row['Holiday_Note']}" if row.get("Holiday_Note") else ""
    return f"{row['Date']} ({row.get('Hijri_Date', '')}) — [{row['Session_Type']}] {row.get('Display_Title', '')}{note}"


def _format_wednesday_week_option(row):
    note = f" 🌙 {row['Holiday_Note']}" if row.get("Holiday_Note") else ""
    reading = str(row.get("Reading_Details", "")).strip()
    short_read = f" — {reading[:45]}{'…' if len(reading) > 45 else ''}" if reading else ""
    return f"{row['Date']} ({row.get('Hijri_Date', '')}) — {row.get('Display_Title', '')}{short_read}{note}"


def _render_admin_login():
    """Render password gate for Admin Panel. Refuses login if secret is not configured."""
    expected_pw = _get_configured_admin_password()
    if not expected_pw:
        st.warning(
            "🔐 **لوحة المشرف غير مفعّلة بعد.**\n\n"
            "لتفعيلها، أضف السطر التالي في **Streamlit Cloud → Settings → Secrets**:\n\n"
            '```toml\nadmin_password = "كلمة_سر_قوية_هنا"\n```'
        )
        return False

    if st.session_state.get("portal_admin_authed", False):
        return True

    attempts = int(st.session_state.get("portal_admin_failed_attempts", 0))
    if attempts >= 5:
        st.error("⛔ تم إيقاف محاولات الدخول مؤقتاً لهذه الجلسة بسبب تكرار كلمة المرور الخاطئة. أعد تحميل الصفحة للمحاولة مجدداً.")
        return False

    st.info("🔐 هذه اللوحة مخصصة للسكرتارية والمشرفين لإدارة جدولي الأحد والأربعاء، حجوزات البوتقة، وإعدادات المقاعد.")
    entered_pw = st.text_input(
        "كلمة مرور المشرف:",
        type="password",
        placeholder="أدخل كلمة مرور لوحة المشرف",
        key="admin_login_password_input",
    )

    if st.button("🔓 دخول لوحة المشرف", type="primary", use_container_width=True, key="admin_login_btn"):
        if entered_pw and hmac.compare_digest(entered_pw.strip(), expected_pw):
            st.session_state["portal_admin_authed"] = True
            st.session_state["portal_admin_failed_attempts"] = 0
            st.rerun()
        else:
            st.session_state["portal_admin_failed_attempts"] = attempts + 1
            st.error(f"❌ كلمة المرور غير صحيحة (محاولة {attempts + 1} من 5).")
    return False


# ==========================================
# 📅 SECTION 1: SUNDAY SCHEDULE MANAGER
# ==========================================
def _render_schedule_manager(sun_sheet_id, today_date_str):
    st.markdown("#### 📅 إدارة جدول اجتماعات الأحد (`Schedule`)")

    try:
        schedule_records = portal_data.get_sunday_schedule_records(sun_sheet_id)
    except Exception as exc:
        st.error(f"⚠️ تعذر قراءة تبويب Schedule: {exc}")
        return

    if not schedule_records:
        st.warning("تبويب `Schedule` فارغ أو غير موجود حالياً. يمكنك توليد جدول 52 أسبوعاً أدناه.")
    else:
        filter_mode = st.radio(
            "عرض الجدول:",
            options=["الأسابيع القادمة", "جلسات البوتقة فقط", "رمضان والأعياد فقط", "كامل الجدول"],
            horizontal=True,
            key="admin_sched_filter",
        )

        if filter_mode == "الأسابيع القادمة":
            filtered = [r for r in schedule_records if r["Date"] >= today_date_str]
        elif filter_mode == "جلسات البوتقة فقط":
            filtered = [r for r in schedule_records if r["Session_Type"] == "CRUCIBLE"]
        elif filter_mode == "رمضان والأعياد فقط":
            filtered = [r for r in schedule_records if r.get("Holiday_Note")]
        else:
            filtered = schedule_records

        if filtered:
            df_view = pd.DataFrame(filtered)[
                ["Date", "Hijri_Date", "Holiday_Note", "Session_Type", "Display_Title", "Duration", "Service_Quarter"]
            ].rename(
                columns={
                    "Date": "التاريخ",
                    "Hijri_Date": "الهجري",
                    "Holiday_Note": "مناسبة/عطلة",
                    "Session_Type": "النوع",
                    "Display_Title": "العنوان",
                    "Duration": "المدة",
                    "Service_Quarter": "الربع",
                }
            )
            st.dataframe(df_view, use_container_width=True, hide_index=True)
        else:
            st.info("لا توجد صفوف مطابقة لهذا الفلتر.")

        # --- Sub-action A: Edit Single Week ---
        st.markdown("---")
        with st.expander("✏️ تعديل أسبوع محدد (النوع، العنوان، القراءة، المدة)", expanded=False):
            upcoming_first = [r for r in schedule_records if r["Date"] >= today_date_str] + [
                r for r in schedule_records if r["Date"] < today_date_str
            ]
            by_date = {r["Date"]: r for r in upcoming_first}
            edit_date = st.selectbox(
                "اختر الأسبوع المراد تعديله:",
                options=[r["Date"] for r in upcoming_first],
                format_func=lambda d: _format_week_option(by_date[d]),
                key="admin_edit_week_select",
            )
            row = by_date[edit_date]

            current_type = row["Session_Type"]
            type_options = list(portal_config.SUNDAY_SESSION_TYPES)
            if current_type not in type_options:
                type_options.append(current_type)

            new_type = st.selectbox(
                "نوع الاجتماع (`Session_Type`):",
                options=type_options,
                index=type_options.index(current_type),
                format_func=lambda t: f"{t} — {portal_config.SUNDAY_SESSION_LABELS.get(t, t)}",
                key=f"adm_edit_type_{edit_date}",
            )

            use_type_defaults = st.checkbox(
                "تعبئة العنوان وتفاصيل القراءة والمدة الافتراضية تلقائياً حسب النوع الجديد",
                value=False,
                key=f"adm_edit_defaults_{edit_date}",
            )

            default_title = (
                portal_config.SUNDAY_DEFAULT_TITLES.get(new_type, row["Display_Title"])
                if use_type_defaults
                else row["Display_Title"]
            )
            default_reading = (
                portal_config.SUNDAY_DEFAULT_READINGS.get(new_type, row["Reading_Details"])
                if use_type_defaults
                else row["Reading_Details"]
            )
            default_duration = (
                ("ساعتان (120 دقيقة)" if new_type == "CRUCIBLE" else "المدة الاعتيادية")
                if use_type_defaults
                else (row["Duration"] or "المدة الاعتيادية")
            )

            val_scope = f"{edit_date}_{new_type if use_type_defaults else 'custom'}"
            new_title = st.text_input("العنوان الظاهر للأعضاء:", value=default_title, key=f"adm_title_{val_scope}").strip()
            new_reading = st.text_area("تفاصيل القراءة / المحور:", value=default_reading, key=f"adm_read_{val_scope}").strip()
            new_duration = st.text_input("المدة:", value=default_duration, key=f"adm_dur_{val_scope}").strip()

            if current_type == "CRUCIBLE" and new_type != "CRUCIBLE":
                st.warning(
                    "⚠️ **تنبيه مهم:** هذا الأسبوع محدد حالياً كـ `CRUCIBLE`. "
                    "إذا كنت تريد نقل البوتقة لأسبوع آخر مع الحفاظ على حجوزات الأعضاء، استخدم أداة **«تبديل أسبوعين»** أدناه بدلاً من تغيير النوع يدوياً."
                )

            if st.button("💾 حفظ تعديل هذا الأسبوع", type="primary", use_container_width=True, key=f"adm_save_week_{edit_date}"):
                if not new_title:
                    st.warning("يرجى كتابة عنوان الاجتماع.")
                else:
                    with st.spinner("جاري تحديث الجدول في Google Sheets..."):
                        try:
                            portal_data.update_schedule_row_by_date(
                                sun_sheet_id,
                                edit_date,
                                new_type,
                                new_title,
                                new_reading,
                                new_duration or "المدة الاعتيادية",
                            )
                            st.session_state["admin_flash_success"] = f"✅ تم تحديث أسبوع {edit_date} بنجاح."
                            st.rerun()
                        except Exception as exc:
                            st.error(f"⚠️ فشل التحديث: {exc}")

        # --- Sub-action B: Swap Two Weeks ---
        with st.expander("🔀 تبديل أسبوعين (Swap) مع نقل حجوزات البوتقة تلقائياً", expanded=False):
            st.caption(
                "يبدّل هذا الخيار نوع الاجتماع وعنوانه وقراءته ومدته بين تاريخين مع إبقاء التواريخ الميلادية والهجرية ثابتة. "
                "إذا كان أحد التاريخين «بوتقة تعافي»، تُنقل حجوزات الأعضاء الفعالة في `Crucible_Bookings` تلقائياً إلى الموعد الجديد."
            )
            swap_list = [r for r in schedule_records if r["Date"] >= today_date_str]
            if len(swap_list) < 2:
                st.info("يلزم وجود أسبوعين قادمين على الأقل لإجراء التبديل.")
            else:
                swap_map = {r["Date"]: r for r in swap_list}
                swap_dates = [r["Date"] for r in swap_list]
                col_a, col_b = st.columns(2)
                with col_a:
                    date_a = st.selectbox(
                        "الأسبوع الأول:",
                        options=swap_dates,
                        index=0,
                        format_func=lambda d: _format_week_option(swap_map[d]),
                        key="admin_swap_date_a",
                    )
                with col_b:
                    date_b = st.selectbox(
                        "الأسبوع الثاني:",
                        options=swap_dates,
                        index=1,
                        format_func=lambda d: _format_week_option(swap_map[d]),
                        key="admin_swap_date_b",
                    )

                if date_a == date_b:
                    st.warning("اختر تاريخين مختلفين لتنفيذ التبديل.")
                else:
                    ra, rb = swap_map[date_a], swap_map[date_b]
                    st.info(
                        f"**معاينة التبديل:**\n"
                        f"* `{date_a}` سيصبح: **{rb['Display_Title']}** (`{rb['Session_Type']}`)\n"
                        f"* `{date_b}` سيصبح: **{ra['Display_Title']}** (`{ra['Session_Type']}`)"
                    )
                    confirm_swap = st.checkbox(
                        "أؤكد تنفيذ التبديل (وترحيل حجوزات البوتقة إن وجدت).",
                        key=f"adm_confirm_swap_{date_a}_{date_b}",
                    )
                    if st.button("🔀 تنفيذ التبديل الآن", type="primary", use_container_width=True, key="admin_swap_btn"):
                        if not confirm_swap:
                            st.warning("يرجى تفعيل مربع التأكيد أولاً.")
                        else:
                            with st.spinner("جاري تبديل الأسبوعين..."):
                                try:
                                    migrated = portal_data.swap_schedule_weeks_by_dates(sun_sheet_id, date_a, date_b)
                                    extra = f" وتم ترحيل {migrated} حجز بوتقة تلقائياً." if migrated > 0 else ""
                                    st.session_state["admin_flash_success"] = (
                                        f"✅ تم تبديل {date_a} مع {date_b} بنجاح.{extra}"
                                    )
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"⚠️ فشل التبديل: {exc}")

    # --- Sub-action C: Generate Next 52-Week Year ---
    with st.expander("➕ توليد السنة القادمة (إضافة 52 أسبوعاً بالتاريخ الهجري)", expanded=False):
        if schedule_records:
            latest_date_str = schedule_records[-1]["Date"]
            st.write(f"آخر تاريخ مسجّل حالياً في `Schedule`: **`{latest_date_str}`**")
        else:
            st.write("لا توجد صفوف حالياً؛ سيبدأ التوليد من أول أحد `2027-01-03`.")

        weeks_to_add = st.number_input(
            "عدد الأسابيع المراد إضافتها:",
            min_value=4,
            max_value=104,
            value=52,
            step=4,
            key="admin_gen_weeks_num",
        )
        confirm_gen = st.checkbox(
            "أؤكد إضافة دورة جديدة في نهاية تبويب Schedule دون المساس بالأرشيف السابق.",
            key="admin_confirm_gen_chk",
        )
        if st.button("🗓️ توليد وإضافة الأسابيع الجديدة", type="primary", use_container_width=True, key="admin_gen_btn"):
            if not confirm_gen:
                st.warning("يرجى تفعيل مربع التأكيد أولاً.")
            else:
                with st.spinner("جاري حساب التواريخ الهجرية وإضافة الصفوف..."):
                    try:
                        added, s_iso, e_iso = portal_data.generate_next_year_schedule(
                            sun_sheet_id, start_sunday_date=None, weeks_count=int(weeks_to_add)
                        )
                        if added > 0:
                            st.session_state["admin_flash_success"] = (
                                f"✅ تمت إضافة {added} أسبوعاً بنجاح (من `{s_iso}` إلى `{e_iso}`) مع التواريخ الهجرية وتنبيهات الأعياد."
                            )
                        else:
                            st.session_state["admin_flash_info"] = "ℹ️ لم تُضف صفوف جديدة لأن التواريخ موجودة مسبقاً."
                        st.rerun()
                    except Exception as exc:
                        st.error(f"⚠️ فشل توليد الجدول: {exc}")


# ==========================================
# 📖 SECTION 2: WEDNESDAY SCHEDULE MANAGER
# ==========================================
def _render_wednesday_schedule_manager(wed_sheet_id, today_date_str):
    st.markdown("#### 📅 إدارة جدول اجتماعات الأربعاء (`Schedule`)")
    st.caption(
        "يقرأ ويُعدّل مباشرة من تبويب `Schedule` في شيت الأربعاء (وينعكس تلقائياً على تبويب `Meetings` الخاص بدعوات الإيميل)."
    )

    try:
        wed_records = portal_data.get_wednesday_schedule_records(wed_sheet_id)
    except Exception as exc:
        st.error(f"⚠️ تعذر قراءة جدول الأربعاء: {exc}")
        return

    if not wed_records:
        st.warning("تبويب `Schedule` في شيت الأربعاء فارغ أو غير موجود حالياً. يمكنك توليد جدول 52 أسبوعاً أدناه.")
    else:
        wed_filter = st.radio(
            "عرض جدول الأربعاء:",
            options=[
                "الأسابيع القادمة",
                "ورش الخطوات فقط",
                "الكتاب الأبيض فقط",
                "الكتاب الكبير فقط",
                "رمضان والأعياد فقط",
                "كامل الجدول",
            ],
            horizontal=True,
            key="admin_wed_sched_filter",
        )

        if wed_filter == "الأسابيع القادمة":
            filtered = [r for r in wed_records if r["Date"] >= today_date_str]
        elif wed_filter == "ورش الخطوات فقط":
            filtered = [r for r in wed_records if r["Session_Type"] == portal_config.WEDNESDAY_TYPE_WORKSHOP]
        elif wed_filter == "الكتاب الأبيض فقط":
            filtered = [r for r in wed_records if r["Session_Type"] == portal_config.WEDNESDAY_TYPE_WHITE_BOOK]
        elif wed_filter == "الكتاب الكبير فقط":
            filtered = [r for r in wed_records if r["Session_Type"] == portal_config.WEDNESDAY_TYPE_BIG_BOOK]
        elif wed_filter == "رمضان والأعياد فقط":
            filtered = [r for r in wed_records if r.get("Holiday_Note")]
        else:
            filtered = wed_records

        if filtered:
            df_wed = pd.DataFrame(filtered)[
                [
                    "Date",
                    "Hijri_Date",
                    "Holiday_Note",
                    "Session_Type",
                    "Display_Title",
                    "Reading_Details",
                    "Duration",
                    "Reading_Counter",
                ]
            ].rename(
                columns={
                    "Date": "التاريخ",
                    "Hijri_Date": "الهجري",
                    "Holiday_Note": "مناسبة/عطلة",
                    "Session_Type": "النوع",
                    "Display_Title": "العنوان",
                    "Reading_Details": "القراءة / الموضوع",
                    "Duration": "المدة",
                    "Reading_Counter": "العداد",
                }
            )
            st.dataframe(df_wed, use_container_width=True, hide_index=True)
        else:
            st.info("لا توجد صفوف مطابقة لهذا الفلتر.")

        # --- Sub-action A: Edit Single Wednesday ---
        st.markdown("---")
        with st.expander("✏️ تعديل أربعاء محدد (النوع، العنوان، القراءة، المدة، ملاحظة العطلة)", expanded=False):
            upcoming_first = [r for r in wed_records if r["Date"] >= today_date_str] + [
                r for r in wed_records if r["Date"] < today_date_str
            ]
            by_date = {r["Date"]: r for r in upcoming_first}
            edit_date = st.selectbox(
                "اختر يوم الأربعاء المراد تعديله:",
                options=[r["Date"] for r in upcoming_first],
                format_func=lambda d: _format_wednesday_week_option(by_date[d]),
                key="admin_wed_edit_select",
            )
            row = by_date[edit_date]

            current_type = row["Session_Type"]
            type_options = list(portal_config.WEDNESDAY_SESSION_TYPES)
            if current_type not in type_options:
                type_options.append(current_type)

            new_type = st.selectbox(
                "نوع الجلسة (`Session_Type`):",
                options=type_options,
                index=type_options.index(current_type),
                format_func=lambda t: portal_config.WEDNESDAY_SESSION_LABELS.get(t, t),
                key=f"adm_wed_edit_type_{edit_date}",
            )

            use_defaults = st.checkbox(
                "تعبئة العنوان والقراءة والمدة الافتراضية تلقائياً حسب النوع الجديد",
                value=False,
                key=f"adm_wed_edit_defaults_{edit_date}",
            )

            default_title = (
                portal_config.WEDNESDAY_DEFAULT_TITLES.get(new_type, row["Display_Title"])
                if use_defaults
                else row["Display_Title"]
            )
            default_reading = (
                portal_config.WEDNESDAY_DEFAULT_READINGS.get(new_type, row["Reading_Details"])
                if use_defaults
                else row["Reading_Details"]
            )
            default_duration = (
                portal_config.WEDNESDAY_DEFAULT_DURATIONS.get(
                    new_type, portal_config.WEDNESDAY_REGULAR_DURATION
                )
                if use_defaults
                else (row["Duration"] or portal_config.WEDNESDAY_REGULAR_DURATION)
            )

            val_scope = f"{edit_date}_{new_type if use_defaults else 'custom'}"
            new_title = st.text_input(
                "العنوان الظاهر للأعضاء (`Display_Title`):",
                value=default_title,
                key=f"adm_wed_title_{val_scope}",
            ).strip()
            new_reading = st.text_area(
                "تفاصيل القراءة / الفصل (`Reading_Details`):",
                value=default_reading,
                key=f"adm_wed_read_{val_scope}",
            ).strip()
            new_duration = st.text_input(
                "المدة (`Duration`):",
                value=default_duration,
                key=f"adm_wed_dur_{val_scope}",
            ).strip()
            new_holiday = st.text_input(
                "ملاحظة رمضان / عيد / مناسبة (`Holiday_Note` — اختياري):",
                value=row.get("Holiday_Note", ""),
                key=f"adm_wed_hol_{edit_date}",
            ).strip()

            if st.button(
                "💾 حفظ تعديل هذا الأربعاء",
                type="primary",
                use_container_width=True,
                key=f"adm_wed_save_week_{edit_date}",
            ):
                if not new_title:
                    st.warning("يرجى كتابة عنوان الجلسة.")
                else:
                    with st.spinner("جاري تحديث جدول الأربعاء في Google Sheets..."):
                        try:
                            portal_data.update_wednesday_schedule_row_by_date(
                                wed_sheet_id,
                                edit_date,
                                new_type,
                                new_title,
                                new_reading,
                                new_duration or portal_config.WEDNESDAY_REGULAR_DURATION,
                                holiday_note=new_holiday,
                            )
                            st.session_state["admin_flash_success"] = (
                                f"✅ تم تحديث أربعاء `{edit_date}` بنجاح."
                            )
                            st.rerun()
                        except Exception as exc:
                            st.error(f"⚠️ فشل التحديث: {exc}")

        # --- Sub-action B: Swap Two Wednesdays ---
        with st.expander("🔀 تبديل أربعاءين (Swap) مع تثبيت التواريخ الميلادية والهجرية", expanded=False):
            st.caption(
                "يبدّل هذا الخيار نوع الجلسة وعنوانها وقراءتها ومدتها بين يومَي أربعاء مع إبقاء التواريخ الميلادية والهجرية وملاحظات الأعياد والعداد ثابتة."
            )
            swap_list = [r for r in wed_records if r["Date"] >= today_date_str]
            if len(swap_list) < 2:
                st.info("يلزم وجود أربعاءين قادمين على الأقل لإجراء التبديل.")
            else:
                swap_map = {r["Date"]: r for r in swap_list}
                swap_dates = [r["Date"] for r in swap_list]
                col_a, col_b = st.columns(2)
                with col_a:
                    date_a = st.selectbox(
                        "الأربعاء الأول:",
                        options=swap_dates,
                        index=0,
                        format_func=lambda d: _format_wednesday_week_option(swap_map[d]),
                        key="admin_wed_swap_date_a",
                    )
                with col_b:
                    date_b = st.selectbox(
                        "الأربعاء الثاني:",
                        options=swap_dates,
                        index=1,
                        format_func=lambda d: _format_wednesday_week_option(swap_map[d]),
                        key="admin_wed_swap_date_b",
                    )

                if date_a == date_b:
                    st.warning("اختر تاريخين مختلفين لتنفيذ التبديل.")
                else:
                    ra, rb = swap_map[date_a], swap_map[date_b]
                    st.info(
                        f"**معاينة التبديل:**\n"
                        f"* `{date_a}` سيصبح: **{rb['Display_Title']}** — {rb['Reading_Details'] or 'بدون تفاصيل'}\n"
                        f"* `{date_b}` سيصبح: **{ra['Display_Title']}** — {ra['Reading_Details'] or 'بدون تفاصيل'}"
                    )
                    confirm_wed_swap = st.checkbox(
                        "أؤكد تنفيذ تبديل هذين الأسبوعين في جدول الأربعاء.",
                        key=f"adm_wed_confirm_swap_{date_a}_{date_b}",
                    )
                    if st.button(
                        "🔀 تنفيذ التبديل الآن",
                        type="primary",
                        use_container_width=True,
                        key="admin_wed_swap_btn",
                    ):
                        if not confirm_wed_swap:
                            st.warning("يرجى تفعيل مربع التأكيد أولاً.")
                        else:
                            with st.spinner("جاري تبديل الأسبوعين في جدول الأربعاء..."):
                                try:
                                    portal_data.swap_wednesday_schedule_weeks_by_dates(
                                        wed_sheet_id, date_a, date_b
                                    )
                                    st.session_state["admin_flash_success"] = (
                                        f"✅ تم تبديل أربعاء `{date_a}` مع `{date_b}` بنجاح."
                                    )
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"⚠️ فشل التبديل: {exc}")

    # --- Sub-action C: Generate Next 52 Wednesdays ---
    with st.expander("➕ توليد الـ 52 أربعاءً القادمة تلقائياً (باستمرار الدورة + التاريخ الهجري)", expanded=False):
        cont = portal_data.infer_wednesday_continuation_state(wed_records)
        wb_cycle = portal_config.WEDNESDAY_WHITE_BOOK_CYCLE
        bb_cycle = portal_config.WEDNESDAY_BIG_BOOK_CYCLE
        next_wb_title = wb_cycle[cont["next_wb_idx"] % len(wb_cycle)]
        next_bb_title = bb_cycle[cont["next_bb_idx"] % len(bb_cycle)]

        if wed_records:
            st.markdown(
                f"* آخر تاريخ مسجّل حالياً في `Schedule`: **`{cont['last_date']}`** (العداد: `{cont['last_counter']}`)\n"
                f"* سيبدأ التوليد من: **`{cont['next_wednesday_date'].strftime('%Y-%m-%d')}`**\n"
                f"* الفصل التالي في **الكتاب الأبيض**: `{cont['next_wb_idx'] + 1}/{len(wb_cycle)}` — *{next_wb_title}*\n"
                f"* الفصل التالي في **الكتاب الكبير**: `{cont['next_bb_idx'] + 1}/{len(bb_cycle)}` — *{next_bb_title}*"
            )
        else:
            st.write("لا توجد صفوف حالياً؛ سيبدأ التوليد من أول أربعاء `2027-01-06`.")

        wed_weeks_to_add = st.number_input(
            "عدد أسابيع الأربعاء المراد إضافتها:",
            min_value=4,
            max_value=104,
            value=52,
            step=4,
            key="admin_wed_gen_weeks_num",
        )
        reset_book_cycles = st.checkbox(
            "إعادة ضبط فصول الكتابين من الفصل #1 (اتركه غير مفعّل للاستمرار المتسلسل الطبيعي)",
            value=False,
            key="admin_wed_reset_cycles_chk",
        )
        confirm_wed_gen = st.checkbox(
            "أؤكد إضافة الصفوف الجديدة في نهاية تبويب Schedule للأربعاء دون المساس بالأرشيف السابق.",
            key="admin_wed_confirm_gen_chk",
        )
        if st.button(
            "🗓️ توليد وإضافة أسابيع الأربعاء الجديدة",
            type="primary",
            use_container_width=True,
            key="admin_wed_gen_btn",
        ):
            if not confirm_wed_gen:
                st.warning("يرجى تفعيل مربع التأكيد أولاً.")
            else:
                with st.spinner("جاري حساب نمط الأربعاء والتواريخ الهجرية وإضافة الصفوف..."):
                    try:
                        added, s_iso, e_iso = portal_data.generate_next_wednesday_year_schedule(
                            wed_sheet_id,
                            start_wednesday_date=None,
                            weeks_count=int(wed_weeks_to_add),
                            reset_cycles=bool(reset_book_cycles),
                        )
                        if added > 0:
                            st.session_state["admin_flash_success"] = (
                                f"✅ تمت إضافة {added} أربعاءً بنجاح (من `{s_iso}` إلى `{e_iso}`) "
                                "مع التواريخ الهجرية وتنبيهات رمضان والأعياد."
                            )
                        else:
                            st.session_state["admin_flash_info"] = (
                                "ℹ️ لم تُضف صفوف جديدة لأن التواريخ موجودة مسبقاً."
                            )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"⚠️ فشل توليد جدول الأربعاء: {exc}")


# ==========================================
# 🔥 SECTION 3: CRUCIBLE ROSTER & OVERRIDES
# ==========================================
def _render_crucible_roster(sun_sheet_id, today_date_str):
    st.markdown("#### 🔥 إدارة حجوزات «بوتقة التعافي» (`Crucible_Bookings`)")

    try:
        schedule_records = portal_data.get_sunday_schedule_records(sun_sheet_id)
        crucible_cfg = portal_data.load_crucible_config(sun_sheet_id)
        # Always use LIVE read in Admin Roster so row_num is guaranteed fresh before overrides
        all_bookings = portal_data.get_live_crucible_bookings_records(sun_sheet_id)
    except Exception as exc:
        st.error(f"⚠️ تعذر تحميل بيانات البوتقة: {exc}")
        return

    crucible_dates_from_sched = [r["Date"] for r in schedule_records if r["Session_Type"] == "CRUCIBLE"]
    crucible_dates_from_bookings = sorted({b["Crucible_Date"] for b in all_bookings if b["Crucible_Date"]})
    all_c_dates = sorted(set(crucible_dates_from_sched) | set(crucible_dates_from_bookings))

    if not all_c_dates:
        st.info("لا توجد جلسات بوتقة مجدولة أو حجوزات مسجّلة حتى الآن.")
        return

    upcoming_c = [d for d in all_c_dates if d >= today_date_str]
    default_date = upcoming_c[0] if upcoming_c else all_c_dates[-1]

    selected_c_date = st.selectbox(
        "اختر تاريخ جلسة البوتقة:",
        options=all_c_dates,
        index=all_c_dates.index(default_date),
        key="admin_roster_date_select",
    )

    prev_c_dates = [d for d in all_c_dates if d < selected_c_date]
    prev_c_date = prev_c_dates[-1] if prev_c_dates else None

    date_bookings = [b for b in all_bookings if b["Crucible_Date"] == selected_c_date]
    prev_speakers = portal_data.get_previous_crucible_confirmed_speakers(all_bookings, prev_c_date)

    sim_dispatch = st.checkbox(
        "معاينة فرز الساعة 7:00 مساءً (مع ترقية احتياط الأولوية الثانية P2 تلقائياً)",
        value=True,
        key="admin_roster_sim_p2",
    )

    alloc = portal_data.evaluate_crucible_allocation(
        date_bookings,
        prev_speakers_set=prev_speakers,
        crucible_cfg=crucible_cfg,
        include_p2_promotion=sim_dispatch,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("🎙️ سنة+ (مقيّمون)", f"{len(alloc['confirmed_1y'])} / {crucible_cfg['MIN_EVALUATORS_1Y']}+")
    c2.metric("🎙️ 6 أشهر+", f"{len(alloc['confirmed_6m'])} / {alloc['effective_max_6m']}")
    c3.metric("🎧 المستمعون", f"{len(alloc['confirmed_listeners'])} / {crucible_cfg['MAX_LISTENERS']}")
    c4.metric("🔁 المتابعة", f"{len(alloc['confirmed_followup'])}")

    if len(alloc["confirmed_1y"]) < int(crucible_cfg["MIN_EVALUATORS_1Y"]):
        st.warning(
            f"⚠️ عدد المقيّمين (سنة+) حالياً **{len(alloc['confirmed_1y'])}** (أقل من النصاب {crucible_cfg['MIN_EVALUATORS_1Y']}). "
            "وفق الدليل، لا يُلغى اللقاء بل تُلغى فقرة التقييم المتبادل فقط عند عدم اكتمال 3 مقيّمين."
        )

    show_cancelled = st.checkbox("إظهار الحجوزات الملغاة (CANCELLED)", value=False, key="admin_show_cancelled_chk")
    display_rows = date_bookings if show_cancelled else [b for b in date_bookings if b["Status"] != "CANCELLED"]

    if not display_rows:
        st.info(f"لا توجد حجوزات مسجّلة لجلسة `{selected_c_date}` حتى الآن.")
        return

    table_data = []
    for b in display_rows:
        projected = (
            "CANCELLED"
            if b["Status"] == "CANCELLED"
            else alloc["computed_status_by_row"].get(b["row_num"], b["Status"])
        )
        table_data.append(
            {
                "صف": b["row_num"],
                "البريد": b["Email"],
                "الاسم/اللقب": b["Member_Name"],
                "المسار": b["Role"],
                "الأولوية": b["Priority"],
                "حالة الشيت": b["Status"],
                "الفرز المتوقع": projected,
                "وقت الحجز": b["Timestamp"],
                "ملاحظات": b["Notes"],
            }
        )
    st.dataframe(pd.DataFrame(table_data), use_container_width=True, hide_index=True)

    # Admin Override on a specific booking row
    with st.expander("🛠️ تعديل حالة أو أولوية حجز محدد", expanded=False):
        by_row = {b["row_num"]: b for b in date_bookings}
        sel_row_num = st.selectbox(
            "اختر الحجز:",
            options=[b["row_num"] for b in date_bookings],
            format_func=lambda rn: f"صف {rn} — {by_row[rn]['Email']} ({by_row[rn]['Role']} | {by_row[rn]['Priority']} | {by_row[rn]['Status']})",
            key=f"admin_override_row_sel_{selected_c_date}",
        )
        target_b = by_row[sel_row_num]

        prio_opts = ["P1", "P2"]
        stat_opts = ["CONFIRMED", "WAITLIST", "CANCELLED"]
        cur_prio = target_b["Priority"] if target_b["Priority"] in prio_opts else "P1"
        cur_stat = target_b["Status"] if target_b["Status"] in stat_opts else "CONFIRMED"

        col_p, col_s = st.columns(2)
        with col_p:
            new_prio = st.selectbox("الأولوية:", options=prio_opts, index=prio_opts.index(cur_prio), key=f"adm_p_{sel_row_num}")
        with col_s:
            new_stat = st.selectbox("الحالة:", options=stat_opts, index=stat_opts.index(cur_stat), key=f"adm_s_{sel_row_num}")

        new_notes = st.text_input("ملاحظة إدارية (اختياري):", value=target_b["Notes"], key=f"adm_n_{sel_row_num}")

        if st.button("💾 حفظ تعديل الحجز", type="primary", use_container_width=True, key=f"adm_save_bk_{sel_row_num}"):
            with st.spinner("جاري تحديث الحجز..."):
                try:
                    portal_data.admin_update_booking_row(sun_sheet_id, sel_row_num, new_prio, new_stat, new_notes)
                    st.session_state["admin_flash_success"] = f"✅ تم تحديث حجز `{target_b['Email']}` (صف {sel_row_num})."
                    st.rerun()
                except Exception as exc:
                    st.error(f"⚠️ تعذر تحديث الحجز: {exc}")


# ==========================================
# ⚙️ SECTION 4: CRUCIBLE CONFIG & OVERRIDES
# ==========================================
def _render_crucible_config_editor(sun_sheet_id):
    st.markdown("#### ⚙️ إعدادات «بوتقة التعافي» (`Crucible_Config`)")

    try:
        cfg = portal_data.load_crucible_config(sun_sheet_id)
    except Exception as exc:
        st.error(f"⚠️ تعذر قراءة Crucible_Config: {exc}")
        return

    col1, col2 = st.columns(2)
    with col1:
        max_spk = st.number_input("إجمالي مقاعد المتحدثين (`MAX_SPEAKERS_TOTAL`):", min_value=1, max_value=20, value=int(cfg["MAX_SPEAKERS_TOTAL"]), key="cfg_max_spk")
        min_1y = st.number_input("الحد الأدنى لمقيّمي سنة+ (`MIN_EVALUATORS_1Y`):", min_value=0, max_value=20, value=int(cfg["MIN_EVALUATORS_1Y"]), key="cfg_min_1y")
        max_6m = st.number_input("الحد الأقصى لمتحدثي 6 أشهر+ (`MAX_SPEAKERS_6M`):", min_value=0, max_value=20, value=int(cfg["MAX_SPEAKERS_6M"]), key="cfg_max_6m")
        max_lst = st.number_input("سقف المستمعين الصامتين (`MAX_LISTENERS`):", min_value=0, max_value=50, value=int(cfg["MAX_LISTENERS"]), key="cfg_max_lst")
    with col2:
        open_days = st.number_input("فتح الحجز قبل الجلسة (بالأيام):", min_value=1, max_value=90, value=int(cfg["BOOKING_OPEN_DAYS_BEFORE"]), key="cfg_open_days")
        part_min = st.number_input("مدة كل رابط Google Meet (بالدقائق):", min_value=15, max_value=120, value=int(cfg["CRUCIBLE_PART_MINUTES"]), key="cfg_part_min")
        start_utc = st.text_input("وقت بدء البوتقة UTC (`HH:MM`):", value=str(cfg["CRUCIBLE_START_TIME_UTC"]), key="cfg_start_utc").strip()
        title_prefix = st.text_input("عنوان التقويم المحايد (`MEET_TITLE_PREFIX`):", value=str(cfg["MEET_TITLE_PREFIX"]), key="cfg_title_prefix").strip()

    allow_fup = st.checkbox("تفعيل مسار متابعة الشهر السابق (`ALLOW_FOLLOWUP_TRACK`)", value=bool(cfg["ALLOW_FOLLOWUP_TRACK"]), key="cfg_allow_fup")
    parallel_en = st.checkbox("إتاحة الاجتماع الموازي لبقية أعضاء الأحد (`PARALLEL_ZOOM_ENABLED`)", value=bool(cfg["PARALLEL_ZOOM_ENABLED"]), key="cfg_parallel_en")
    guide_url = st.text_input("رابط دليل بوتقة التعافي على Google Drive (`CRUCIBLE_GUIDE_URL`):", value=str(cfg["CRUCIBLE_GUIDE_URL"]), key="cfg_guide_url").strip()

    if st.button("💾 حفظ إعدادات البوتقة", type="primary", use_container_width=True, key="cfg_save_main_btn"):
        if int(min_1y) > int(max_spk):
            st.error("❌ الحد الأدنى للمقيّمين (سنة+) لا يمكن أن يتجاوز إجمالي مقاعد المتحدثين.")
        elif not _is_valid_hhmm(start_utc):
            st.error("❌ صيغة وقت UTC غير صحيحة؛ يجب أن تكون `HH:MM` (مثل `18:00`).")
        elif guide_url and not _is_valid_http_url(guide_url):
            st.error("❌ رابط الدليل يجب أن يبدأ بـ `https://` أو `http://`.")
        else:
            with st.spinner("جاري حفظ الإعدادات في Crucible_Config..."):
                try:
                    portal_data.update_crucible_config_values(
                        sun_sheet_id,
                        {
                            "MAX_SPEAKERS_TOTAL": int(max_spk),
                            "MIN_EVALUATORS_1Y": int(min_1y),
                            "MAX_SPEAKERS_6M": int(max_6m),
                            "MAX_LISTENERS": int(max_lst),
                            "BOOKING_OPEN_DAYS_BEFORE": int(open_days),
                            "CRUCIBLE_PART_MINUTES": int(part_min),
                            "CRUCIBLE_START_TIME_UTC": start_utc,
                            "MEET_TITLE_PREFIX": title_prefix or "لقاء الأحد",
                            "ALLOW_FOLLOWUP_TRACK": bool(allow_fup),
                            "PARALLEL_ZOOM_ENABLED": bool(parallel_en),
                            "CRUCIBLE_GUIDE_URL": guide_url,
                        },
                    )
                    st.session_state["admin_flash_success"] = "✅ تم حفظ إعدادات البوتقة بنجاح."
                    st.rerun()
                except Exception as exc:
                    st.error(f"⚠️ فشل حفظ الإعدادات: {exc}")

    # Emergency Date-Locked Link Override
    st.markdown("---")
    with st.expander("🚨 روابط طوارئ يدوية لجلسة محددة فقط (اختياري)", expanded=False):
        st.caption(
            "تُترك هذه الحقول فارغة في الوضع الطبيعي ليولّد الروبوت رابطَي Google Meet جديدين تلقائياً كل شهر. "
            "لن يستخدم الروبوت الروابط اليدوية إلا إذا طابق `OVERRIDE_FOR_DATE` تاريخ يوم الجلسة حرفياً."
        )
        ov_date = st.text_input("تاريخ الجلسة (`YYYY-MM-DD`):", value=str(cfg.get("OVERRIDE_FOR_DATE", "")), placeholder="2027-01-24", key="cfg_ov_date").strip()
        ov_l1 = st.text_input("رابط الساعة الأولى للطوارئ:", value=str(cfg.get("MEET_LINK_1_OVERRIDE", "")), key="cfg_ov_l1").strip()
        ov_l2 = st.text_input("رابط الساعة الثانية للطوارئ:", value=str(cfg.get("MEET_LINK_2_OVERRIDE", "")), key="cfg_ov_l2").strip()

        c_save, c_clear = st.columns(2)
        with c_save:
            if st.button("💾 حفظ روابط الطوارئ", type="primary", use_container_width=True, key="cfg_ov_save_btn"):
                norm_ov = portal_data.normalize_iso_date(ov_date) if ov_date else ""
                if not norm_ov or not _is_valid_http_url(ov_l1) or not _is_valid_http_url(ov_l2):
                    st.error("❌ يجب إدخال تاريخ صحيح (`YYYY-MM-DD`) ورابطين صحيحين يبدآن بـ `https://`.")
                else:
                    with st.spinner("جاري حفظ روابط الطوارئ..."):
                        try:
                            portal_data.update_crucible_config_values(
                                sun_sheet_id,
                                {
                                    "OVERRIDE_FOR_DATE": norm_ov,
                                    "MEET_LINK_1_OVERRIDE": ov_l1,
                                    "MEET_LINK_2_OVERRIDE": ov_l2,
                                },
                            )
                            st.session_state["admin_flash_success"] = f"✅ تم تفعيل روابط الطوارئ لتاريخ `{norm_ov}` فقط."
                            st.rerun()
                        except Exception as exc:
                            st.error(f"⚠️ فشل الحفظ: {exc}")
        with c_clear:
            if st.button("🧹 مسح روابط الطوارئ", type="secondary", use_container_width=True, key="cfg_ov_clear_btn"):
                with st.spinner("جاري مسح روابط الطوارئ..."):
                    try:
                        portal_data.update_crucible_config_values(
                            sun_sheet_id,
                            {
                                "OVERRIDE_FOR_DATE": "",
                                "MEET_LINK_1_OVERRIDE": "",
                                "MEET_LINK_2_OVERRIDE": "",
                            },
                        )
                        st.session_state["admin_flash_info"] = "✅ تم مسح روابط الطوارئ والعودة للتوليد الآلي."
                        st.rerun()
                    except Exception as exc:
                        st.error(f"⚠️ فشل المسح: {exc}")


# ==========================================
# 🛡️ MAIN ADMIN ENTRY POINT
# ==========================================
def render(time_state, baghdad_tz):
    """Render the password-protected Admin Schedule & Crucible Manager."""
    if not _render_admin_login():
        return

    today_date_str = time_state["today_date_str"]

    if st.session_state.get("admin_flash_success"):
        st.success(st.session_state.pop("admin_flash_success"))
    if st.session_state.get("admin_flash_info"):
        st.info(st.session_state.pop("admin_flash_info"))

    top_c1, top_c2 = st.columns(2)
    with top_c1:
        if st.button("🔄 تحديث كل البيانات من Google Sheets", use_container_width=True, key="admin_refresh_cache_btn"):
            portal_data.clear_all_portal_caches()
            st.session_state["admin_flash_info"] = "✅ تم مسح الذاكرة المؤقتة وتحديث البيانات."
            st.rerun()
    with top_c2:
        if st.button("🔒 تسجيل الخروج من لوحة المشرف", type="secondary", use_container_width=True, key="admin_logout_btn"):
            st.session_state["portal_admin_authed"] = False
            st.rerun()

    try:
        meetings_data = portal_data.get_meetings_data()
        sun_sheet_id = portal_data.get_sunday_sheet_id(meetings_data)
        wed_sheet_id = portal_data.get_wednesday_sheet_id(meetings_data)
    except Exception as exc:
        st.error(f"⚠️ تعذر قراءة الملف الرئيسي: {exc}")
        return

    section = st.radio(
        "اختر قسم الإدارة:",
        options=["📅 جدول الأربعاء", "📅 جدول الأحد", "🔥 حجوزات البوتقة", "⚙️ إعدادات البوتقة"],
        horizontal=True,
        key="admin_section_radio",
    )

    st.markdown("---")
    if section == "📅 جدول الأربعاء":
        if not wed_sheet_id:
            st.error("⚠️ لم يتم العثور على Target Sheet ID لاجتماع الأربعاء في الملف الرئيسي.")
            return
        _render_wednesday_schedule_manager(wed_sheet_id, today_date_str)
    elif section == "📅 جدول الأحد":
        if not sun_sheet_id:
            st.error("⚠️ لم يتم العثور على Target Sheet ID لاجتماع الأحد في الملف الرئيسي.")
            return
        _render_schedule_manager(sun_sheet_id, today_date_str)
    elif section == "🔥 حجوزات البوتقة":
        if not sun_sheet_id:
            st.error("⚠️ لم يتم العثور على Target Sheet ID لاجتماع الأحد في الملف الرئيسي.")
            return
        _render_crucible_roster(sun_sheet_id, today_date_str)
    else:
        if not sun_sheet_id:
            st.error("⚠️ لم يتم العثور على Target Sheet ID لاجتماع الأحد في الملف الرئيسي.")
            return
        _render_crucible_config_editor(sun_sheet_id)

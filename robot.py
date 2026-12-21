import pandas as pd

import config
import sunday_robot
import templates
import utils
import wednesday_robot


# ==========================================
# 🔀 MEETING HANDLER REGISTRY
# ==========================================
HANDLERS = {
    "sunday": sunday_robot,
    "wednesday": wednesday_robot,
}


def get_handler_for_day(meeting_day_name):
    """Return the module responsible for the given Arabic meeting day."""
    policy = config.get_meeting_policy(meeting_day_name)
    handler_key = policy.get("handler", "wednesday")
    return HANDLERS.get(handler_key, wednesday_robot)


def run_all_maintenance(client, master_spreadsheet, meetings_data, baghdad_ctx):
    """Run maintenance once per unique target spreadsheet, isolated per meeting."""
    print("🛠️ Starting Maintenance Routine...")
    seen_targets = set()

    for _, meeting_info in meetings_data.iterrows():
        target_id = str(meeting_info.get("Target Sheet ID", "")).strip()
        if not target_id or target_id.lower() == "nan" or target_id in seen_targets:
            continue
        seen_targets.add(target_id)

        meeting_day = str(meeting_info.get("Meeting Day", "")).strip()
        meeting_name = str(meeting_info.get("Meeting Name", target_id)).strip()
        handler = get_handler_for_day(meeting_day)

        try:
            handler.run_maintenance(client, meeting_info, baghdad_ctx)
        except Exception as exc:
            utils.send_error_alert(f"Maintenance - {meeting_name}", exc)

    try:
        utils.cleanup_old_run_logs(master_spreadsheet, baghdad_ctx["now"])
    except Exception as exc:
        print(f"⚠️ Run Log cleanup skipped (non-blocking): {exc}")

    print("✨ Maintenance completed.")


# ==========================================
# 🤖 MAIN ROUTER
# ==========================================
def run_robot():
    baghdad_ctx = utils.get_baghdad_context()
    today_name = baghdad_ctx["today_name"]
    today_str = baghdad_ctx["today_str"]
    yesterday_name = baghdad_ctx["yesterday_name"]
    yesterday_date_str = baghdad_ctx["yesterday_date_str"]

    print(
        f"🤖 Robot Awake... Mode: {config.ROBOT_MODE} | "
        f"Today: {today_name} ({today_str}) | "
        f"Yesterday: {yesterday_name} ({yesterday_date_str})"
    )

    # Reserved hook for Phase 3 (e.g., Sunday 7:05 PM Crucible dispatch)
    if config.ROBOT_MODE == "special_dispatch":
        print("ℹ️ special_dispatch mode is reserved for Phase 3. Exiting cleanly.")
        return

    client = utils.get_gspread_client()
    master_spreadsheet = utils.open_spreadsheet_safe(client, config.MASTER_SHEET_ID)
    master_sheet = utils.safe_execute(lambda: master_spreadsheet.sheet1, label="open Master sheet1")

    master_records = utils.safe_execute(
        lambda: master_sheet.get_all_records(),
        label="read Master sheet records",
    )
    meetings_data = pd.DataFrame(master_records)

    if meetings_data.empty or "Meeting Day" not in meetings_data.columns:
        utils.send_halt_alert(
            "Master Sheet",
            config.MASTER_SHEET_ID,
            "ملف الإعدادات الرئيسي فارغ أو لا يحتوي على عمود (Meeting Day).",
            "تأكد من وجود صفوف الاجتماعات وعمود Meeting Day في الورقة الأولى للملف الرئيسي.",
        )
        return

    meetings_data["Meeting Day"] = meetings_data["Meeting Day"].astype(str).str.strip()

    # Ensure Run Log tab exists automatically in Master Sheet
    utils.get_or_create_run_log_tab(master_spreadsheet)

    # ------------------------------------------
    # 0. MAINTENANCE ROUTINE
    # ------------------------------------------
    run_all_maintenance(client, master_spreadsheet, meetings_data, baghdad_ctx)

    if config.ROBOT_MODE == "maintenance":
        print("✅ Maintenance-only mode completed.")
        return

    action_taken = False

    # ------------------------------------------
    # 1. INVITATIONS DAY (TODAY)
    # ------------------------------------------
    today_meetings = meetings_data[meetings_data["Meeting Day"] == today_name]

    if not today_meetings.empty:
        action_taken = True
        print(f"📅 Today ({today_name}): Invitation tasks found ({len(today_meetings)}).")
        utils.wake_up_portal()

        for _, meeting_info in today_meetings.iterrows():
            meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
            meeting_day = str(meeting_info.get("Meeting Day", today_name)).strip()
            handler = get_handler_for_day(meeting_day)

            try:
                handler.run_invites(client, master_spreadsheet, meeting_info, baghdad_ctx)
            except Exception as exc:
                utils.send_error_alert(f"Invites - {meeting_name}", exc)

    # ------------------------------------------
    # 2. ABSENCE TRACKING & CONTRIBUTION (YESTERDAY)
    # ------------------------------------------
    yesterday_meetings = meetings_data[meetings_data["Meeting Day"] == yesterday_name]

    if not yesterday_meetings.empty:
        action_taken = True
        print(f"📅 Today: Tracking attendance & absences for yesterday ({yesterday_name}).")

        for _, meeting_info in yesterday_meetings.iterrows():
            meeting_name = str(meeting_info.get("Meeting Name", "اجتماع غير محدد")).strip()
            meeting_day = str(meeting_info.get("Meeting Day", yesterday_name)).strip()
            handler = get_handler_for_day(meeting_day)

            try:
                handler.run_followup(client, master_spreadsheet, meeting_info, baghdad_ctx)
            except Exception as exc:
                utils.send_error_alert(f"Follow-up - {meeting_name}", exc)

    # ------------------------------------------
    # 3. HEARTBEAT (IDLE DAYS)
    # ------------------------------------------
    if not action_taken:
        print(f"💤 Idle Day ({today_name}). Sending Heartbeat...")
        hb_subject, hb_body = templates.build_heartbeat_email(today_name, today_str)
        utils.send_email(hb_subject, hb_body, config.ADMIN_EMAILS)


if __name__ == "__main__":
    run_robot()

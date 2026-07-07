import os
from core.dhis2.dhis2_helpers import get_audit_sql_view_data, retrieve_audit_sql_view_data
from core.utils.utils import get_since, save_since, format_timestamp
from core.common.constants import constants
from core.audit.audit_helpers import save_audit_json
from core.db.session import SessionLocal
from core.config import settings
from core.common.debug import debug_log


SERVER_DHIS2_URL = settings.SERVER_DHIS2_URL
SERVER_DHIS2_AUTH = settings.SERVER_DHIS2_AUTH
SQL_VIEW_ID = settings.SQL_VIEW_ID
DATA_BASE_DIR = settings.DATA_BASE_DIR
OFFSET_HOURS = settings.OFFSET_HOURS


class AuditProcess:
    def __init__(self):
        pass

    def run(self):
        debug_log("AUDIT", "Running the audit process...")
        os.makedirs(DATA_BASE_DIR, exist_ok=True)

        try:
            since = get_since()
            current_since = format_timestamp(since)
            debug_log("AUDIT", f"Resolved 'since' window start: {current_since}")
            server = {
                "url": SERVER_DHIS2_URL,
                "auth": SERVER_DHIS2_AUTH,
                "authType": constants.BASIC
            }
            debug_log("AUDIT", f"Fetching audit SQL view data (view_id={SQL_VIEW_ID}, offset_hours={OFFSET_HOURS})")
            audit_data = get_audit_sql_view_data(server, SQL_VIEW_ID, current_since, OFFSET_HOURS)

            with SessionLocal() as db:
                debug_log("AUDIT", "Persisting fetched audit payload to the database")
                save_audit_json(db=db, payload=audit_data)
            save_since()
            debug_log("AUDIT", "Audit process completed successfully.")
        except Exception as e:
            debug_log("AUDIT", f"Error during audit process: {e}", level="ERROR", exc=e)
            raise e

    def automatic_run(self, sql_view_id: str, resource_uid: str = None, created_at: str = None, offset_hours: int = OFFSET_HOURS):
        debug_log("AUTO AUDIT", f"Running the automatic audit process (resource_uid={resource_uid}, created_at={created_at})")
        os.makedirs(DATA_BASE_DIR, exist_ok=True)

        try:
            if not created_at or not sql_view_id or not resource_uid:
                raise ValueError("created_at, sql_view_id, and resource_uid parameters are required for automatic_run method")

            current_created_at = format_timestamp(created_at)
            debug_log("AUTO AUDIT", f"Formatted created_at window: {current_created_at}")

            server = {
                "url": SERVER_DHIS2_URL,
                "auth": SERVER_DHIS2_AUTH,
                "authType": constants.BASIC
            }
            debug_log("AUTO AUDIT", f"Retrieving audit SQL view data (view_id={sql_view_id}, offset_hours={offset_hours})")
            audit_data = retrieve_audit_sql_view_data(server, sql_view_id, resource_uid, current_created_at, offset_hours)

            with SessionLocal() as db:
                debug_log("AUTO AUDIT", "Persisting retrieved audit payload to the database")
                save_audit_json(db=db, payload=audit_data)
            save_since()
            debug_log("AUTO AUDIT", "Automatic audit process completed successfully.")
        except Exception as e:
            debug_log("AUTO AUDIT", f"Error during automatic audit process: {e}", level="ERROR", exc=e)
            raise e

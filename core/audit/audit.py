import os
import json
from dotenv import load_dotenv
from core.dhis2.dhis2_helpers import get_audit_sql_view_data, retrieve_audit_sql_view_data
from core.utils.utils import get_since, save_since, format_timestamp
from core.common.constants import constants
from core.audit.audit_helpers import save_audit_json
from core.db.session import SessionLocal
from core.common.logs import get_logger, log_exception, log_separator


db = SessionLocal()
load_dotenv()

logger = get_logger(__name__)


SERVER_DHIS2_URL = os.getenv("SERVER_DHIS2_URL", "https://play.im.dhis2.org/stable-2-41-8")
SERVER_DHIS2_AUTH = os.getenv("SERVER_DHIS2_AUTH", "YWRtaW46ZGlzdHJpY3Q=")
SQL_VIEW_ID = os.getenv("SQL_VIEW_ID", "k7RGz4qMNXk")
DATA_BASE_DIR = os.getenv("DATA_BASE_DIR", "/data")
OFFSET_HOURS = int(os.getenv("OFFSET_HOURS", "2"))


class AuditProcess:
    def __init__(self):
        pass

    def run(self):
        log_separator("AUDIT RUN")
        logger.info("Running the audit process...")
        os.makedirs(DATA_BASE_DIR, exist_ok=True)

        try:
            since = get_since()
            current_since = format_timestamp(since)
            server = {
                "url": SERVER_DHIS2_URL,
                "auth": SERVER_DHIS2_AUTH,
                "authType": constants.BASIC
            }
            audit_data = get_audit_sql_view_data(server, SQL_VIEW_ID, current_since, OFFSET_HOURS)

            save_audit_json(db=db, payload=audit_data)
            save_since()
            logger.info("Audit process completed successfully.")
        except Exception as e:
            log_exception(logger, f"Error during audit process: {e}")
            raise e

    def automatic_run(self, sql_view_id: str, resource_uid: str = None, created_at: str = None, offset_hours: int = OFFSET_HOURS):
        log_separator("AUTOMATIC AUDIT RUN")
        logger.info("Running the automatic audit process...")
        os.makedirs(DATA_BASE_DIR, exist_ok=True)

        try:
            if not created_at or not sql_view_id or not resource_uid:
                raise ValueError("created_at, sql_view_id, and resource_uid parameters are required for automatic_run method")

            current_created_at = format_timestamp(created_at)

            server = {
                "url": SERVER_DHIS2_URL,
                "auth": SERVER_DHIS2_AUTH,
                "authType": constants.BASIC
            }
            audit_data = retrieve_audit_sql_view_data(server, sql_view_id, resource_uid, current_created_at, offset_hours)

            save_audit_json(db=db, payload=audit_data)
            save_since()
            logger.info("Automatic audit process completed successfully.")
        except Exception as e:
            log_exception(logger, f"Error during automatic audit process: {e}")
            raise e

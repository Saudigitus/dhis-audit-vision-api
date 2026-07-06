import json
import os
import logging
from core.common.utils import make_request, generate_headers
from core.common.constants import request_methods
from dotenv import load_dotenv
from core.common.constants import constants, request_methods
from core.common.logs import get_logger, log_exception
import json
import requests

import urllib3
# Desabilita apenas o aviso de certificado não verificado
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


load_dotenv()

os.makedirs("logs", exist_ok=True)

logger = get_logger(__name__)


DATA_BASE_DIR = os.getenv("DATA_BASE_DIR", "./data")


def save_erro_log(exception: Exception, index: int, chunk: dict) -> None:
    logging.basicConfig(filename='logs/load_event_errors.log', level=logging.ERROR, format='%(asctime)s - %(levelname)s - %(message)s')
    logger = logging.getLogger(__name__)

    logger.error(f"Chunk {index} failed: {str(exception)} || Failed data (chunk {index}): {chunk}")
    response_data = None
    if exception.response is not None:
        try:
            response_data = exception.response.json()
        except ValueError:
            response_data = exception.text

    logger.error(f"Error response for (chunk {index}): {response_data}")


def save_succes_log(index: int, response: dict) -> None:
    logging.basicConfig(filename='logs/load_event_success.log', level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    logger = logging.getLogger(__name__)
    logger.info(f"Response data (chunk {index}): {response}")


def get_audit_sql_view_data(server: dict, view_id: str, since: str, offset_hours: int) -> dict:
    headers = generate_headers(server=server)
    page = 1
    page_size = 100
    all_rows = []
    result = {}

    while True:
        params = f"pageSize={page_size}&page={page}&var=since_datetime:{since}&var=offset_hours:{offset_hours}"
        url = f"{server.get('url')}/api/sqlViews/{view_id}/data.json?{params}"
        response = make_request(url=url, method=request_methods.GET, headers=headers)

        if not result:
            result = response  # capture full structure on first page

        logger.debug("Total pages = %s - Fetched page %s with %s rows", response.get('pager', {}).get('pageCount', 1), page, len(response.get('listGrid', {}).get('rows', [])))

        all_rows.extend(response.get("listGrid", {}).get("rows", []))

        pager = response.get("pager", {})

        if pager.get("page") >= pager.get("pageCount"):
            break

        page += 1

    # update rows and pager with final accumulated data
    result["listGrid"]["rows"] = all_rows
    result["listGrid"]["height"] = len(all_rows)
    result["pager"]["page"] = 1
    result["pager"]["pageSize"] = len(all_rows)

    return result


def get_resouce_object_data(server: dict, resource: str, resource_id: str) -> dict:
    try:
        url = f"{server.get('url')}/api/{resource}/{resource_id}.json?fields=*"
        logger.debug("Fetching data from URL: %s", url)
        headers = generate_headers(server=server)
        response = requests.get(url, headers=headers, verify=False)
        if response.status_code == 404:
            logger.warning("Resource not found at URL: %s", url)
            return {}
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        log_exception(logger, f"Error fetching resource data: {e}")
        raise e


def get_resources_mapping() -> dict:
    try:
        with open(f"{DATA_BASE_DIR}/klass_resouce_mapping.json", "r") as f:
            mapping = json.load(f)
        return mapping
    except Exception as e:
        log_exception(logger, f"Error loading resource mapping: {e}")
        raise e


def retrieve_audit_sql_view_data(server: dict, view_id: str, resource_uid: str, created_at: str, offset_hours: int) -> dict:
    headers = generate_headers(server=server)
    params = f"var=resource_uid:{resource_uid}&var=created_at:{created_at}&var=offset_hours:{offset_hours}"
    url = f"{server.get('url')}/api/sqlViews/{view_id}/data.json?{params}"
    return make_request(url=url, method=request_methods.GET, headers=headers)


def extract_all_ids(data: dict | list, seen: set = None) -> list[str]:
    """
    Recursively extracts all 'id' values from a nested dict/list structure.
    Uses a set to avoid duplicates.
    """
    if seen is None:
        seen = set()

    if isinstance(data, dict):
        if "id" in data and data["id"] not in seen:
            seen.add(data["id"])
        for value in data.values():
            extract_all_ids(value, seen)

    elif isinstance(data, list):
        for item in data:
            extract_all_ids(item, seen)

    return list(seen)


def get_dhis2_program(server: dict, program_id: str) -> dict:
    headers = generate_headers(server=server)
    url = f"{server.get('url')}/api/programs/{program_id}.json?fields=*"
    return make_request(url=url, method=request_methods.GET, headers=headers)


def get_dhis2_dataset(server: dict, dataset_id: str) -> dict:
    headers = generate_headers(server=server)
    url = f"{server.get('url')}/api/dataSets/{dataset_id}.json?fields=*"
    return make_request(url=url, method=request_methods.GET, headers=headers)


def get_program_dependants(server: dict, program_id: str) -> dict:
    try:
        program = get_dhis2_program(server, program_id)
        all_ids = extract_all_ids(program)
        return all_ids
    except Exception as e:
        log_exception(logger, f"Error fetching program dependants: {e}")
        raise e


def get_dataset_dependants(server: dict, dataset_id: str) -> dict:
    try:
        dataset = get_dhis2_dataset(server, dataset_id)
        all_ids = extract_all_ids(dataset)
        return all_ids
    except Exception as e:
        log_exception(logger, f"Error fetching dataset dependants: {e}")
        raise e

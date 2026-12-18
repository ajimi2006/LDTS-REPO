import json
from typing import Any

from starlette.requests import Request

from .errors import bad_request


async def read_body(request: Request) -> tuple[dict, list[tuple[str, str, str, bytes]]]:
    """JSON body, or multipart/form-data -> (fields, [(field, filename, content_type, bytes)])."""
    ct = request.headers.get("content-type", "")
    if ct.startswith("multipart/form-data") or ct.startswith("application/x-www-form-urlencoded"):
        form = await request.form(max_files=10, max_fields=40)
        fields: dict[str, Any] = {}
        files = []
        for k, v in form.multi_items():
            if hasattr(v, "filename"):
                files.append((k, v.filename or "", v.content_type or "", await v.read()))
            else:
                fields[k] = v
        return fields, files
    raw = await request.body()
    if not raw:
        return {}, []
    try:
        data = json.loads(raw)
    except ValueError:
        raise bad_request("Malformed JSON body")
    if not isinstance(data, dict):
        raise bad_request("Expected a JSON object")
    return data, []


def page_limits(page: int, size: int) -> tuple[int, int]:
    return size, (page - 1) * size

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.core.logging import get_correlation_id, set_correlation_id
from app.core.utils import generate_correlation_id


def test_generate_correlation_id_is_uuid_format():
    cid = generate_correlation_id()
    parts = cid.split("-")
    assert len(parts) == 5
    assert len(cid) == 36


def test_generate_correlation_id_unique():
    ids = {generate_correlation_id() for _ in range(100)}
    assert len(ids) == 100


def test_correlation_id_propagates_via_contextvar():
    cid = generate_correlation_id()
    set_correlation_id(cid)
    assert get_correlation_id() == cid


def test_correlation_id_can_be_overwritten():
    set_correlation_id("first-id")
    assert get_correlation_id() == "first-id"
    set_correlation_id("second-id")
    assert get_correlation_id() == "second-id"


@pytest.mark.asyncio
async def test_correlation_middleware_generates_id(mocker):
    from app.api.middleware.correlation import CorrelationIDMiddleware, CORRELATION_ID_HEADER

    captured_id = {}

    async def mock_call_next(request):
        from starlette.responses import Response

        captured_id["id"] = get_correlation_id()
        return Response("ok")

    from starlette.testclient import TestClient
    from starlette.applications import Starlette
    from starlette.routing import Route

    async def homepage(request):
        from starlette.responses import Response

        return Response("ok")

    app = Starlette(routes=[Route("/", homepage)])
    app.add_middleware(CorrelationIDMiddleware)
    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/")
    assert CORRELATION_ID_HEADER in response.headers
    assert len(response.headers[CORRELATION_ID_HEADER]) == 36

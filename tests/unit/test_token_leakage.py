"""Regression tests: access tokens must never reach stdout or the logs."""

import logging

import httpx
import pytest

from secure_agent.auth.obo_client import OBOClient, OBOError
from secure_agent.graph.graph_client import GraphAuthError, GraphClient

TOKEN = "SENSITIVEHEADER.SENSITIVEPAYLOAD.SENSITIVESIGNATURE"

CALLS = [
    ("get_me", {}),
    ("get_messages", {}),
    ("search_sharepoint", {"query": "report"}),
    (
        "get_events",
        {
            "start_datetime": "2026-01-01T00:00:00Z",
            "end_datetime": "2026-01-02T00:00:00Z",
        },
    ),
]


@pytest.mark.parametrize("status", [200, 401])
@pytest.mark.parametrize(("method", "kwargs"), CALLS)
async def test_graph_calls_never_output_token(method, kwargs, status, caplog, capsys):
    seen_auth: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append(request.headers["authorization"])
        return httpx.Response(status, json={"value": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = GraphClient(http_client=http)
        with caplog.at_level(logging.DEBUG):
            if status == 401:
                with pytest.raises(GraphAuthError):
                    await getattr(client, method)(token=TOKEN, **kwargs)
            else:
                await getattr(client, method)(token=TOKEN, **kwargs)

    assert seen_auth == [f"Bearer {TOKEN}"]
    captured = capsys.readouterr()
    assert "SENSITIVE" not in caplog.text + captured.out + captured.err


async def test_invalid_obo_token_value_is_not_exposed(mocker, caplog):
    app = mocker.MagicMock()
    app.acquire_token_on_behalf_of.return_value = {
        "access_token": {"unexpected": TOKEN},
        "expires_in": 3600,
    }
    client = OBOClient(
        tenant_id="tenant", client_id="client", client_secret="secret", app=app
    )

    with caplog.at_level(logging.DEBUG), pytest.raises(OBOError) as exc_info:
        await client.exchange("user-token", ["User.Read"])

    assert "SENSITIVE" not in caplog.text + str(exc_info.value)

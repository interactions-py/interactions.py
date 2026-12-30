from unittest.mock import AsyncMock

import pytest

from interactions.api.http.http_requests.webhooks import WebhookRequests


@pytest.mark.parametrize(
    ("token", "endpoint"),
    [(None, "/webhooks/123"), ("abc", "/webhooks/123/abc")],
)
@pytest.mark.parametrize(
    ("method", "args"),
    [("get_webhook", ()), ("modify_webhook", ("name", None, 456)), ("delete_webhook", ())],
)
async def test_webhook_endpoint_with_and_without_token(method, args, token, endpoint) -> None:
    requests = WebhookRequests()
    requests.request = AsyncMock()

    await getattr(requests, method)(123, *args, webhook_token=token)

    route = requests.request.await_args.args[0]
    assert route.resolved_path == endpoint

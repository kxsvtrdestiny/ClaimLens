from unittest.mock import patch

import httpx
import pytest

from app.providers.deepseek import DeepSeekProvider, ProviderError
from app.schemas.claims import DraftClaims


@pytest.mark.parametrize(
    ("content", "reason", "expected"),
    [
        ('{"claims":[]}', "stop", True),
        ('{"claims":[{"text":"malformed"}]}', "stop", False),
        ('{"claims":[]}', "length", False),
    ],
)
def test_openai_compatible_request_and_schema_validation(content, reason, expected):
    def handle(request):
        assert request.url == "https://api.deepseek.com/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-key"
        assert b'"response_format":{"type":"json_object"}' in request.content
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": reason, "message": {"content": content}}],
            },
        )

    real_client = httpx.Client

    def mock_client(**kwargs):
        return real_client(transport=httpx.MockTransport(handle), **kwargs)

    provider = DeepSeekProvider("test-key", "https://api.deepseek.com/v1", "deepseek-chat")
    with patch("app.providers.deepseek.httpx.Client", side_effect=mock_client):
        if expected:
            assert provider.generate_structured("prompt", "{}", DraftClaims).claims == []
        else:
            with pytest.raises(ProviderError, match="structured data"):
                provider.generate_structured("prompt", "{}", DraftClaims)

import httpx
from pydantic import ValidationError


class ProviderError(RuntimeError):
    pass


class ProviderUnavailable(ProviderError):
    pass


class ProviderTimeout(ProviderError):
    pass


class DeepSeekProvider:
    def __init__(self, api_key, base_url, model):
        self.api_key = api_key
        self.base_url = base_url
        self.model = model

    def generate_structured(self, system_prompt, payload, schema):
        if not self.api_key:
            raise ProviderUnavailable("Configure DEEPSEEK_API_KEY before extracting claims")
        if httpx.URL(self.base_url).scheme != "https":
            raise ProviderUnavailable("DEEPSEEK_BASE_URL must use HTTPS")
        try:
            with httpx.Client(base_url=self.base_url, timeout=45) as client:
                response = client.post(
                    "chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": payload},
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0,
                        "max_tokens": 8192,
                    },
                )
                response.raise_for_status()
        except httpx.TimeoutException:
            raise ProviderTimeout("DeepSeek request timed out") from None
        except httpx.HTTPError:
            raise ProviderError(
                "DeepSeek request failed. Check the service and configuration"
            ) from None
        try:
            choice = response.json()["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ValueError("Incomplete response")
            return schema.model_validate_json(choice["message"]["content"])
        except (ValidationError, ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("DeepSeek returned invalid or incomplete structured data") from None

"""Amazon Bedrock (Converse API) üzerinden Claude çağrısı ve JSON çıktı ayrıştırma."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol

log = logging.getLogger(__name__)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)
# İlk seçenek string'leri olduğu gibi tüketir; yalnızca string dışındaki virgül yakalanır.
_TRAILING_COMMA_RE = re.compile(r'("(?:\\.|[^"\\])*")|,(?=\s*[}\]])')


class LLMClient(Protocol):
    def complete_json(self, system: str, user: str, max_tokens: int = 4096) -> Any: ...


def parse_json(text: str) -> Any:
    """Modelin çıktısından JSON'u çıkarır (code fence, baştaki/sondaki metin ve
    kapanıştan önceki fazladan virgül tolere edilir)."""
    cleaned = _FENCE_RE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = min((i for i in (cleaned.find("{"), cleaned.find("[")) if i != -1), default=-1)
        end = max(cleaned.rfind("}"), cleaned.rfind("]"))
        if start == -1 or end <= start:
            raise
        body = cleaned[start : end + 1]
        try:
            return json.loads(body)
        except json.JSONDecodeError:  # Haiku uzun çıktılarda ara sıra sonda virgül bırakıyor
            return json.loads(_TRAILING_COMMA_RE.sub(lambda m: m[1] or "", body))


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


class BedrockClient:
    def __init__(self, model_id: str, region: str, client=None):
        import boto3
        from botocore.config import Config

        self.model_id = model_id
        self.client = client or boto3.client(
            "bedrock-runtime",
            region_name=region,
            # En uzun call (discovery seçimi) ~40 sn; varsayılan 60 sn'ye payı az. Deneme sayısı,
            # takılan call'lar Lambda'nın 10 dakikasını aşmasın diye sınırlı.
            config=Config(read_timeout=120, retries={"total_max_attempts": 3, "mode": "standard"}),
        )
        self.usage = Usage()

    def complete_json(self, system: str, user: str, max_tokens: int = 4096) -> Any:
        resp = self.client.converse(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": user}]}],
            inferenceConfig={"maxTokens": max_tokens, "temperature": 0},
        )
        usage = resp.get("usage", {})
        self.usage.input_tokens += usage.get("inputTokens", 0)
        self.usage.output_tokens += usage.get("outputTokens", 0)
        text = "".join(block.get("text", "") for block in resp["output"]["message"]["content"])
        return parse_json(text)

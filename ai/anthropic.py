from anthropic import Anthropic
from time import time

from ai.base import AbstractGenAIClient, GenAIResponse, GenAIMessage

try:
    from config.auth import claude_key
except ImportError:
    claude_key = None


# The API (version 2026-10-21) rejects sampling params on every model.
# Commands still pass them for the OpenAI client, so drop them here.
SAMPLING_PARAMS = ("temperature", "top_p", "top_k")

# On a safety refusal, retry server-side on the model Anthropic recommends
# for that refusal category.
REFUSAL_FALLBACK = {
    "betas": ["server-side-fallback-2026-07-01"],
    "fallbacks": "default",
}

# Per-model request params.
MODEL_PARAMS = {
    # Chat-style replies: low effort keeps latency/cost close to Sonnet 4.5.
    "claude-sonnet-5-5": {"output_config": {"effort": "low"}, **REFUSAL_FALLBACK},
    # Set explicitly: Opus 5.5 defaults to medium (Opus 4.5 defaulted to high).
    "claude-opus-5-5": {"output_config": {"effort": "medium"}, **REFUSAL_FALLBACK},
}

REFUSAL_MESSAGE = "Claude se negó a responder este mensaje."


class ClaudeClient(AbstractGenAIClient):
    def create_client(self):
        self.api_key = claude_key
        if self.api_key is None or self.api_key == "":
            raise ValueError("Claude API key not found.")
        return Anthropic(api_key=self.api_key)

    def generate(
        self, conversation: list[GenAIMessage], system: str = "", **kwargs
    ) -> GenAIResponse:
        system = self.add_extra_prompt(system, kwargs)
        max_tokens = kwargs.pop("max_tokens", 4096)
        for param in SAMPLING_PARAMS:
            kwargs.pop(param, None)
        # Beta endpoint: server-side refusal fallbacks are a beta feature.
        request = self.client.beta.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[msg.to_dict() for msg in conversation],
            **{**MODEL_PARAMS.get(self.model, {}), **kwargs},
        )
        response = self.parse_response(request)
        self.save_request(response)
        return response

    def parse_response(self, response) -> GenAIResponse:
        # Newer models can return thinking/fallback blocks before the text,
        # so content[0] is not guaranteed to be text.
        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        if response.stop_reason == "refusal":
            # Declined even after any fallback; discard any partial text.
            text = REFUSAL_MESSAGE
        return GenAIResponse(
            id=response.id,
            response=response,
            datetime=int(time()),
            message=text,
            model=response.model,
            usage={
                "input": response.usage.input_tokens,
                "output": response.usage.output_tokens,
            },
        )

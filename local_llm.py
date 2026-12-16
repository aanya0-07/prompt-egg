"""Free local model through Ollama (https://ollama.com), used when there is no Anthropic API key.

Ollama runs the model on your own computer, so no API key or payment is needed.
    1. Install Ollama from https://ollama.com/download and open it.
    2. In Terminal:  ollama pull qwen2.5:7b
Choose another model with the ECOBILL_MODEL environment variable, e.g. ECOBILL_MODEL=llama3.2:3b
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from pydantic import BaseModel, ValidationError

OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
LOCAL_MODEL = os.environ.get("ECOBILL_MODEL", "qwen2.5:7b")

# Fixed settings so that every prompt version is run in exactly the same way.
OPTIONS = {
    "temperature": 0,     # same answer each run, so the prompt text is the only thing that changes
    "seed": 42,
    "num_ctx": 8192,      # room for the longest prompt (V5 + household); Ollama's default is smaller
    "num_predict": 3000,  # maximum length of one answer
}


class OllamaClient:
    """A small client for Ollama's /api/chat endpoint with JSON-schema (structured) output."""

    def __init__(self, model: str = LOCAL_MODEL, url: str = OLLAMA_URL, timeout: int = 900):
        self.model, self.url, self.timeout = model, url, timeout

    @property
    def name(self) -> str:
        return f"{self.model} (local, Ollama)"

    def available(self) -> bool:
        """True if Ollama is running and the model has been downloaded."""
        try:
            with urllib.request.urlopen(f"{self.url}/api/tags", timeout=3) as r:
                tags = json.load(r)
        except (urllib.error.URLError, OSError, ValueError):
            return False
        names = {m.get("name", "") for m in tags.get("models", [])}
        return self.model in names or f"{self.model}:latest" in names

    def parse(self, system: str, user: str, schema: type[BaseModel], retries: int = 2) -> BaseModel:
        # Ollama uses the schema only to constrain the output, so the field descriptions (e.g. "Exactly 5 tips")
        # are also given in the message, as Claude's structured-output mode shows them to the model.
        user = f"{user}\n\nReply only with JSON that follows this schema:\n{json.dumps(schema.model_json_schema())}"
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            # a retry samples a little, otherwise temperature 0 would repeat the same broken answer
            options = OPTIONS if attempt == 0 else {**OPTIONS, "temperature": 0.3, "seed": 42 + attempt}
            body = json.dumps({
                "model": self.model,
                "messages": messages,
                "format": schema.model_json_schema(),
                "stream": False,
                "options": options,
            }).encode()
            req = urllib.request.Request(f"{self.url}/api/chat", data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    content = json.load(r)["message"]["content"]
                return schema.model_validate_json(content)
            except (ValidationError, ValueError, KeyError) as e:  # reply did not fit the schema
                last_error = e
            except urllib.error.URLError as e:
                raise RuntimeError(f"Cannot reach Ollama at {self.url}. Is the Ollama app running? ({e})") from e
            time.sleep(1)
        raise RuntimeError(f"Model reply did not match the schema after {retries + 1} tries: {last_error}")

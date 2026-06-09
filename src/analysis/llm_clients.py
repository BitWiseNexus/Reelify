"""
Thin abstraction over Gemini and Groq LLM APIs.
Each client exposes a single generate(prompt) -> str method.
"""

import os
import time
from src.utils.logger import get_logger

log = get_logger(__name__)

class QuotaExhaustedError(RuntimeError):
    """Raised when an LLM provider quota is fully exhausted after retries."""


class GeminiClient:
    def __init__(self, model: str = "gemini-2.0-flash"):
        from google import genai
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or api_key == "your_gemini_api_key_here":
            raise ValueError("GEMINI_API_KEY not set in .env")
        self._client = genai.Client(api_key=api_key)
        self._model_name = model
        log.info(f"Gemini client ready: [bold]{model}[/bold]")

    def generate(self, prompt: str) -> str:
        import re
        from google.genai.errors import ClientError

        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = self._client.models.generate_content(
                    model=self._model_name,
                    contents=prompt,
                )
                return response.text
            except ClientError as e:
                # google-genai stores HTTP code as .code; fall back to string scan
                http_code = getattr(e, "code", None) or getattr(e, "status_code", None)
                is_429 = http_code == 429 or "429" in str(e)
                if is_429:
                    match = re.search(r"retry in (\d+)", str(e))
                    wait = int(match.group(1)) + 2 if match else 15 * (attempt + 1)
                    if attempt < max_retries - 1:
                        log.warning(
                            f"Gemini rate-limited (429). Waiting {wait}s "
                            f"(attempt {attempt + 1}/{max_retries})…"
                        )
                        time.sleep(wait)
                    else:
                        raise QuotaExhaustedError(
                            f"Gemini quota exhausted after {max_retries} retries. "
                            "Falling back to Groq automatically."
                        ) from e
                else:
                    raise


class GroqClient:
    def __init__(self, model: str = "llama-3.3-70b-versatile"):
        from groq import Groq
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key or api_key == "your_groq_api_key_here":
            raise ValueError("GROQ_API_KEY not set in .env")
        self._client = Groq(api_key=api_key)
        self._model = model
        log.info(f"Groq client ready: [bold]{model}[/bold]")

    def generate(self, prompt: str) -> str:
        chat = self._client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=self._model,
        )
        return chat.choices[0].message.content


def get_llm_client(provider: str, model: str):
    """Factory — returns whichever client is configured."""
    if provider == "gemini":
        return GeminiClient(model)
    elif provider == "groq":
        return GroqClient(model)
    else:
        raise ValueError(f"Unknown LLM provider: {provider!r}")

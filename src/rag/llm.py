"""Thin wrapper around Ollama for local LLM generation in the RAG pipeline.

Falls back gracefully when Ollama is not running — callers always get a
usable response (either LLM-generated or a structured template answer).

Usage:
    from src.rag.llm import OllamaLLM

    llm = OllamaLLM()                          # defaults to qwen2.5:0.5b
    answer = llm.generate(prompt="...", context="...")
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Generator, Optional

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "qwen2.5:0.5b"
DEFAULT_BASE_URL = "http://localhost:11434"
REQUEST_TIMEOUT = 15
MAX_RETRIES = 2
RETRY_DELAYS = [1.0, 2.0]


@dataclass
class LLMConfig:
    model: str = DEFAULT_MODEL
    base_url: str = field(default_factory=lambda: os.environ.get("OLLAMA_HOST", DEFAULT_BASE_URL))
    timeout: int = REQUEST_TIMEOUT
    temperature: float = 0.3
    top_p: float = 0.85
    num_ctx: int = 2048
    repeat_penalty: float = 1.1
    num_predict: int = 220
    num_thread: int = field(default_factory=lambda: min(8, os.cpu_count() or 4))


REPROBE_INTERVAL = 60  # seconds to wait before re-probing after a failure
MAX_HISTORY_CHARS = 1600


class OllamaLLM:
    """Generate natural-language answers via a local Ollama model.

    The instance probes connectivity once on first use and caches the
    result so subsequent calls are fast. If Ollama is unreachable the
    ``available`` property returns False and ``generate`` returns None,
    letting callers fall back to template-based answers.

    After a failed probe, the instance re-probes every REPROBE_INTERVAL
    seconds so it automatically recovers when Ollama becomes available.
    """

    def __init__(self, config: LLMConfig | None = None):
        self.config = config or LLMConfig()
        self._client = None
        self._available: bool | None = None
        self._last_probe_time: float = 0.0

    # ------------------------------------------------------------------
    # Connectivity
    # ------------------------------------------------------------------

    def _ensure_client(self):
        if self._client is not None:
            return
        try:
            import ollama as _ollama
            self._client = _ollama.Client(
                host=self.config.base_url,
                timeout=self.config.timeout,
            )
        except ImportError:
            logger.warning("ollama package not installed — LLM generation disabled")
            self._available = False

    def probe(self) -> bool:
        """Check whether Ollama is reachable and the model is available."""
        self._ensure_client()
        if self._client is None:
            self._last_probe_time = time.time()
            return False
        try:
            response = self._client.list()
            models = (
                response.get("models", [])
                if isinstance(response, dict)
                else getattr(response, "models", [])
            )
            available_models = set()
            for model in models:
                if isinstance(model, dict):
                    name = model.get("model") or model.get("name")
                else:
                    name = getattr(model, "model", None) or getattr(model, "name", None)
                if name:
                    available_models.add(name)
            configured_model = self.config.model
            self._available = configured_model in available_models or (
                ":" not in configured_model
                and f"{configured_model}:latest" in available_models
            )
            if not self._available:
                logger.warning("Ollama model %s is not installed", self.config.model)
            self._last_probe_time = time.time()
            return self._available
        except Exception as exc:
            logger.info("Ollama not reachable: %s", exc)
            self._available = False
            self._last_probe_time = time.time()
            return False

    @property
    def available(self) -> bool:
        if self._available is None:
            return self.probe()
        # Re-probe periodically after a failure so we recover when Ollama
        # comes back online without requiring a full backend restart.
        if not self._available and (time.time() - self._last_probe_time) >= REPROBE_INTERVAL:
            logger.info("Re-probing Ollama after %ds cooldown...", REPROBE_INTERVAL)
            return self.probe()
        return self._available

    def _reset_available(self):
        """Reset availability so next call re-probes instead of permanently giving up."""
        self._available = None

    # ------------------------------------------------------------------
    # Internal: build messages + options
    # ------------------------------------------------------------------

    def _build_messages(
        self,
        prompt: str,
        context: str = "",
        system: str = "",
        history: list[dict[str, str]] | None = None,
        max_context_chars: int = 2400,
    ) -> list[dict[str, str]]:
        return build_chat_messages(
            prompt=prompt,
            context=context,
            system=system,
            history=history,
            max_context_chars=max_context_chars,
        )

    def _build_options(self) -> dict[str, int | float]:
        return {
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            "num_ctx": self.config.num_ctx,
            "repeat_penalty": self.config.repeat_penalty,
            "num_predict": self.config.num_predict,
            "num_thread": self.config.num_thread,
        }

    def generate(
        self,
        prompt: str,
        context: str = "",
        system: str = "",
        history: list[dict[str, str]] | None = None,
        max_context_chars: int = 2400,
    ) -> str | None:
        """Generate a complete answer from the LLM.

        Returns the generated text, or None if the LLM is unavailable or
        an error occurs after retries. Callers should fall back to template
        answers on None.
        """
        self._ensure_client()
        if self._client is None or not self.available:
            return None

        messages = self._build_messages(prompt, context, system, history, max_context_chars)
        options = self._build_options()

        for attempt in range(1 + MAX_RETRIES):
            try:
                response_stream = self._client.chat(
                    model=self.config.model,
                    messages=messages,
                    options=options,
                    stream=True,
                )
                response_text = []
                for chunk in response_stream:
                    if "message" in chunk and "content" in chunk["message"]:
                        response_text.append(chunk["message"]["content"])
                return "".join(response_text).strip()
            except Exception as exc:
                logger.warning(
                    "Ollama generation failed (attempt %d/%d): %s",
                    attempt + 1, 1 + MAX_RETRIES, exc,
                )
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAYS[attempt])
                    continue
                self._reset_available()
                return None

    # ------------------------------------------------------------------
    # Generation (streaming) — yields token chunks
    # ------------------------------------------------------------------

    def generate_stream(
        self,
        prompt: str,
        context: str = "",
        system: str = "",
        history: list[dict[str, str]] | None = None,
        max_context_chars: int = 2400,
    ) -> Generator[str, None, None]:
        """Yield token chunks from the LLM as they arrive.

        Falls back silently if the LLM is unavailable — yields nothing.
        """
        self._ensure_client()
        if self._client is None or not self.available:
            return

        messages = self._build_messages(prompt, context, system, history, max_context_chars)
        options = self._build_options()

        for attempt in range(1 + MAX_RETRIES):
            try:
                response_stream = self._client.chat(
                    model=self.config.model,
                    messages=messages,
                    options=options,
                    stream=True,
                )
                for chunk in response_stream:
                    if "message" in chunk and "content" in chunk["message"]:
                        yield chunk["message"]["content"]
                return
            except Exception as exc:
                logger.warning(
                    "Ollama streaming failed (attempt %d/%d): %s",
                    attempt + 1, 1 + MAX_RETRIES, exc,
                )
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAYS[attempt])
                    continue
                self._reset_available()
                return

    def pull_model(self) -> bool:
        """Pull the configured model if not already present. Returns True on success."""
        self._ensure_client()
        if self._client is None:
            return False
        try:
            logger.info("Pulling model %s (this may take a while)...", self.config.model)
            self._client.pull(self.config.model)
            logger.info("Model %s ready", self.config.model)
            return True
        except Exception as exc:
            logger.error("Failed to pull model %s: %s", self.config.model, exc)
            return False


def build_chat_messages(
    prompt: str,
    context: str = "",
    system: str = "",
    history: list[dict[str, str]] | None = None,
    max_context_chars: int = 2400,
) -> list[dict[str, str]]:
    """Build the exact inference messages used by both runtime and SFT training."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    if history:
        bounded_history = []
        remaining_chars = MAX_HISTORY_CHARS
        for message in reversed(history[-6:]):
            role = message.get("role")
            content = message.get("content")
            if role not in {"user", "assistant"} or not isinstance(content, str):
                continue
            content = content.strip()
            if not content or remaining_chars <= 0:
                continue
            content = content[-remaining_chars:]
            bounded_history.append({"role": role, "content": content})
            remaining_chars -= len(content)
        messages.extend(reversed(bounded_history))
    if context and len(context) > max_context_chars:
        context = context[:max_context_chars]
    if context:
        full_prompt = f"JobPulse evidence:\n\n{context}\n\n---\n\n{prompt}"
    else:
        full_prompt = f"No relevant JobPulse evidence was found.\n\n---\n\n{prompt}"
    messages.append({"role": "user", "content": full_prompt})
    return messages


# ---------------------------------------------------------------------------
# System prompt for JobPulse — conversational, evidence-grounded answers
# ---------------------------------------------------------------------------

JOBPULSE_SYSTEM_PROMPT = """\
You are JobPulse, a warm and practical career guide for the African tech job market.
Use the recent conversation to understand follow-up questions and the supplied JobPulse evidence
to answer factual questions about jobs, skills, locations, and market demand. Do not invent
companies, openings, requirements, counts, salaries, or trends. Distinguish what a posting says
from general career advice, and say plainly when the evidence is insufficient. Answer the latest
question directly in natural, conversational language. Prefer a short paragraph; use bullets only
when listing several useful findings. Ask a brief follow-up only when it would help move the
conversation forward."""


def build_rag_prompt(question: str, question_type: str = "general") -> str:
    """Build the user prompt for the LLM with a clear evidence boundary."""
    return (
        f"Question category: {question_type}\n"
        f"Answer the user's latest question using the JobPulse evidence above: {question}\n\n"
        "Use earlier turns only to resolve references or preferences. If the evidence does not "
        "support a factual claim, be transparent about that."
    )
# ---------------------------------------------------------------------------
# Quick greeting responses (no LLM needed)
# ---------------------------------------------------------------------------

_GREETINGS = {
    "hello": "Hey there! I'm JobPulse, your go-to assistant for tech careers across Africa. What are you curious about?",
    "hi": "Hi! I can help you explore tech jobs, skills, and career paths across Africa. What would you like to know?",
    "hey": "Hey! Looking for tech job insights in Africa? I've got you covered. What's on your mind?",
    "good morning": "Good morning! Ready to explore some career opportunities? What are you looking for?",
    "good afternoon": "Good afternoon! What can I help you with today?",
    "good evening": "Good evening! Got questions about the African tech job market? I'm here to help.",
    "help": "I can help you with:\n- **Job searches** — find roles by skill, location, or company\n- **Skill demand** — see what's hot in the market\n- **Career advice** — plan your next move\n- **Market trends** — stay ahead of the curve\n\nJust ask me anything!",
    "who are you": "I'm JobPulse — your AI career assistant for the African tech market. I know about 9,500+ job postings across Nigeria, Kenya, South Africa, and beyond. Ask me anything!",
    "what can you do": "I can search jobs, tell you which skills are in demand, give career advice, and share market insights for African tech. What interests you?",
}


def detect_greeting(text: str) -> Optional[str]:
    """Return a quick conversational response for greetings, or None."""
    lowered = text.lower().strip().rstrip("!?.,;:")
    if lowered in _GREETINGS:
        return _GREETINGS[lowered]
    if any(lowered.startswith(g) for g in ("hello", "hi ", "hey")):
        return _GREETINGS["hello"]
    return None

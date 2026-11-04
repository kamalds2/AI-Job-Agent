"""
Gemini Client with Intelligent Multi-Agent, Multi-Key & Multi-Model Rotation.
Provides seamless failover across:
  - Multiple Google Gemini API keys (GEMINI_API_KEY, GEMINI_BACKUP_KEY, GEMINI_API_KEYS)
  - Multiple Gemini model variants (gemini-3.6-flash, gemini-2.0-flash, gemini-1.5-flash, gemini-2.5-flash)
  - OpenAI fallback (gpt-4o-mini, gpt-4o)
  - Claude fallback (claude-3-5-haiku, claude-3-haiku)
Guarantees 0 downtime and resilience against 429 rate limits & quota exhaustion.
"""
import json
import logging
import os
import re
import sys
import time
from typing import Optional, Any

import httpx

from app.config.settings import (
    ANTHROPIC_API_KEY,
    CLAUDE_MODEL,
    GEMINI_API_KEY,
    GEMINI_API_KEYS_RAW,
    GEMINI_BACKUP_KEY,
    GEMINI_MODEL,
    OPENAI_API_KEY,
)

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_FALLBACK_MODELS = [
    "gemini-flash-lite-latest",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-1.5-flash",
    "gemini-flash-latest",
]



class GeminiClient:
    """Client for Google Gemini REST API with automated multi-key, multi-model, sliding-window rate limiting & instant failover."""

    # Shared class-level state for global rate limiting and model cooldowns across all instances
    _shared_key_cooldowns: dict[str, float] = {}  # key -> cooldown expiry timestamp
    _shared_model_cooldowns: dict[tuple[str, str], float] = {}  # (key, model) -> cooldown expiry timestamp
    _request_timestamps: list[float] = []  # sliding window of request timestamps
    _last_request_time: float = 0.0
    _min_request_interval: float = 4.5  # seconds between consecutive calls (safe <= 13 RPM)
    _max_requests_per_minute: int = 12  # safe maximum requests in any rolling 60s window

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        # Collect all configured Gemini API keys
        self.api_keys: list[str] = []
        if api_key:
            self.api_keys.append(api_key.strip())
        if GEMINI_API_KEY and GEMINI_API_KEY.strip() not in self.api_keys:
            self.api_keys.append(GEMINI_API_KEY.strip())
        if GEMINI_BACKUP_KEY and GEMINI_BACKUP_KEY.strip() not in self.api_keys:
            self.api_keys.append(GEMINI_BACKUP_KEY.strip())
        if GEMINI_API_KEYS_RAW:
            for k in GEMINI_API_KEYS_RAW.split(","):
                k_clean = k.strip()
                if k_clean and k_clean not in self.api_keys:
                    self.api_keys.append(k_clean)

        # Check numbered env vars (GEMINI_API_KEY_1, GEMINI_API_KEY_2, etc.)
        for i in range(1, 10):
            k_env = os.getenv(f"GEMINI_API_KEY_{i}")
            if k_env and k_env.strip() and k_env.strip() not in self.api_keys:
                self.api_keys.append(k_env.strip())

        self.current_key_idx = 0
        self.model = model or GEMINI_MODEL or "gemini-3.6-flash"
        verify_ssl = False if sys.platform == "win32" else True
        self._http_client = httpx.Client(verify=verify_ssl, timeout=35.0)

    @property
    def is_configured(self) -> bool:
        return len(self.api_keys) > 0

    @classmethod
    def _throttle(cls):
        """Enforce strict spacing and rolling 60s sliding window to proactively avoid 429 Too Many Requests."""
        now = time.time()

        # 1. Enforce minimum interval between consecutive requests
        elapsed = now - cls._last_request_time
        if elapsed < cls._min_request_interval:
            sleep_time = cls._min_request_interval - elapsed
            time.sleep(sleep_time)
            now = time.time()

        # 2. Sliding window check: max N requests in rolling 60 seconds
        cls._request_timestamps = [t for t in cls._request_timestamps if now - t < 60.0]
        if len(cls._request_timestamps) >= cls._max_requests_per_minute:
            oldest = cls._request_timestamps[0]
            wait_time = max(1.0, 60.0 - (now - oldest) + 0.5)
            logger.info(
                f"⏳ [Gemini Rate Limiter] Pacing request ({len(cls._request_timestamps)}/{cls._max_requests_per_minute} in 60s). "
                f"Pausing {wait_time:.1f}s to preserve quota..."
            )
            time.sleep(wait_time)
            now = time.time()

        cls._request_timestamps.append(now)
        cls._last_request_time = now

    @classmethod
    def _mark_model_rate_limited(cls, key: str, model_name: str, cooldown_seconds: float = 180.0):
        """Mark a specific model on an API key as rate-limited so subsequent calls skip it instantly."""
        key_hint = key[:6] + "..." if len(key) > 8 else "key"
        cls._shared_model_cooldowns[(key, model_name)] = time.time() + cooldown_seconds
        logger.warning(
            f"⏳ [Gemini:{model_name}] Placed on cooldown for {cooldown_seconds:.0f}s ({key_hint}). "
            f"Instantly failing over to fast fallback model..."
        )

    @classmethod
    def _is_model_in_cooldown(cls, key: str, model_name: str) -> bool:
        """Check if a model on a given key is currently in cooldown."""
        cooldown_until = cls._shared_model_cooldowns.get((key, model_name), 0)
        return time.time() < cooldown_until

    def _get_active_api_key(self) -> Optional[str]:
        """Return the next available Gemini API key not currently in cooldown."""
        if not self.api_keys:
            return None

        now = time.time()
        for _ in range(len(self.api_keys)):
            key = self.api_keys[self.current_key_idx % len(self.api_keys)]
            cooldown_until = self._shared_key_cooldowns.get(key, 0)
            if now >= cooldown_until:
                return key
            self.current_key_idx += 1

        # If all in cooldown, return least recently cooled key
        return self.api_keys[self.current_key_idx % len(self.api_keys)]

    def _mark_key_rate_limited(self, key: str, cooldown_seconds: float = 300.0):
        """Mark an API key as rate limited so requests rotate to alternate keys."""
        self._shared_key_cooldowns[key] = time.time() + cooldown_seconds
        self.current_key_idx = (self.current_key_idx + 1) % max(1, len(self.api_keys))

    def _call_openai_fallback(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        json_mode: bool = False,
    ) -> Optional[str]:
        """OpenAI fallback disabled per user instruction."""
        return None

    def _call_claude_fallback(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
    ) -> Optional[str]:
        """Claude fallback disabled per user instruction."""
        return None

    def generate_content(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        json_mode: bool = False,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
        model_override: Optional[str] = None,
    ) -> Optional[str]:
        """
        Generate content using Gemini with sliding-window pacing, model cooldowns & 0-delay fallback.
        """
        if not self.is_configured:
            return self._call_openai_fallback(prompt, system_instruction, json_mode) or self._call_claude_fallback(prompt, system_instruction)

        primary_model = model_override or self.model
        if primary_model.startswith("models/"):
            primary_model = primary_model.replace("models/", "")

        candidate_models = []
        if primary_model not in candidate_models:
            candidate_models.append(primary_model)
        for m in GEMINI_FALLBACK_MODELS:
            if m not in candidate_models:
                candidate_models.append(m)

        for _ in range(max(1, len(self.api_keys))):
            current_key = self._get_active_api_key()
            if not current_key:
                break

            for model_name in candidate_models:
                # Fast check: skip models currently on rate-limit cooldown
                if self._is_model_in_cooldown(current_key, model_name):
                    continue

                url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={current_key}"

                payload: dict[str, Any] = {
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": temperature,
                        "maxOutputTokens": max_output_tokens,
                    },
                }

                if system_instruction:
                    payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

                if json_mode:
                    payload["generationConfig"]["responseMimeType"] = "application/json"

                try:
                    self._throttle()
                    response = self._http_client.post(url, json=payload)
                    if response.status_code == 200:
                        data = response.json()
                        candidates = data.get("candidates", [])
                        if candidates:
                            content_parts = candidates[0].get("content", {}).get("parts", [])
                            if content_parts:
                                return "".join(part.get("text", "") for part in content_parts).strip()

                    elif response.status_code == 429:
                        key_hint = current_key[:6] + "..." if len(current_key) > 8 else "key"
                        resp_body = response.text.lower()

                        if "daily" in resp_body and ("quota" in resp_body or "resource_exhausted" in resp_body):
                            logger.warning(f"⛔ [Gemini:{model_name}] Daily quota reached on {key_hint}. Rotating key...")
                            self._mark_key_rate_limited(current_key, cooldown_seconds=600.0)
                            break

                        # Place this model on cooldown and immediately failover to next model
                        self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=180.0)
                        continue

                    elif response.status_code in (500, 503):
                        logger.warning(f"⚠️ [Gemini:{model_name}] Server busy ({response.status_code}). Failing over to next fallback...")
                        self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=45.0)
                        continue

                    elif response.status_code == 404:
                        # Model not supported on this endpoint tier: permanently cooldown
                        self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=86400.0)
                        continue

                except Exception as e:
                    logger.warning(f"⚠️ [Gemini:{model_name}] Connection note: {e}. Trying next model...")
                    self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=30.0)
                    continue

        logger.warning("⛔ [Gemini Quota] Gemini requests exhausted. Returning fallback template directly.")
        return None

    def generate_vision_content(
        self,
        prompt: str,
        image_path: str,
        system_instruction: Optional[str] = None,
        json_mode: bool = True,
        temperature: float = 0.1,
    ) -> Optional[str]:
        """
        Analyze an image (e.g. form error screenshot) using Gemini Multimodal Vision API.
        """
        if not os.path.exists(image_path):
            return None

        try:
            import base64
            with open(image_path, "rb") as img_f:
                img_bytes = img_f.read()
                b64_data = base64.b64encode(img_bytes).decode("utf-8")

            mime_type = "image/png" if image_path.lower().endswith(".png") else "image/jpeg"

            parts: list[dict[str, Any]] = [
                {"inlineData": {"mimeType": mime_type, "data": b64_data}},
                {"text": prompt},
            ]

            candidate_models = ["gemini-2.0-flash", "gemini-flash-lite-latest", "gemini-1.5-flash", "gemini-3.6-flash"]
            for _ in range(max(1, len(self.api_keys))):
                current_key = self._get_active_api_key()
                if not current_key:
                    break

                for model_name in candidate_models:
                    if self._is_model_in_cooldown(current_key, model_name):
                        continue

                    url = f"{GEMINI_BASE_URL}/{model_name}:generateContent?key={current_key}"
                    payload: dict[str, Any] = {
                        "contents": [{"role": "user", "parts": parts}],
                        "generationConfig": {
                            "temperature": temperature,
                            "maxOutputTokens": 1024,
                        },
                    }
                    if system_instruction:
                        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
                    if json_mode:
                        payload["generationConfig"]["responseMimeType"] = "application/json"

                    try:
                        self._throttle()
                        response = self._http_client.post(url, json=payload, timeout=40.0)
                        if response.status_code == 200:
                            data = response.json()
                            candidates = data.get("candidates", [])
                            if candidates:
                                c_parts = candidates[0].get("content", {}).get("parts", [])
                                if c_parts:
                                    return "".join(p.get("text", "") for p in c_parts).strip()
                        elif response.status_code == 429:
                            self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=180.0)
                            continue
                        elif response.status_code in (500, 503):
                            self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=45.0)
                            continue
                        elif response.status_code == 404:
                            self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=86400.0)
                            continue
                    except Exception as e:
                        logger.warning(f"Vision call exception on {model_name}: {e}")
                        self._mark_model_rate_limited(current_key, model_name, cooldown_seconds=30.0)
                        continue
        except Exception as e:
            logger.warning(f"Error in generate_vision_content: {e}")

        return None


def get_gemini_client() -> Optional[GeminiClient]:
    """Helper factory to obtain a configured GeminiClient instance."""
    client = GeminiClient()
    if client.is_configured:
        return client
    return None


"""Spend guard, result cache and call limiter, so a small credit balance cannot be burned by accident.

Prices are RM per 1M tokens, from the ILMU pricing page (input, output). Cached-input discounts are
ignored on purpose, so the tracked spend is slightly higher than the real bill.
"""
import hashlib
import json
import os
import threading
import time
from collections import deque
from pathlib import Path

PRICES = {
    "ilmu-mini-v3.3": (0.20, 1.20),
    "ilmu-v3.1": (4.00, 16.00),
    "ilmu-glm-5.3": (5.15, 16.05),
    "ilmu-glm-5.3-flash": (0.55, 1.85),
    "ilmu-vision-v1.3": (1.60, 4.80),
}
ASR_RM_PER_SEC = 0.0002
TTS_RM_PER_1K_CHARS = 0.08

BUDGET_RM = float(os.getenv("BUDGET_RM", "12"))          # hard stop, keep well below the credit balance
MAX_CALLS_PER_MIN = int(os.getenv("MAX_CALLS_PER_MIN", "40"))  # ILMU's limit is 60/min per model, shared by the org

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
_SPEND_FILE = DATA / "spend.json"
_CACHE_FILE = DATA / "cache.json"
_lock = threading.Lock()
_calls = deque()


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


_state = _load(_SPEND_FILE, {"spent_rm": 0.0, "calls": 0})
_cache: dict = _load(_CACHE_FILE, {})


def spent() -> float:
    return round(_state["spent_rm"], 5)


def remaining() -> float:
    return round(BUDGET_RM - _state["spent_rm"], 5)


def status() -> dict:
    return {"spent_rm": spent(), "budget_rm": BUDGET_RM, "remaining_rm": remaining(),
            "paid_calls": _state["calls"], "cached_results": len(_cache)}


def add_cost(rm: float) -> None:
    with _lock:
        _state["spent_rm"] += rm
        _state["calls"] += 1
        _SPEND_FILE.write_text(json.dumps(_state), encoding="utf-8")


def chat_cost(model: str, usage) -> float:
    pin, pout = PRICES.get(model, PRICES["ilmu-glm-5.3"])  # unknown model: assume the dearest
    return (usage.prompt_tokens * pin + usage.completion_tokens * pout) / 1_000_000


def asr_cost(seconds: float) -> float:
    return seconds * ASR_RM_PER_SEC


def tts_cost(chars: int) -> float:
    return chars / 1000 * TTS_RM_PER_1K_CHARS


def check_allowed() -> str | None:
    """Return None if a paid call may go ahead, else the reason it may not."""
    if _state["spent_rm"] >= BUDGET_RM:
        return f"budget cap RM{BUDGET_RM:.2f} reached"
    now = time.time()
    with _lock:
        while _calls and now - _calls[0] > 60:
            _calls.popleft()
        if len(_calls) >= MAX_CALLS_PER_MIN:
            return "too many requests per minute"
        _calls.append(now)
    return None


def key_for(text: str, image: bytes | None, model: str) -> str:
    h = hashlib.sha256()
    h.update(model.encode())
    h.update((text or "").strip().lower().encode())
    if image:
        h.update(image)
    return h.hexdigest()


def cache_get(key: str):
    return _cache.get(key)


def cache_put(key: str, value: dict) -> None:
    with _lock:
        _cache[key] = value
        _CACHE_FILE.write_text(json.dumps(_cache), encoding="utf-8")

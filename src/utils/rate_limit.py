"""
Persistent JSON-backed sliding-window rate limiter & proxy-aware IP helper.
Survives Uvicorn worker reloads without altering database schema.
"""

import json
import threading
import time
from pathlib import Path
from typing import Dict, List
from fastapi import Request

from src.config import DATA_DIR

_LOCK = threading.Lock()
_DEFAULT_STORE = DATA_DIR / "rate_limits.json"


def get_client_ip(request: Request) -> str:
    """Extracts the true client IP behind Nginx/reverse proxies safely."""
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        first_ip = xff.split(",")[0].strip()
        if first_ip:
            return first_ip
    xri = request.headers.get("x-real-ip", "").strip()
    if xri:
        return xri
    return request.client.host if request.client else "unknown"


class PersistentRateLimiter:
    def __init__(self, store_path: Path = _DEFAULT_STORE):
        self.store_path = store_path

    def _load(self) -> Dict[str, List[float]]:
        if not self.store_path.exists():
            return {}
        try:
            with open(self.store_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self, data: Dict[str, List[float]]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.store_path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        tmp_path.replace(self.store_path)

    def check_cooldown(self, key: str, cooldown_seconds: int) -> int:
        """Returns remaining cooldown seconds (>0 if blocked), or 0 if allowed."""
        now = time.time()
        with _LOCK:
            data = self._load()
            history = data.get(key, [])
            if not history:
                return 0
            elapsed = now - history[-1]
            if elapsed < cooldown_seconds:
                return max(1, int(cooldown_seconds - elapsed))
            return 0

    def is_rate_limited(self, key: str, max_hits: int, window_seconds: int) -> bool:
        now = time.time()
        cutoff = now - window_seconds
        with _LOCK:
            data = self._load()
            history = [t for t in data.get(key, []) if t > cutoff]
            data[key] = history
            self._save(data)
            return len(history) >= max_hits

    def record_hit(self, key: str, max_keep_seconds: int = 3600) -> None:
        now = time.time()
        cutoff = now - max_keep_seconds
        with _LOCK:
            data = self._load()
            # Prune stale keys opportunistically
            cleaned: Dict[str, List[float]] = {}
            for k, ts_list in data.items():
                kept = [t for t in ts_list if t > cutoff]
                if kept:
                    cleaned[k] = kept
            cleaned.setdefault(key, []).append(now)
            self._save(cleaned)

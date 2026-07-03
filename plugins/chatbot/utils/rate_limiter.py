import time
from typing import Dict

from ..config import plugin_config


class RateLimiter:
    """
    用户级冷却限流。
    冷却时长从 plugin_config.rate_limit_cooldown 读取，支持热更新。
    """

    def __init__(self):
        self._usage: Dict[str, float] = {}

    def _cooldown(self) -> int:
        try:
            return int(plugin_config.rate_limit_cooldown)
        except Exception:
            return 60

    def check(self, user_id: str) -> bool:
        """若用户可执行（已过冷却）则记录并返回 True，否则返回 False。"""
        now = time.time()
        cooldown = self._cooldown()
        # 顺带清理过期记录（超过 2 倍冷却的视为陈旧）
        expired = [k for k, v in self._usage.items() if now - v > cooldown * 2]
        for k in expired:
            del self._usage[k]
        if now - self._usage.get(user_id, 0) < cooldown:
            return False
        self._usage[user_id] = now
        return True

    def remaining(self, user_id: str) -> int:
        """返回剩余冷却秒数。"""
        last = self._usage.get(user_id, 0)
        return max(0, int(self._cooldown() - (time.time() - last)))


# 全局单例
rate_limiter = RateLimiter()

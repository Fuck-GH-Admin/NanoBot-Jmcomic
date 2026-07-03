"""网络检测：启动时检测一次连通性，下载失败时降级到代理。

策略：
- Bot 启动时检测直连/代理连通性，设置初始模式（直连或代理）。
- 下载失败时调用 fallback_to_proxy() 切换到代理重试。
- 不再每次下载都 ping（避免浪费）。
"""
import threading
from pathlib import Path
from typing import Optional

import requests
import yaml
from nonebot.log import logger

from ...config import plugin_config
from ...consts import NETWORK_TEST_TIMEOUT, NETWORK_TEST_URLS


class NetworkChecker:
    """网络连通性检测与代理切换。

    线程安全：mode 切换加锁，避免并发下载同时改 option.yml。
    """

    # 当前网络模式："" 未检测 / "direct" 直连 / "proxy" 代理 / "unknown" 不可用
    _mode: str = ""
    _lock = threading.Lock()

    @classmethod
    def mode(cls) -> str:
        """返回当前网络模式。"""
        with cls._lock:
            return cls._mode

    @classmethod
    def check_on_startup(cls) -> str:
        """启动时检测一次网络，设置初始模式并写入 option.yml。

        返回检测消息（用于日志/进度提示）。
        """
        option_path = Path(plugin_config.jm_option_path)
        if not plugin_config.network_check_on_startup:
            cls._set_mode("direct", option_path)
            return "🌐 网络：跳过检测（默认直连）"

        # 先试直连
        if cls._test_direct():
            cls._set_mode("direct", option_path)
            return "🌐 网络：直连模式"
        # 直连失败，试代理
        proxy = plugin_config.proxy_url
        if cls._test_proxy(proxy):
            cls._set_mode("proxy", option_path, proxy)
            return f"🌐 网络：代理模式 ({proxy})"
        # 都失败
        cls._set_mode("unknown", option_path)
        return "🌐 网络：不可用，下载可能失败"

    @classmethod
    def fallback_to_proxy(cls) -> bool:
        """下载失败后降级到代理。仅在当前不是代理模式时尝试。

        返回是否成功切换到代理。
        """
        option_path = Path(plugin_config.jm_option_path)
        with cls._lock:
            if cls._mode == "proxy":
                return False  # 已经是代理模式，无需切换
        proxy = plugin_config.proxy_url
        if cls._test_proxy(proxy):
            cls._set_mode("proxy", option_path, proxy)
            logger.warning(f"[Network] 降级到代理: {proxy}")
            return True
        return False

    # ---------------- 内部 ----------------

    @staticmethod
    def _test_direct() -> bool:
        """测试裸连通性。"""
        headers = {"User-Agent": "Mozilla/5.0 JMBot"}
        for url in NETWORK_TEST_URLS:
            try:
                resp = requests.get(url, timeout=NETWORK_TEST_TIMEOUT, headers=headers)
                if resp.status_code == 200:
                    logger.info(f"[Network] 直连成功: {url}")
                    return True
            except Exception:
                continue
        logger.warning("[Network] 直连失败")
        return False

    @staticmethod
    def _test_proxy(proxy: str) -> bool:
        """测试代理连通性。"""
        headers = {"User-Agent": "Mozilla/5.0 JMBot"}
        proxies = {"http": proxy, "https": proxy}
        for url in NETWORK_TEST_URLS:
            try:
                resp = requests.get(
                    url, timeout=NETWORK_TEST_TIMEOUT, headers=headers, proxies=proxies
                )
                if resp.status_code == 200:
                    logger.info(f"[Network] 代理成功: {proxy} via {url}")
                    return True
            except Exception:
                continue
        logger.warning(f"[Network] 代理失败: {proxy}")
        return False

    @classmethod
    def _set_mode(
        cls, mode: str, option_path: Path, proxy: Optional[str] = None
    ) -> None:
        """设置当前模式并同步更新 option.yml 的代理配置。"""
        with cls._lock:
            cls._mode = mode
        cls._update_option_proxy(option_path, enable_proxy=(mode == "proxy"), proxy=proxy)

    @staticmethod
    def _update_option_proxy(
        option_path: Path, enable_proxy: bool, proxy: Optional[str] = None
    ) -> None:
        """更新 option.yml 中的代理配置。"""
        if not option_path.exists():
            logger.warning(f"[Network] option.yml 不存在: {option_path}")
            return
        try:
            with open(option_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f) or {}
            config.setdefault("client", {}).setdefault("postman", {}).setdefault(
                "meta_data", {}
            )
            meta = config["client"]["postman"]["meta_data"]
            if enable_proxy and proxy:
                meta["proxies"] = {"http": proxy, "https": proxy}
            elif "proxies" in meta:
                del meta["proxies"]
            with open(option_path, "w", encoding="utf-8") as f:
                yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
        except Exception:
            logger.exception("[Network] 更新 option.yml 失败")

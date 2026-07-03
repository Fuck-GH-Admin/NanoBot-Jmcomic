"""配置管理：YAML 加载 + watchdog 热更新。

业务配置统一从 config_bot_base.yaml 读取；.env 仅给 NoneBot 自身用
（DRIVER/HOST/PORT/SUPERUSERS 等），业务权限以 yaml 为准。
"""
import threading
import time
from pathlib import Path
from typing import Any, Callable, Set

import yaml
from pydantic import ConfigDict
from pydantic_settings import BaseSettings
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

# 配置文件路径（相对工作目录，可被环境变量覆盖用于测试）
CONFIG_FILE = Path("config_bot_base.yaml")


class Config(BaseSettings):
    """配置模型定义（全部从 YAML 读取，无 env 依赖）。"""

    model_config = ConfigDict(extra="ignore")

    # ---------- JM 路径（相对路径默认，部署到任何机器都能跑） ----------
    jm_download_dir: str = "data/jm_temp"
    jm_option_path: str = "option.yml"
    books_folder: str = "data/books"

    # ---------- 加密 ----------
    encrypt_password: str = "114514"

    # ---------- 限流：用户冷却秒数 ----------
    rate_limit_cooldown: int = 60

    # ---------- REST API 鉴权 token（为空则禁用 /api/* 端点） ----------
    api_token: str = ""

    # ---------- 权限：超管 + 群白名单 + 群黑名单 + 用户黑名单 ----------
    superusers: Set[str] = set()
    group_whitelist: Set[str] = set()       # 空 = 放行所有群
    group_blacklist: Set[str] = set()       # 永远拒绝
    user_blacklist: Set[str] = set()        # 永远拒绝（无论私聊群聊）

    # ---------- 网络 ----------
    # 代理地址（启动检测失败时自动启用）
    proxy_url: str = "http://127.0.0.1:7890"
    # 启动时是否自动检测网络连通性
    network_check_on_startup: bool = True

    # ---------- 搜索 ----------
    search_max_results: int = 10
    # 搜索结果模糊匹配评分阈值（0-100，越高越严格）
    search_fuzzy_threshold: int = 30


class ConfigManager:
    """负责从 YAML 加载配置、热更新、提供统一的属性访问。

    通过 __getattr__ 代理内部 Config 对象的属性访问；
    内部字段以下划线开头以避免与配置项冲突。
    """

    # 所有内部字段必须以下划线开头，__setattr__ 据此分流
    _INTERNAL_FIELDS = frozenset(
        {"_config", "_lock", "_observer", "_callbacks"}
    )

    def __init__(self) -> None:
        # 注意：先通过 object.__setattr__ 设置内部字段，避免触发 __setattr__ 分流
        object.__setattr__(self, "_config", Config())
        object.__setattr__(self, "_lock", threading.Lock())
        object.__setattr__(self, "_observer", None)
        object.__setattr__(self, "_callbacks", [])
        self.load_config()
        self._start_watcher()

    def load_config(self) -> None:
        """读取 config_bot_base.yaml 并更新内部 Config 对象。"""
        if not CONFIG_FILE.exists():
            self._generate_default_yaml()
            return

        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        with self._lock:
            for key, value in data.items():
                if key not in Config.model_fields:
                    continue
                target_type = Config.model_fields[key].annotation
                try:
                    value = self._coerce(value, target_type)
                except (ValueError, TypeError):
                    continue  # 类型转换失败则跳过该字段
                setattr(self._config, key, value)

        for cb in list(self._callbacks):
            try:
                cb()
            except Exception:
                pass  # 回调失败不应影响配置加载

    @staticmethod
    def _coerce(value: Any, target_type: Any) -> Any:
        """YAML 读取的值按目标类型做容错转换。"""
        if target_type is Set[str]:
            if isinstance(value, list):
                return set(str(v) for v in value)
            if isinstance(value, str):
                return set(s.strip() for s in value.split(",") if s.strip())
            return set()
        if target_type is bool:
            return bool(value)
        if target_type is int:
            return int(value)
        if target_type is float:
            return float(value)
        return value  # 字符串等保持原样

    def on_change(self, callback: Callable[[], None]) -> Callable[[], None]:
        """注册配置变更回调，返回取消注册的函数。"""
        self._callbacks.append(callback)

        def _unregister() -> None:
            try:
                self._callbacks.remove(callback)
            except ValueError:
                pass

        return _unregister

    def _generate_default_yaml(self) -> None:
        """配置文件不存在时生成初始模板。"""
        default = {
            "jm_download_dir": "data/jm_temp",
            "jm_option_path": "option.yml",
            "books_folder": "data/books",
            "encrypt_password": "114514",
            "rate_limit_cooldown": 60,
            "api_token": "",
            "superusers": [],
            "group_whitelist": [],
            "group_blacklist": [],
            "user_blacklist": [],
            "proxy_url": "http://127.0.0.1:7890",
            "network_check_on_startup": True,
            "search_max_results": 10,
            "search_fuzzy_threshold": 30,
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.dump(default, f, allow_unicode=True, default_flow_style=False)
        # 生成后再次加载（走正常流程，触发回调）
        self.load_config()

    def _start_watcher(self) -> None:
        """监控配置文件变化，自动热更新。"""

        class Handler(FileSystemEventHandler):
            def __init__(self, manager: "ConfigManager") -> None:
                self.manager = manager

            def on_modified(self, event) -> None:
                if event.src_path.endswith(CONFIG_FILE.name):
                    time.sleep(0.5)  # 避免写入未完成就读取
                    self.manager.load_config()

        observer = Observer()
        observer.schedule(
            Handler(self), path=str(CONFIG_FILE.parent.absolute()), recursive=False
        )
        observer.daemon = True
        observer.start()
        object.__setattr__(self, "_observer", observer)

    # ---------- 代理内部 Config 的属性访问 ----------

    def __getattr__(self, name: str) -> Any:
        # 仅在常规属性查找失败时触发；内部字段已在 __init__ 中设置
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._config, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in self._INTERNAL_FIELDS or name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._config, name, value)


# 全局配置实例
plugin_config = ConfigManager()

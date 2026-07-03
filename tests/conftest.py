"""测试环境初始化。

关键设计：
- 独立临时工作目录，写入测试用 config_bot_base.yaml 与 option.yml
- 测试前重置所有单例状态（JmOptionCache / NetworkChecker / rate_limiter）
- 提供 mock_bot / clean_books_dir / reset_singletons 等夹具
"""
import os
import sys
import shutil
import tempfile
import atexit
import yaml
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import nonebot

os.environ.setdefault("NONEBOT_LOG_LEVEL", "ERROR")

# ---------------------------------------------------------------------------
# 1. 构建独立临时工作目录，写入测试用 config_bot_base.yaml 与 option.yml
# ---------------------------------------------------------------------------
_TEST_TMP_DIR = tempfile.mkdtemp(prefix="jmbot_test_")
_TEST_TMP_PATH = Path(_TEST_TMP_DIR)


def _write_test_configs():
    config = {
        "jm_download_dir": str(_TEST_TMP_PATH / "data" / "jm_temp"),
        "jm_option_path": str(_TEST_TMP_PATH / "option.yml"),
        "books_folder": str(_TEST_TMP_PATH / "books"),
        "encrypt_password": "114514",
        "rate_limit_cooldown": 60,
        "api_token": "test-secret-token",
        "superusers": ["123456", "789012"],
        "group_whitelist": [],
        "group_blacklist": [],
        "user_blacklist": [],
        "proxy_url": "http://127.0.0.1:7890",
        "network_check_on_startup": False,
        "search_max_results": 10,
        "search_fuzzy_threshold": 0,  # 测试中不过滤
    }
    with open(_TEST_TMP_PATH / "config_bot_base.yaml", "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True)

    option_config = {
        "client": {
            "postman": {
                "meta_data": {
                    "proxies": {
                        "http": "http://127.0.0.1:7890",
                        "https": "http://127.0.0.1:7890",
                    }
                }
            },
            "impl": "html",
            "retry_times": 3,
        },
        "dir_rule": {
            "base_dir": str(_TEST_TMP_PATH / "downloads"),
            "rule": "Bd_Aid",
        },
        "download": {
            "image": {"suffix": ".jpg", "quality": 100},
            "threading": {"image": 10, "photo": 3},
        },
    }
    with open(_TEST_TMP_PATH / "option.yml", "w", encoding="utf-8") as f:
        yaml.dump(option_config, f, allow_unicode=True)

    for d in ("data/jm_temp", "books", "downloads"):
        (_TEST_TMP_PATH / d).mkdir(parents=True, exist_ok=True)


_write_test_configs()

# ---------------------------------------------------------------------------
# 2. 切到临时目录并把项目根加入 sys.path
# ---------------------------------------------------------------------------
_OLD_CWD = os.getcwd()
os.chdir(_TEST_TMP_DIR)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

with open(_TEST_TMP_PATH / ".env", "w", encoding="utf-8") as f:
    f.write("DRIVER=~fastapi\nHOST=127.0.0.1\nPORT=18080\n")

nonebot.init()


def _cleanup():
    os.chdir(_OLD_CWD)
    try:
        shutil.rmtree(_TEST_TMP_DIR, ignore_errors=True)
    except Exception:
        pass


atexit.register(_cleanup)


# ---------------------------------------------------------------------------
# 3. 共享夹具
# ---------------------------------------------------------------------------
@pytest.fixture
def mock_bot():
    """模拟 OneBot Bot 实例。"""
    bot = MagicMock()
    bot.send_group_msg = AsyncMock()
    bot.send_private_msg = AsyncMock()
    bot.call_api = AsyncMock(return_value=None)
    return bot


@pytest.fixture
def clean_books_dir():
    """每个测试用例独立的 books 目录，避免相互污染。"""
    from plugins.chatbot.config import plugin_config

    books_dir = Path(plugin_config.books_folder)
    if books_dir.exists():
        for p in books_dir.iterdir():
            if p.is_file():
                p.unlink()
    yield books_dir
    if books_dir.exists():
        for p in books_dir.iterdir():
            if p.is_file():
                p.unlink()


@pytest.fixture(autouse=True)
def reset_singletons():
    """每个测试前重置单例状态，避免跨用例污染。"""
    # JmOptionCache 类变量重置
    from plugins.chatbot.services.jm.downloader import JmOptionCache
    JmOptionCache.invalidate()

    # NetworkChecker 类变量重置
    from plugins.chatbot.services.jm.network import NetworkChecker
    NetworkChecker._mode = ""

    # rate_limiter 重置
    from plugins.chatbot.utils.rate_limiter import rate_limiter
    rate_limiter._usage.clear()

    yield

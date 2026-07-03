import os
import yaml
import tempfile
from pathlib import Path

from plugins.chatbot.config import Config, ConfigManager


class TestConfigModel:
    def test_default_values(self):
        cfg = Config()
        assert cfg.jm_download_dir == "data/jm_temp"
        assert cfg.books_folder == "data/books"
        assert cfg.rate_limit_cooldown == 60
        assert cfg.api_token == ""
        assert isinstance(cfg.superusers, set)
        assert isinstance(cfg.group_whitelist, set)
        assert isinstance(cfg.group_blacklist, set)
        assert isinstance(cfg.user_blacklist, set)

    def test_set_values(self):
        cfg = Config(jm_download_dir="/tmp/test", superusers={"123"})
        assert cfg.jm_download_dir == "/tmp/test"
        assert cfg.superusers == {"123"}

    def test_new_network_fields(self):
        cfg = Config()
        assert cfg.proxy_url == "http://127.0.0.1:7890"
        assert cfg.network_check_on_startup is True

    def test_new_search_fields(self):
        cfg = Config()
        assert cfg.search_max_results == 10
        assert cfg.search_fuzzy_threshold == 30


class TestConfigManager:
    def setup_method(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cfg_test_"))
        (self.tmp / "data").mkdir(exist_ok=True)
        self.old_cwd = os.getcwd()

    def teardown_method(self):
        os.chdir(self.old_cwd)

    def _write_config(self, data: dict):
        with open(self.tmp / "config_bot_base.yaml", "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True)

    def test_loads_yaml(self):
        self._write_config({
            "jm_download_dir": "data/custom",
            "superusers": ["111", "222"],
            "api_token": "abc",
        })
        os.chdir(self.tmp)
        mgr = ConfigManager()
        assert mgr.jm_download_dir == "data/custom"
        assert mgr.superusers == {"111", "222"}
        assert mgr.api_token == "abc"

    def test_handles_missing_file(self):
        os.chdir(self.tmp)
        mgr = ConfigManager()
        # 缺失文件时应生成默认 yaml 并加载
        assert mgr.books_folder == "data/books"

    def test_type_coercion_list_to_set(self):
        self._write_config({"superusers": ["a", "b", "a"]})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        assert mgr.superusers == {"a", "b"}

    def test_type_coercion_str_to_set(self):
        self._write_config({"superusers": "a, b, c"})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        assert mgr.superusers == {"a", "b", "c"}

    def test_type_coercion_int(self):
        self._write_config({"rate_limit_cooldown": "30"})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        assert mgr.rate_limit_cooldown == 30

    def test_ignores_unknown_fields(self):
        self._write_config({"unknown_field": "value", "jm_download_dir": "/tmp/test"})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        assert mgr.jm_download_dir == "/tmp/test"
        assert not hasattr(mgr, "unknown_field")

    def test_setattr_works(self):
        self._write_config({"jm_download_dir": "original"})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        mgr.jm_download_dir = "changed"
        assert mgr.jm_download_dir == "changed"

    def test_generates_default_yaml(self):
        os.chdir(self.tmp)
        config_path = self.tmp / "config_bot_base.yaml"
        assert not config_path.exists()
        ConfigManager()
        assert config_path.exists()
        with open(config_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        # 新增字段也应出现在默认 yaml 中
        assert "jm_download_dir" in data
        assert "api_token" in data
        assert "rate_limit_cooldown" in data
        assert "group_blacklist" in data
        assert "user_blacklist" in data
        assert "proxy_url" in data

    def test_reload_after_modify(self):
        self._write_config({"jm_download_dir": "v1"})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        assert mgr.jm_download_dir == "v1"
        self._write_config({"jm_download_dir": "v2"})
        mgr.load_config()
        assert mgr.jm_download_dir == "v2"

    def test_on_change_callback_fires_on_reload(self):
        """配置热更新回调应在 load_config 时被调用。"""
        self._write_config({"jm_download_dir": "v1"})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        calls = []
        mgr.on_change(lambda: calls.append(mgr.jm_download_dir))
        self._write_config({"jm_download_dir": "v2"})
        mgr.load_config()
        assert "v2" in calls

    def test_on_change_returns_unregister(self):
        """on_change 返回的函数应能取消注册。"""
        self._write_config({"jm_download_dir": "v1"})
        os.chdir(self.tmp)
        mgr = ConfigManager()
        calls = []
        unregister = mgr.on_change(lambda: calls.append(1))
        unregister()
        self._write_config({"jm_download_dir": "v2"})
        mgr.load_config()
        assert calls == []  # 已取消注册，不应被调用

    def test_loads_new_blacklist_fields(self):
        self._write_config({
            "group_blacklist": ["bad_group"],
            "user_blacklist": ["bad_user"],
        })
        os.chdir(self.tmp)
        mgr = ConfigManager()
        assert mgr.group_blacklist == {"bad_group"}
        assert mgr.user_blacklist == {"bad_user"}

    def test_internal_field_does_not_leak_to_config(self):
        """新增内部字段不应泄漏到 Config 模型上。"""
        os.chdir(self.tmp)
        mgr = ConfigManager()
        # 设置一个下划线开头的字段，应走内部存储
        mgr._new_internal = "test"
        assert not hasattr(mgr._config, "_new_internal")

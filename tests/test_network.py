"""测试 NetworkChecker：启动检测 + 失败降级。"""
from pathlib import Path
from unittest.mock import patch, MagicMock

import yaml

from plugins.chatbot.services.jm.network import NetworkChecker


class TestNetworkChecker:
    def teardown_method(self):
        NetworkChecker._mode = ""

    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_direct", return_value=True)
    def test_check_on_startup_direct(self, mock_test):
        """直连可用时设置 direct 模式。"""
        with patch(
            "plugins.chatbot.services.jm.network.NetworkChecker._update_option_proxy"
        ) as mock_update:
            msg = NetworkChecker.check_on_startup()
            assert "直连" in msg
            assert NetworkChecker.mode() == "direct"
            mock_update.assert_called_once()

    @patch("plugins.chatbot.services.jm.network.plugin_config")
    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_direct", return_value=False)
    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_proxy", return_value=True)
    def test_check_on_startup_fallback_to_proxy(self, mock_proxy, mock_direct, mock_cfg):
        """直连失败时代理可用时设置 proxy 模式。"""
        mock_cfg.network_check_on_startup = True
        mock_cfg.jm_option_path = "option.yml"
        mock_cfg.proxy_url = "http://127.0.0.1:7890"
        with patch(
            "plugins.chatbot.services.jm.network.NetworkChecker._update_option_proxy"
        ):
            msg = NetworkChecker.check_on_startup()
            assert "代理" in msg
            assert NetworkChecker.mode() == "proxy"

    @patch("plugins.chatbot.services.jm.network.plugin_config")
    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_direct", return_value=False)
    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_proxy", return_value=False)
    def test_check_on_startup_all_fail(self, mock_proxy, mock_direct, mock_cfg):
        """直连和代理都失败时设置 unknown 模式。"""
        mock_cfg.network_check_on_startup = True
        mock_cfg.jm_option_path = "option.yml"
        mock_cfg.proxy_url = "http://127.0.0.1:7890"
        with patch(
            "plugins.chatbot.services.jm.network.NetworkChecker._update_option_proxy"
        ):
            msg = NetworkChecker.check_on_startup()
            assert "不可用" in msg
            assert NetworkChecker.mode() == "unknown"

    def test_skip_when_disabled(self):
        """network_check_on_startup=False 时跳过检测，默认直连。"""
        with patch(
            "plugins.chatbot.config.plugin_config"
        ) as mock_cfg, patch(
            "plugins.chatbot.services.jm.network.NetworkChecker._update_option_proxy"
        ) as mock_update:
            mock_cfg.network_check_on_startup = False
            mock_cfg.jm_option_path = "option.yml"
            msg = NetworkChecker.check_on_startup()
            assert "跳过检测" in msg
            assert NetworkChecker.mode() == "direct"

    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_proxy", return_value=True)
    def test_fallback_to_proxy_when_not_already_proxy(self, mock_proxy):
        """当前非代理模式时降级到代理。"""
        NetworkChecker._mode = "direct"
        with patch(
            "plugins.chatbot.services.jm.network.NetworkChecker._update_option_proxy"
        ):
            result = NetworkChecker.fallback_to_proxy()
            assert result is True
            assert NetworkChecker.mode() == "proxy"

    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_proxy", return_value=True)
    def test_fallback_returns_false_when_already_proxy(self, mock_proxy):
        """当前已是代理模式时不再降级。"""
        NetworkChecker._mode = "proxy"
        result = NetworkChecker.fallback_to_proxy()
        assert result is False

    @patch("plugins.chatbot.services.jm.network.NetworkChecker._test_proxy", return_value=False)
    def test_fallback_returns_false_when_proxy_unavailable(self, mock_proxy):
        """代理不可用时降级失败。"""
        NetworkChecker._mode = "direct"
        result = NetworkChecker.fallback_to_proxy()
        assert result is False


class TestUpdateOptionProxy:
    def test_enables_proxy_in_option_yml(self, tmp_path):
        """启用代理时应写入 option.yml 的 proxies 字段。"""
        option_path = tmp_path / "option.yml"
        with open(option_path, "w", encoding="utf-8") as f:
            yaml.dump({"client": {"postman": {"meta_data": {}}}}, f)

        NetworkChecker._update_option_proxy(option_path, enable_proxy=True, proxy="http://127.0.0.1:7890")

        with open(option_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert "proxies" in data["client"]["postman"]["meta_data"]
        assert data["client"]["postman"]["meta_data"]["proxies"]["http"] == "http://127.0.0.1:7890"

    def test_disables_proxy_in_option_yml(self, tmp_path):
        """禁用代理时应移除 option.yml 的 proxies 字段。"""
        option_path = tmp_path / "option.yml"
        with open(option_path, "w", encoding="utf-8") as f:
            yaml.dump(
                {"client": {"postman": {"meta_data": {"proxies": {"http": "x"}}}}}, f
            )

        NetworkChecker._update_option_proxy(option_path, enable_proxy=False)

        with open(option_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert "proxies" not in data["client"]["postman"]["meta_data"]

    def test_handles_missing_option_file(self, tmp_path):
        """option.yml 不存在时不应抛出。"""
        NetworkChecker._update_option_proxy(
            tmp_path / "nonexistent.yml", enable_proxy=True, proxy="http://x"
        )
        # 不抛出即通过

    def test_creates_nested_structure(self, tmp_path):
        """option.yml 缺少嵌套结构时应自动创建。"""
        option_path = tmp_path / "option.yml"
        with open(option_path, "w", encoding="utf-8") as f:
            yaml.dump({}, f)

        NetworkChecker._update_option_proxy(option_path, enable_proxy=True, proxy="http://x")

        with open(option_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert "client" in data
        assert "postman" in data["client"]
        assert "meta_data" in data["client"]["postman"]

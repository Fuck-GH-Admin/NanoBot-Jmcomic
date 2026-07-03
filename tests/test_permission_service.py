"""测试权限服务：超管 + 群白名单 + 群黑名单 + 用户黑名单。"""
from unittest.mock import patch

from plugins.chatbot.services.permission_service import PermissionService


class TestPermissionService:
    def _svc_with(
        self,
        superusers=None,
        group_whitelist=None,
        group_blacklist=None,
        user_blacklist=None,
    ):
        """构造一个指定配置的 PermissionService（通过 patch plugin_config）。"""
        svc = PermissionService()
        config_mock = type(
            "C",
            (),
            {
                "superusers": set(superusers or []),
                "group_whitelist": set(group_whitelist or []),
                "group_blacklist": set(group_blacklist or []),
                "user_blacklist": set(user_blacklist or []),
            },
        )()
        patcher = patch(
            "plugins.chatbot.services.permission_service.plugin_config",
            config_mock,
        )
        patcher.start()
        return svc, patcher

    def teardown_method(self):
        # 确保所有 patch 被清理
        patch.stopall()

    # ---------------- 超级用户 ----------------

    def test_superuser_always_allowed_private(self):
        svc, p = self._svc_with(superusers=["999"])
        assert svc.is_private_allowed("999") is True
        p.stop()

    def test_superuser_always_allowed_group(self):
        svc, p = self._svc_with(superusers=["999"])
        assert svc.is_group_allowed("any_group", "999") is True
        p.stop()

    def test_is_superuser(self):
        svc, p = self._svc_with(superusers=["999"])
        assert svc.is_superuser("999") is True
        assert svc.is_superuser("888") is False
        p.stop()

    # ---------------- 用户黑名单 ----------------

    def test_user_blacklist_denies_private(self):
        svc, p = self._svc_with(user_blacklist=["bad_user"])
        assert svc.is_private_allowed("bad_user") is False
        p.stop()

    def test_user_blacklist_denies_group(self):
        svc, p = self._svc_with(user_blacklist=["bad_user"])
        assert svc.is_group_allowed("any_group", "bad_user") is False
        p.stop()

    def test_normal_user_allowed_private(self):
        svc, p = self._svc_with()
        assert svc.is_private_allowed("normal_user") is True
        p.stop()

    # ---------------- 群白名单 ----------------

    def test_empty_group_whitelist_allows_all_groups(self):
        svc, p = self._svc_with(group_whitelist=[])
        assert svc.is_group_allowed("any_group", "user") is True
        p.stop()

    def test_non_empty_group_whitelist_filters(self):
        svc, p = self._svc_with(group_whitelist=["allowed_group"])
        assert svc.is_group_allowed("allowed_group", "user") is True
        assert svc.is_group_allowed("other_group", "user") is False
        p.stop()

    # ---------------- 群黑名单 ----------------

    def test_group_blacklist_denies_even_if_whitelist_allows(self):
        svc, p = self._svc_with(
            group_whitelist=["g1", "g2"], group_blacklist=["g2"]
        )
        assert svc.is_group_allowed("g1", "user") is True
        assert svc.is_group_allowed("g2", "user") is False  # 黑名单优先
        p.stop()

    def test_superuser_overrides_group_blacklist(self):
        svc, p = self._svc_with(
            superusers=["999"], group_blacklist=["blocked_group"]
        )
        assert svc.is_group_allowed("blocked_group", "999") is True
        p.stop()

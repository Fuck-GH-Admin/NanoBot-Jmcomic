"""权限服务：超管 + 群白名单 + 群黑名单 + 用户黑名单。

权限模型：
- 超级用户：超越所有限制，永远放行
- 用户黑名单：永远拒绝（无论私聊群聊）
- 群白名单：空 = 放行所有群；非空 = 只放行列表内群
- 群黑名单：永远拒绝该群

不维护用户白名单（按用户偏好：个人用户只维护黑名单）。
"""
from ..config import plugin_config


class PermissionService:
    """权限判断服务，统一从 config_bot_base.yaml 读取。"""

    def is_superuser(self, user_id: str) -> bool:
        return user_id in plugin_config.superusers

    def is_user_blacklisted(self, user_id: str) -> bool:
        return user_id in plugin_config.user_blacklist

    def is_group_blacklisted(self, group_id: str) -> bool:
        return group_id in plugin_config.group_blacklist

    def is_private_allowed(self, user_id: str) -> bool:
        """私聊权限：超管放行；用户黑名单拒绝；其他默认放行（不维护白名单）。"""
        if self.is_superuser(user_id):
            return True
        if self.is_user_blacklisted(user_id):
            return False
        return True

    def is_group_allowed(self, group_id: str, user_id: str) -> bool:
        """群聊权限：超管放行；群黑名单/用户黑名单拒绝；群白名单空则放行所有群。"""
        if self.is_superuser(user_id):
            return True
        if self.is_user_blacklisted(user_id):
            return False
        if self.is_group_blacklisted(group_id):
            return False
        wl = plugin_config.group_whitelist
        # 空白名单默认放行所有群
        if not wl:
            return True
        return group_id in wl

"""services 层入口：提供单例访问 + 配置热更新注册。

通过工厂函数 get_*() 访问单例，便于测试时替换实例。
"""
from ..config import plugin_config
from .book_service import BookService
from .permission_service import PermissionService
from .search_service import SearchService
from .send_service import SendService

# 模块级单例
_book_srv: BookService = BookService()
_perm_srv: PermissionService = PermissionService()
_search_srv: SearchService = SearchService()
_send_srv: SendService = SendService()

# 配置热更新时刷新 book_srv 持有的路径
# （search_srv/perm_srv/send_srv 每次调用时读 plugin_config，无需刷新）
plugin_config.on_change(_book_srv.refresh_paths)


def get_book_srv() -> BookService:
    return _book_srv


def get_perm_srv() -> PermissionService:
    return _perm_srv


def get_search_srv() -> SearchService:
    return _search_srv


def get_send_srv() -> SendService:
    return _send_srv


__all__ = [
    "BookService",
    "PermissionService",
    "SearchService",
    "SendService",
    "get_book_srv",
    "get_perm_srv",
    "get_search_srv",
    "get_send_srv",
]

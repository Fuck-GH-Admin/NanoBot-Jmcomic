"""JMBot 插件入口。

负责：插件元数据、启动清理临时目录、启动时网络检测、挂载 REST API、注册 matchers。
"""
import shutil
from pathlib import Path

from nonebot import get_driver
from nonebot.log import logger
from nonebot.plugin import PluginMetadata

from .config import Config, plugin_config

# 挂载 REST API（鉴权在 api.py 内部用 Bearer Token 实现）
from . import api

# 从 matchers 包中导入所有事件响应器，让 NoneBot 注册这些事件
from .matchers import group_chat, private_chat
from .services.jm.network import NetworkChecker

__plugin_meta__ = PluginMetadata(
    name="JMBot",
    description="禁漫下载 QQ 机器人：下载 / PDF 加密 / 系列本检测 / 搜索",
    usage=(
        "群聊：/jm <ID>  批量：/jm <ID1 ID2>  搜索：/jms <关键词>\n"
        "私聊：还支持 jm / 下载本子 / 禁漫 前缀\n"
        "彩蛋：发送「苦命鸳鸯」"
    ),
    config=Config,
)


driver = get_driver()


@driver.on_startup
async def on_startup():
    """Bot 启动时：清理临时目录 + 网络检测。"""
    # 1. 清空临时下载目录
    temp_dir = Path(plugin_config.jm_download_dir)
    if temp_dir.exists():
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
            logger.info(f"[Lifecycle] 已清理临时目录: {temp_dir}")
        except Exception:
            logger.exception("[Lifecycle] 清理临时目录失败")
    temp_dir.mkdir(parents=True, exist_ok=True)

    # 2. 网络连通性检测（启动时一次，设置直连/代理模式）
    net_msg = NetworkChecker.check_on_startup()
    logger.info(f"[Lifecycle] {net_msg}")

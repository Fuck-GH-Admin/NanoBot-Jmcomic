"""matchers 共享：帮助文本 + 指令解析函数。

不放业务编排（搜索/下载流程由各 matcher 直接调用 service）。
"""
import re
from typing import List, Optional

from ..config import plugin_config
from ..consts import (
    BITTER_LOVEBIRDS_KEYWORD,
    JM_TRIGGERS,
    SEARCH_TRIGGERS,
)


def help_text() -> str:
    """统一的帮助文本，触发词来自 consts 避免双份维护。"""
    triggers = " / ".join(JM_TRIGGERS)
    search_triggers = " / ".join(SEARCH_TRIGGERS)
    return (
        "📖 JM 下载帮助\n"
        f"  /jm <ID>          下载本子\n"
        f"  /jm <ID1 ID2>     批量下载\n"
        f"  {search_triggers} <关键词>  搜索本子（支持 作者:xxx / 标签:xxx）\n"
        f"  {BITTER_LOVEBIRDS_KEYWORD}           触发彩蛋\n"
        f"  私聊还支持：{triggers}\n"
        f"🔒 加密密码：{plugin_config.encrypt_password}"
    )


def parse_jm_ids(text: str) -> Optional[List[str]]:
    """从 /jm <IDs> 文本中提取数字 ID 列表。返回 None 表示未匹配。"""
    match = re.match(r"^/jm\s+(\d[\d\s]*)$", text, re.IGNORECASE)
    if not match:
        return None
    return re.findall(r"\d+", match.group(1)) or None


def parse_private_jm_ids(text: str) -> Optional[List[str]]:
    """私聊下载：支持多种前缀（来自 consts.JM_TRIGGERS）。"""
    prefix_alt = "|".join(re.escape(t) for t in JM_TRIGGERS)
    pattern = rf"^(?:{prefix_alt})\s*(\d[\d\s]*)"
    match = re.match(pattern, text, re.IGNORECASE)
    if not match:
        return None
    return re.findall(r"\d+", match.group(1)) or None


def parse_search_keyword(text: str) -> Optional[str]:
    """解析搜索指令前缀，返回关键词；未匹配返回 None。"""
    match = re.match(
        r"^(?:" + "|".join(SEARCH_TRIGGERS) + r")\s+(.+)$", text, re.IGNORECASE
    )
    if not match:
        return None
    return match.group(1).strip()


def is_help_command(text: str) -> bool:
    """是否为帮助指令。

    匹配：/jm 帮助 / jm help / 帮助 / help / ? 等（可选 jm 前缀）。
    """
    return bool(
        re.match(r"^(?:(?:/jm|jm)\s+)?(?:帮助|help|\?)\s*$", text, re.IGNORECASE)
    )


def is_group_help_command(text: str) -> bool:
    """群聊帮助指令（仅 /jm 帮助）。"""
    return bool(re.match(r"^/?jm\s*(?:帮助|help|\?)\s*$", text, re.IGNORECASE))


def is_bitter_lovebirds(text: str) -> bool:
    """是否触发苦命鸳鸯彩蛋。"""
    return BITTER_LOVEBIRDS_KEYWORD in text

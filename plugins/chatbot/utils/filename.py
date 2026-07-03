"""文件名安全生成：根据 TaskResult 生成可发送的文件名。

从原 send_helpers._build_send_name 拆出，便于独立测试和复用。
"""
import re

from ..consts import FILENAME_TITLE_LIMIT
from ..models import TaskResult
from .string_utils import StringUtils


def build_send_filename(result: TaskResult) -> str:
    """根据 TaskResult 生成安全的发送文件名。

    规则：
    1. 标题清洗 + 截断到 FILENAME_TITLE_LIMIT
    2. 去掉与 album_id 重复的前缀
    3. 仅保留字母数字中文日文和基本符号
    4. 最终格式：{album_id}_{safe_title}.pdf 或 {album_id}.pdf
    """
    safe_title = StringUtils.sanitize_filename(result.title) or result.album_id
    # 去掉与 album_id 重复的前缀（JM_xxx 这类回退标题）
    if safe_title == f"JM_{result.album_id}":
        safe_title = result.album_id
    if safe_title.startswith(f"{result.album_id}_"):
        safe_title = safe_title[len(result.album_id) + 1:]
    # 截断标题，避免文件名过长
    safe_title = safe_title[:FILENAME_TITLE_LIMIT]
    # 仅保留字母数字中文日文和基本符号
    safe_title = re.sub(
        r"[^\w\u4e00-\u9fff\u3040-\u309f\u30a0-\u30ff\[\]【】\(\)（）]",
        "",
        safe_title,
    )
    if not safe_title or safe_title == result.album_id:
        return f"{result.album_id}.pdf"
    return f"{result.album_id}_{safe_title}.pdf"

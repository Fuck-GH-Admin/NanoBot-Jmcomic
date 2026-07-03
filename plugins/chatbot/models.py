"""数据模型：任务结果、搜索结果、进度回调类型。"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, List, Optional


@dataclass
class TaskResult:
    """单个下载任务的处理结果。"""

    album_id: str
    title: str
    success: bool
    file_path: Optional[Path] = None
    series_ids: List[str] = field(default_factory=list)
    error_msg: str = ""
    cleanup_paths: List[Path] = field(default_factory=list)


@dataclass
class SearchResult:
    """单条搜索结果。"""

    id: str
    title: str
    author: str = ""
    # 模糊匹配评分（0-100，越高越相关），由 search_service 计算填充
    score: int = 0


# 进度回调类型：(消息文本) -> Awaitable[None]
ProgressCallback = Callable[[str], Awaitable[None]]

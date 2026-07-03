"""禁漫搜索服务：解析查询 -> 调用 jmcomic -> 评分排序 -> 格式化输出。

支持通用 / 作者 / 标签 三种搜索类型；
搜索结果按相关性评分排序（接入 StringUtils.relevance_score）。
"""
from pathlib import Path
from typing import List, Tuple

from nonebot.log import logger

from ..config import plugin_config
from ..models import SearchResult
from ..utils.string_utils import StringUtils
from .jm.downloader import JmOptionCache


class SearchService:
    """禁漫搜索服务。"""

    def search(self, keyword: str, search_type: str = "") -> List[SearchResult]:
        """执行搜索。

        search_type:
          - ""      通用搜索
          - "author" 按作者
          - "tag"    按标签
        返回按相关性评分排序的结果列表，最多 search_max_results 条。
        """
        if not keyword.strip():
            return []
        try:
            import jmcomic

            option = JmOptionCache.get_option(Path(plugin_config.jm_option_path))
            client = jmcomic.JmApiClient(option)

            if search_type == "author":
                raw = client.search_author(keyword)
            elif search_type == "tag":
                raw = client.search_tag(keyword)
            else:
                raw = client.search(keyword)

            results: List[SearchResult] = []
            for album in raw:
                title = getattr(album, "title", "") or ""
                author = getattr(album, "author", "") or ""
                # 评分：标题权重高，作者名也参与匹配（按作者搜索时）
                score = StringUtils.relevance_score(title, keyword)
                if search_type == "author":
                    score = max(score, StringUtils.relevance_score(author, keyword))
                results.append(
                    SearchResult(
                        id=str(album.album_id),
                        title=title,
                        author=author,
                        score=score,
                    )
                )

            # 按评分降序排序
            results.sort(key=lambda r: r.score, reverse=True)
            # 过滤掉评分过低的（仅在有关键词匹配时）
            threshold = plugin_config.search_fuzzy_threshold
            if threshold > 0:
                results = [r for r in results if r.score >= threshold]
            return results[: plugin_config.search_max_results]
        except Exception:
            logger.exception(f"[JmSearch] 搜索失败: {keyword} (type={search_type})")
            return []

    @staticmethod
    def parse_query(keyword: str) -> Tuple[str, str]:
        """解析用户输入。

        - "作者:xxx" -> ("author", "xxx")
        - "标签:xxx" -> ("tag", "xxx")
        - 其他       -> ("", 原文)
        """
        keyword = keyword.strip()
        for prefix, stype in (("作者:", "author"), ("标签:", "tag")):
            if keyword.startswith(prefix):
                return stype, keyword[len(prefix) :].strip()
        return "", keyword

    @staticmethod
    def format_results(keyword: str, results: List[SearchResult]) -> str:
        """格式化搜索结果为发送给用户的消息文本（列表 + 手动下载提示）。"""
        if not results:
            return f"❌ 未找到与 '{keyword}' 相关的本子"
        lines = [f"🔍 搜索 '{keyword}' 结果（共 {len(results)} 个）："]
        for i, r in enumerate(results, 1):
            author = f" / {r.author}" if r.author else ""
            lines.append(f"{i}. [{r.id}] {r.title}{author}")
        lines.append("")
        lines.append("发送 /jm <ID> 即可下载（如 /jm 350234）")
        return "\n".join(lines)

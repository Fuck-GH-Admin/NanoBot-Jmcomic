"""字符串处理工具：模糊匹配、编辑距离、文本清洗、文件名清洗。

fuzzy_match / levenshtein_distance / clean_text 被 search_service 用于
搜索结果评分排序；sanitize_filename 用于文件名清洗。
"""
import re
from typing import List


class StringUtils:
    """字符串处理工具类（静态方法集合）。"""

    # ---------------- 文本清洗 ----------------

    @staticmethod
    def clean_text(text: str) -> str:
        """清洗文本，仅保留中文、字母、数字和下划线。

        用于去除标点符号干扰，提高匹配准确率。
        """
        if not text:
            return ""
        return re.sub(r"[^\w\u4e00-\u9fff]", "", text)

    # ---------------- 编辑距离 ----------------

    @staticmethod
    def levenshtein_distance(s1: str, s2: str) -> int:
        """计算两个字符串的莱文斯坦编辑距离（DP 算法）。"""
        if len(s1) < len(s2):
            return StringUtils.levenshtein_distance(s2, s1)
        if len(s2) == 0:
            return len(s1)

        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        return previous_row[-1]

    # ---------------- 模糊匹配 ----------------

    @staticmethod
    def fuzzy_match(text: str, keyword: str, threshold: int = 2) -> bool:
        """模糊匹配判断。

        1. 如果 keyword 包含在 text 中，返回 True
        2. 如果清洗后的文本包含清洗后的 keyword，返回 True
        3. 如果编辑距离小于等于阈值，返回 True
        """
        if not text or not keyword:
            return False
        if keyword in text:
            return True
        clean_t = StringUtils.clean_text(text)
        clean_k = StringUtils.clean_text(keyword)
        if clean_k in clean_t:
            return True
        # 编辑距离匹配（仅当文本长度接近时才计算，优化性能）
        if abs(len(clean_t) - len(clean_k)) > threshold:
            return False
        return StringUtils.levenshtein_distance(clean_t, clean_k) <= threshold

    @staticmethod
    def relevance_score(text: str, keyword: str) -> int:
        """计算 text 与 keyword 的相关性评分（0-100，越高越相关）。

        评分规则：
        - 100：完全相等
        - 85-99：keyword 是 text 的子串（越靠前越高）
        - 50-84：清洗后子串匹配
        - 10-49：基于编辑距离的反比
        - 0：完全不相关
        """
        if not text or not keyword:
            return 0
        if text == keyword:
            return 100
        if keyword in text:
            # 越靠前评分越高
            pos = text.find(keyword)
            ratio = 1 - (pos / max(len(text), 1))
            return 85 + int(ratio * 14)
        clean_t = StringUtils.clean_text(text)
        clean_k = StringUtils.clean_text(keyword)
        if clean_t == clean_k:
            return 95
        if clean_k in clean_t:
            pos = clean_t.find(clean_k)
            ratio = 1 - (pos / max(len(clean_t), 1))
            return 70 + int(ratio * 14)
        # 编辑距离评分：距离越小分越高
        if abs(len(clean_t) - len(clean_k)) > len(clean_k):
            return 0
        distance = StringUtils.levenshtein_distance(clean_t, clean_k)
        max_len = max(len(clean_t), len(clean_k))
        if max_len == 0:
            return 0
        similarity = 1 - (distance / max_len)
        if similarity <= 0:
            return 0
        return int(similarity * 49)  # 1-49

    # ---------------- 文件名清洗 ----------------

    @staticmethod
    def sanitize_filename(name: str) -> str:
        """清洗文件名：移除 Windows/Linux 非法字符。"""
        return "".join(c for c in name if c not in '<>:"/\\|?*')

    # ---------------- 辅助 ----------------

    @staticmethod
    def topk_by_score(
        items: List[tuple], keyword: str, threshold: int = 0
    ) -> List[tuple]:
        """对 (text, payload) 列表按相关性评分排序并过滤。

        返回 [(text, payload, score), ...]，按 score 降序。
        空关键词不匹配任何项。
        """
        if not keyword:
            return []
        scored = []
        for text, payload in items:
            score = StringUtils.relevance_score(text, keyword)
            if score >= threshold:
                scored.append((text, payload, score))
        scored.sort(key=lambda x: x[2], reverse=True)
        return scored

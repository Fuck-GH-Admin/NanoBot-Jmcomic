from unittest.mock import MagicMock, patch

from plugins.chatbot.models import SearchResult


class TestParseQuery:
    def test_general(self):
        from plugins.chatbot.services.search_service import SearchService
        assert SearchService.parse_query("关键词") == ("", "关键词")

    def test_author(self):
        from plugins.chatbot.services.search_service import SearchService
        assert SearchService.parse_query("作者:某人") == ("author", "某人")

    def test_tag(self):
        from plugins.chatbot.services.search_service import SearchService
        assert SearchService.parse_query("标签:萝莉") == ("tag", "萝莉")

    def test_strips_whitespace(self):
        from plugins.chatbot.services.search_service import SearchService
        assert SearchService.parse_query("  作者:  某人  ") == ("author", "某人")


class TestFormatResults:
    def test_empty_results(self):
        from plugins.chatbot.services.search_service import SearchService
        msg = SearchService.format_results("xxx", [])
        assert "未找到" in msg

    def test_with_items(self):
        from plugins.chatbot.services.search_service import SearchService
        results = [
            SearchResult(id="1", title="T1", author="A1"),
            SearchResult(id="2", title="T2", author=""),
        ]
        msg = SearchService.format_results("xxx", results)
        assert "1" in msg and "T1" in msg and "A1" in msg
        assert "2" in msg and "T2" in msg
        assert "/jm <ID>" in msg

    def test_includes_count(self):
        from plugins.chatbot.services.search_service import SearchService
        results = [SearchResult(id=str(i), title=f"T{i}") for i in range(3)]
        msg = SearchService.format_results("xxx", results)
        assert "3" in msg


def _make_page(items):
    """构造模拟 JmSearchPage，其 iter_id_title_tag 返回 (id, title, tags) 列表。"""
    page = MagicMock()
    page.iter_id_title_tag.return_value = iter(items)
    return page


class TestSearchExecution:
    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option")
    def test_search_returns_results(self, mock_get_option):
        from plugins.chatbot.services.search_service import SearchService
        mock_client = MagicMock()
        mock_client.search_site.return_value = _make_page([
            ("123", "标题", ["标签1"]),
        ])
        mock_option = MagicMock()
        mock_option.new_jm_client.return_value = mock_client
        mock_get_option.return_value = mock_option

        svc = SearchService()
        results = svc.search("关键词")
        assert len(results) == 1
        assert results[0].id == "123"
        assert results[0].title == "标题"
        mock_client.search_site.assert_called_once_with("关键词")

    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option", side_effect=Exception("boom"))
    def test_search_returns_empty_on_exception(self, mock_get_option):
        from plugins.chatbot.services.search_service import SearchService
        svc = SearchService()
        results = svc.search("关键词")
        assert results == []

    def test_empty_keyword_returns_empty(self):
        from plugins.chatbot.services.search_service import SearchService
        svc = SearchService()
        assert svc.search("") == []
        assert svc.search("   ") == []

    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option")
    def test_search_results_sorted_by_score(self, mock_get_option):
        """评分高的应排在前面。"""
        from plugins.chatbot.services.search_service import SearchService
        mock_client = MagicMock()
        mock_client.search_site.return_value = _make_page([
            ("1", "完全不相关的标题xyz", []),
            ("2", "关键词", []),
        ])
        mock_option = MagicMock()
        mock_option.new_jm_client.return_value = mock_client
        mock_get_option.return_value = mock_option

        svc = SearchService()
        results = svc.search("关键词")
        # 完全匹配的应在第一位
        assert results[0].id == "2"
        assert results[0].score == 100

    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option")
    def test_search_author_uses_author_endpoint(self, mock_get_option):
        """按作者搜索应调用 search_author。"""
        from plugins.chatbot.services.search_service import SearchService
        mock_client = MagicMock()
        mock_client.search_author.return_value = _make_page([
            ("1", "作品A", []),
        ])
        mock_option = MagicMock()
        mock_option.new_jm_client.return_value = mock_client
        mock_get_option.return_value = mock_option

        svc = SearchService()
        results = svc.search("某作者", search_type="author")
        assert len(results) == 1
        assert results[0].author == "某作者"
        mock_client.search_author.assert_called_once_with("某作者")

    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option")
    def test_search_tag_uses_tag_endpoint(self, mock_get_option):
        """按标签搜索应调用 search_tag。"""
        from plugins.chatbot.services.search_service import SearchService
        mock_client = MagicMock()
        mock_client.search_tag.return_value = _make_page([
            ("1", "带标签的本子", ["萝莉"]),
        ])
        mock_option = MagicMock()
        mock_option.new_jm_client.return_value = mock_client
        mock_get_option.return_value = mock_option

        svc = SearchService()
        results = svc.search("萝莉", search_type="tag")
        assert len(results) == 1
        mock_client.search_tag.assert_called_once_with("萝莉")

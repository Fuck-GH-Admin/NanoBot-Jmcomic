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


class TestSearchExecution:
    @patch("jmcomic.JmApiClient")
    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option")
    def test_search_returns_results(self, mock_get_option, mock_client_cls):
        from plugins.chatbot.services.search_service import SearchService
        mock_album = MagicMock()
        mock_album.album_id = 123
        mock_album.title = "标题"
        mock_album.author = "作者"
        mock_client = MagicMock()
        mock_client.search.return_value = [mock_album]
        mock_client_cls.return_value = mock_client

        svc = SearchService()
        results = svc.search("关键词")
        assert len(results) == 1
        assert results[0].id == "123"
        assert results[0].title == "标题"
        assert results[0].author == "作者"

    @patch("jmcomic.JmApiClient", side_effect=Exception("boom"))
    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option")
    def test_search_returns_empty_on_exception(self, mock_get_option, mock_client_cls):
        from plugins.chatbot.services.search_service import SearchService
        svc = SearchService()
        results = svc.search("关键词")
        assert results == []

    def test_empty_keyword_returns_empty(self):
        from plugins.chatbot.services.search_service import SearchService
        svc = SearchService()
        assert svc.search("") == []
        assert svc.search("   ") == []

    @patch("jmcomic.JmApiClient")
    @patch("plugins.chatbot.services.search_service.JmOptionCache.get_option")
    def test_search_results_sorted_by_score(self, mock_get_option, mock_client_cls):
        """评分高的应排在前面。"""
        from plugins.chatbot.services.search_service import SearchService
        # 第一个结果标题与关键词无关，第二个完全匹配
        album_low = MagicMock()
        album_low.album_id = 1
        album_low.title = "完全不相关的标题xyz"
        album_low.author = ""
        album_high = MagicMock()
        album_high.album_id = 2
        album_high.title = "关键词"
        album_high.author = ""
        mock_client = MagicMock()
        mock_client.search.return_value = [album_low, album_high]
        mock_client_cls.return_value = mock_client

        svc = SearchService()
        results = svc.search("关键词")
        # 完全匹配的应在第一位
        assert results[0].id == "2"
        assert results[0].score == 100

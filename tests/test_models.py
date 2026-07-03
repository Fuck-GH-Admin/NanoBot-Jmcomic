from pathlib import Path

from plugins.chatbot.models import SearchResult, TaskResult


class TestTaskResult:
    def test_required_fields(self):
        r = TaskResult("id", "title", True)
        assert r.album_id == "id"
        assert r.title == "title"
        assert r.success is True

    def test_default_error_msg_empty(self):
        r = TaskResult("id", "title", True)
        assert r.error_msg == ""

    def test_failure_result(self):
        r = TaskResult("350234", "test", False, error_msg="下载失败")
        assert r.success is False
        assert r.error_msg == "下载失败"
        assert r.file_path is None

    def test_cleanup_paths_default_empty(self):
        r = TaskResult("id", "t", True)
        assert r.cleanup_paths == []

    def test_cleanup_paths_stored(self):
        r = TaskResult("id", "t", True, cleanup_paths=[Path("/tmp/x.pdf")])
        assert len(r.cleanup_paths) == 1

    def test_series_ids_default_empty(self):
        r = TaskResult("id", "t", True)
        assert r.series_ids == []

    def test_series_ids_stored(self):
        r = TaskResult("id", "t", True, series_ids=["a", "b"])
        assert r.series_ids == ["a", "b"]

    def test_file_path_stored(self):
        p = Path("/tmp/test.pdf")
        r = TaskResult("id", "t", True, file_path=p)
        assert r.file_path == p


class TestSearchResult:
    def test_required_fields(self):
        r = SearchResult("350234", "标题")
        assert r.id == "350234"
        assert r.title == "标题"
        assert r.author == ""
        assert r.score == 0

    def test_with_author(self):
        r = SearchResult("1", "t", author="作者")
        assert r.author == "作者"

    def test_with_score(self):
        r = SearchResult("1", "t", score=85)
        assert r.score == 85

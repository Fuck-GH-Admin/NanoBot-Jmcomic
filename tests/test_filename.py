from pathlib import Path

from plugins.chatbot.models import TaskResult
from plugins.chatbot.utils.filename import build_send_filename


class TestBuildSendFilename:
    def test_basic_with_title(self):
        r = TaskResult("350234", "测试本子", True)
        name = build_send_filename(r)
        assert name == "350234_测试本子.pdf"

    def test_empty_title_falls_back_to_id(self):
        r = TaskResult("350234", "", True)
        name = build_send_filename(r)
        assert name == "350234.pdf"

    def test_jm_prefix_title_stripped(self):
        """回退标题 JM_{id} 应被简化为 {id}。"""
        r = TaskResult("350234", "JM_350234", True)
        name = build_send_filename(r)
        assert name == "350234.pdf"

    def test_duplicate_id_prefix_stripped(self):
        """标题以 {id}_ 开头时去重。"""
        r = TaskResult("350234", "350234_测试", True)
        name = build_send_filename(r)
        assert name == "350234_测试.pdf"

    def test_invalid_chars_removed(self):
        r = TaskResult("350234", 'bad:chars/here"<>', True)
        name = build_send_filename(r)
        assert ":" not in name
        assert "/" not in name
        assert '"' not in name
        assert "<" not in name
        assert ">" not in name
        assert name.endswith(".pdf")

    def test_long_title_truncated(self):
        long_title = "A" * 100
        r = TaskResult("350234", long_title, True)
        name = build_send_filename(r)
        # 标题部分被截断到 FILENAME_TITLE_LIMIT(50)
        # 格式: {id}_{truncated}.pdf
        parts = name.replace(".pdf", "").split("_", 1)
        assert parts[0] == "350234"
        assert len(parts[1]) <= 50

    def test_keeps_japanese_chars(self):
        r = TaskResult("350234", "テスト漫画", True)
        name = build_send_filename(r)
        assert "テスト漫画" in name
        assert name == "350234_テスト漫画.pdf"

"""测试 SendService：文件上传、重试、清理、搜索编排。"""
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from plugins.chatbot.models import TaskResult


class TestSendProgress:
    async def test_group_send(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        svc = SendService()
        await svc.send_progress(mock_bot, 123, "group", "hello")
        mock_bot.send_group_msg.assert_awaited_once_with(group_id=123, message="hello")

    async def test_private_send(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        svc = SendService()
        await svc.send_progress(mock_bot, 456, "private", "hi")
        mock_bot.send_private_msg.assert_awaited_once_with(user_id=456, message="hi")

    async def test_swallows_exception(self, mock_bot):
        """进度消息发送失败不应抛出。"""
        from plugins.chatbot.services.send_service import SendService
        mock_bot.send_group_msg = AsyncMock(side_effect=Exception("network error"))
        svc = SendService()
        # 不应抛出
        await svc.send_progress(mock_bot, 123, "group", "hello")


class TestCleanupResult:
    async def test_deletes_existing_files(self, tmp_path):
        from plugins.chatbot.services.send_service import SendService
        f1 = tmp_path / "enc.pdf"
        f1.write_text("x")
        f2 = tmp_path / "other.pdf"
        f2.write_text("y")
        r = TaskResult("id", "t", True, cleanup_paths=[f1, f2])
        svc = SendService()
        await svc.cleanup_result(r)
        assert not f1.exists()
        assert not f2.exists()

    async def test_ignores_nonexistent_files(self):
        from plugins.chatbot.services.send_service import SendService
        r = TaskResult("id", "t", True, cleanup_paths=[Path("/nonexistent/file.pdf")])
        svc = SendService()
        # 不应抛出
        await svc.cleanup_result(r)

    async def test_empty_cleanup_paths(self):
        from plugins.chatbot.services.send_service import SendService
        r = TaskResult("id", "t", True)
        svc = SendService()
        await svc.cleanup_result(r)  # 不应抛出


class TestUploadFile:
    async def test_successful_upload(self, mock_bot, tmp_path):
        from plugins.chatbot.services.send_service import SendService
        fp = tmp_path / "test.pdf"
        fp.write_bytes(b"x" * 10240)
        r = TaskResult("350234", "测试", True, file_path=fp)
        svc = SendService()
        await svc.upload_file(mock_bot, 123, "group", r)
        mock_bot.call_api.assert_awaited_once()
        call_kwargs = mock_bot.call_api.call_args
        assert call_kwargs.args[0] == "upload_group_file"

    async def test_raises_when_file_path_none(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        r = TaskResult("id", "t", True, file_path=None)
        svc = SendService()
        with pytest.raises(RuntimeError, match="file_path 为 None"):
            await svc.upload_file(mock_bot, 123, "group", r)

    async def test_raises_when_file_not_exists(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        r = TaskResult("id", "t", True, file_path=Path("/nonexistent.pdf"))
        svc = SendService()
        with pytest.raises(RuntimeError, match="文件不存在"):
            await svc.upload_file(mock_bot, 123, "group", r)

    async def test_retries_on_failure(self, mock_bot, tmp_path):
        """上传失败应重试，最终全部失败时抛出。"""
        from plugins.chatbot.services.send_service import SendService
        fp = tmp_path / "test.pdf"
        fp.write_bytes(b"x" * 10240)
        r = TaskResult("350234", "测试", True, file_path=fp)
        mock_bot.call_api = AsyncMock(side_effect=Exception("upload failed"))
        svc = SendService()
        with pytest.raises(RuntimeError, match="发送失败"):
            await svc.upload_file(mock_bot, 123, "group", r)
        # 首次 + 2 次重试 = 3 次
        assert mock_bot.call_api.await_count == 3


class TestSendResultsSummary:
    async def test_summary_with_success_only(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        results = [
            TaskResult("1", "T1", True),
            TaskResult("2", "T2", True),
        ]
        svc = SendService()
        await svc.send_results_summary(mock_bot, 123, "group", results)
        # 至少发送一次汇总消息
        assert mock_bot.send_group_msg.await_count >= 1

    async def test_summary_with_failures(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        results = [
            TaskResult("1", "T1", True),
            TaskResult("2", "T2", False, error_msg="失败"),
        ]
        svc = SendService()
        await svc.send_results_summary(mock_bot, 123, "group", results)
        assert mock_bot.send_group_msg.await_count >= 1

    async def test_series_ids_displayed(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        results = [
            TaskResult("1", "T1", True, series_ids=["2", "3"]),
        ]
        svc = SendService()
        await svc.send_results_summary(mock_bot, 123, "group", results)
        # 应发送系列本提示
        calls = mock_bot.send_group_msg.call_args_list
        messages = [str(c.kwargs.get("message", "")) for c in calls]
        assert any("系列本" in m for m in messages)


class TestHandleSearchAndSend:
    async def test_calls_search_and_formats(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        from plugins.chatbot.models import SearchResult
        search_srv = MagicMock()
        search_srv.parse_query.return_value = ("", "关键词")
        search_srv.search.return_value = [SearchResult(id="1", title="T1")]
        search_srv.format_results.return_value = "格式化结果"

        svc = SendService()
        await svc.handle_search_and_send(mock_bot, 123, "group", "关键词", search_srv)

        # 应发送"正在搜索"和"格式化结果"两条消息
        assert mock_bot.send_group_msg.await_count == 2

    async def test_handles_search_exception(self, mock_bot):
        from plugins.chatbot.services.send_service import SendService
        search_srv = MagicMock()
        search_srv.parse_query.return_value = ("", "关键词")
        search_srv.search.side_effect = Exception("search failed")

        svc = SendService()
        # 不应抛出
        await svc.handle_search_and_send(mock_bot, 123, "group", "关键词", search_srv)
        # 应发送"搜索失败"消息
        calls = mock_bot.send_group_msg.call_args_list
        messages = [str(c.kwargs.get("message", "")) for c in calls]
        assert any("搜索失败" in m for m in messages)

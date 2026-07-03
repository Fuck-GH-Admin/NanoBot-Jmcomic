import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from plugins.chatbot.models import TaskResult


def make_temp_zip(path: Path, size: int = 10240) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("001.jpg", "x" * size)
    return path


class TestBookServiceProcess:
    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=False)
    async def test_returns_error_when_env_incomplete(self, mock_check):
        from plugins.chatbot.services.book_service import BookService
        svc = BookService()
        results = await svc.process_download(["111"])
        assert len(results) == 1
        assert results[0].success is False
        assert "环境配置不完整" in results[0].error_msg

    async def test_returns_error_for_empty_ids(self):
        from plugins.chatbot.services.book_service import BookService
        svc = BookService()
        results = await svc.process_download([])
        assert len(results) == 1
        assert results[0].success is False

    @patch("plugins.chatbot.services.jm.converter.PDFEncryptor.encrypt")
    @patch("plugins.chatbot.services.jm.converter.PDFConverter.convert_zip")
    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmDownloader.download_album")
    async def test_successful_download(self, mock_dl, mock_env, mock_conv, mock_enc):
        from plugins.chatbot.services.book_service import BookService
        from plugins.chatbot.config import plugin_config
        tmp_zip = Path(plugin_config.jm_download_dir) / "test_350234.zip"
        make_temp_zip(tmp_zip)
        pdf_path = tmp_zip.with_suffix(".pdf")
        pdf_path.write_text("pdf content")

        mock_dl.return_value = [{
            "id": "350234", "title": "テスト",
            "path": tmp_zip, "series_ids": []
        }]
        mock_conv.return_value = pdf_path
        mock_enc.return_value = pdf_path

        svc = BookService()
        results = await svc.process_download(["350234"])
        assert len(results) == 1
        assert results[0].success is True
        assert results[0].title == "テスト"

    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmDownloader.download_album")
    async def test_reports_failure_when_no_content(self, mock_dl, mock_env):
        from plugins.chatbot.services.book_service import BookService
        mock_dl.return_value = []
        svc = BookService()
        results = await svc.process_download(["350234"])
        assert len(results) == 1
        assert results[0].success is False

    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmDownloader.download_album")
    async def test_removes_duplicate_ids(self, mock_dl, mock_env):
        from plugins.chatbot.services.book_service import BookService
        mock_dl.return_value = []
        svc = BookService()
        await svc.process_download(["350234", "350234", "350235"])
        assert mock_dl.call_count == 2  # 去重后只下载 2 个

    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmDownloader.download_album")
    async def test_progress_callback_called(self, mock_dl, mock_env):
        from plugins.chatbot.services.book_service import BookService
        mock_dl.return_value = []
        progress = AsyncMock()
        svc = BookService()
        await svc.process_download(["350234"], progress=progress)
        assert progress.await_count > 0

    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmDownloader.download_album")
    async def test_bitter_lovebirds(self, mock_dl, mock_env):
        from plugins.chatbot.services.book_service import BookService
        mock_dl.return_value = []
        svc = BookService()
        results = await svc.process_bitter_lovebirds()
        assert len(results) == 2  # BITTER_LOVEBIRDS_IDS 有 2 个

    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmDownloader.download_album")
    async def test_on_result_callback_invoked(self, mock_dl, mock_env):
        from plugins.chatbot.services.book_service import BookService
        mock_dl.return_value = []
        on_result = AsyncMock()
        svc = BookService()
        await svc.process_download(["350234"], on_result=on_result)
        # 失败结果也应触发回调
        assert on_result.await_count >= 1

    @patch("plugins.chatbot.services.book_service.BookService.check_env", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmDownloader.download_album")
    async def test_small_file_treated_as_invalid(self, mock_dl, mock_env):
        from plugins.chatbot.services.book_service import BookService
        from plugins.chatbot.config import plugin_config
        # 创建小于 MIN_VALID_FILE_SIZE 的文件
        tiny_zip = Path(plugin_config.jm_download_dir) / "tiny.zip"
        tiny_zip.write_bytes(b"x" * 100)  # 100 字节，远小于 10240
        mock_dl.return_value = [{
            "id": "350234", "title": "tiny",
            "path": tiny_zip, "series_ids": []
        }]
        svc = BookService()
        results = await svc.process_download(["350234"])
        assert len(results) == 1
        assert results[0].success is False
        assert "无效" in results[0].error_msg


class TestBookServiceRetryFallback:
    @patch("plugins.chatbot.services.jm.network.NetworkChecker.fallback_to_proxy", return_value=True)
    @patch("plugins.chatbot.services.book_service.JmOptionCache.invalidate")
    async def test_retry_with_proxy_fallback_success(self, mock_invalidate, mock_fallback):
        from plugins.chatbot.services.book_service import BookService
        svc = BookService()
        call_count = {"n": 0}

        async def fake_download(aid):
            call_count["n"] += 1
            return "result"

        result = await svc.retry_with_proxy_fallback("123", fake_download)
        assert result == "result"
        assert call_count["n"] == 1
        mock_fallback.assert_called_once()
        mock_invalidate.assert_called_once()

    @patch("plugins.chatbot.services.jm.network.NetworkChecker.fallback_to_proxy", return_value=False)
    async def test_retry_returns_none_when_already_proxy(self, mock_fallback):
        from plugins.chatbot.services.book_service import BookService
        svc = BookService()

        async def fake_download(aid):
            return "should_not_be_called"

        result = await svc.retry_with_proxy_fallback("123", fake_download)
        assert result is None

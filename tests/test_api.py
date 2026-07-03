"""测试 REST API：Bearer Token 鉴权 + 端点。"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException


class TestVerifyToken:
    def test_raises_404_when_token_empty(self):
        from plugins.chatbot.api import verify_token
        with patch("plugins.chatbot.api.plugin_config") as mock_cfg:
            mock_cfg.api_token = ""
            with pytest.raises(HTTPException) as exc:
                verify_token(authorization="Bearer x")
            assert exc.value.status_code == 404

    def test_raises_401_when_missing_header(self):
        from plugins.chatbot.api import verify_token
        with patch("plugins.chatbot.api.plugin_config") as mock_cfg:
            mock_cfg.api_token = "secret"
            with pytest.raises(HTTPException) as exc:
                verify_token(authorization=None)
            assert exc.value.status_code == 401

    def test_raises_403_when_token_mismatch(self):
        from plugins.chatbot.api import verify_token
        with patch("plugins.chatbot.api.plugin_config") as mock_cfg:
            mock_cfg.api_token = "secret"
            with pytest.raises(HTTPException) as exc:
                verify_token(authorization="Bearer wrong")
            assert exc.value.status_code == 403

    def test_passes_with_correct_token(self):
        from plugins.chatbot.api import verify_token
        with patch("plugins.chatbot.api.plugin_config") as mock_cfg:
            mock_cfg.api_token = "secret"
            # 不抛出即通过
            verify_token(authorization="Bearer secret")

    def test_raises_403_when_invalid_scheme(self):
        from plugins.chatbot.api import verify_token
        with patch("plugins.chatbot.api.plugin_config") as mock_cfg:
            mock_cfg.api_token = "secret"
            with pytest.raises(HTTPException) as exc:
                verify_token(authorization="Basic secret")
            assert exc.value.status_code == 403

    def test_case_insensitive_scheme(self):
        from plugins.chatbot.api import verify_token
        with patch("plugins.chatbot.api.plugin_config") as mock_cfg:
            mock_cfg.api_token = "secret"
            # bearer 小写也应通过
            verify_token(authorization="bearer secret")


class TestJmDownloadEndpoint:
    async def test_download_returns_results(self):
        from plugins.chatbot.api import jm_download
        mock_book_srv = MagicMock()
        mock_book_srv.process_download = AsyncMock(
            return_value=[MagicMock(
                album_id="1", title="T", success=True,
                file_path=None, series_ids=[], error_msg=""
            )]
        )
        with patch("plugins.chatbot.api.get_book_srv", return_value=mock_book_srv):
            result = await jm_download(payload={"ids": ["1"]})
            assert "results" in result
            assert len(result["results"]) == 1

    async def test_download_raises_400_when_ids_empty(self):
        from plugins.chatbot.api import jm_download
        with pytest.raises(HTTPException) as exc:
            await jm_download(payload={"ids": []})
        assert exc.value.status_code == 400

    async def test_download_raises_400_when_ids_missing(self):
        from plugins.chatbot.api import jm_download
        with pytest.raises(HTTPException) as exc:
            await jm_download(payload={})
        assert exc.value.status_code == 400


class TestJmStatusEndpoint:
    async def test_status_returns_ready_state(self):
        from plugins.chatbot.api import jm_status
        mock_book_srv = MagicMock()
        mock_book_srv.check_env.return_value = True
        mock_book_srv.temp_dir = "/tmp/test"
        with patch("plugins.chatbot.api.get_book_srv", return_value=mock_book_srv):
            result = await jm_status()
            assert result["ready"] is True
            assert "temp_dir" in result


class TestJmSearchEndpoint:
    async def test_search_returns_results(self):
        from plugins.chatbot.api import jm_search
        from plugins.chatbot.models import SearchResult
        mock_search_srv = MagicMock()
        mock_search_srv.parse_query.return_value = ("", "关键词")
        mock_search_srv.search.return_value = [
            SearchResult(id="1", title="T1", author="A1", score=90)
        ]
        with patch(
            "plugins.chatbot.api.get_search_srv", return_value=mock_search_srv
        ), patch(
            "plugins.chatbot.api._run_search",
            AsyncMock(return_value=[SearchResult(id="1", title="T1", author="A1", score=90)])
        ):
            result = await jm_search(keyword="关键词")
            assert "results" in result
            assert len(result["results"]) == 1
            assert result["results"][0]["id"] == "1"

    async def test_search_with_type_param(self):
        from plugins.chatbot.api import jm_search
        mock_search_srv = MagicMock()
        mock_search_srv.parse_query.return_value = ("author", "某人")
        with patch(
            "plugins.chatbot.api.get_search_srv", return_value=mock_search_srv
        ), patch(
            "plugins.chatbot.api._run_search", AsyncMock(return_value=[])
        ):
            result = await jm_search(keyword="某人", type="author")
            assert result["type"] == "author"

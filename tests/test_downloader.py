"""测试 JmDownloader（mock jmcomic 库）。"""
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from plugins.chatbot.repositories.book_repo import BookRepository
from plugins.chatbot.services.jm.downloader import JmDownloader, JmOptionCache


class TestJmOptionCache:
    def test_invalidate_resets(self):
        JmOptionCache._option = "fake"
        JmOptionCache._mtime = 123
        JmOptionCache.invalidate()
        assert JmOptionCache._option is None
        assert JmOptionCache._mtime == 0

    @patch("jmcomic.JmOption.from_file")
    def test_get_option_caches(self, mock_from_file):
        JmOptionCache.invalidate()
        mock_option = MagicMock()
        mock_from_file.return_value = mock_option
        path = Path("option.yml")
        # 模拟文件存在
        with patch.object(Path, "exists", return_value=True), \
             patch.object(Path, "stat", return_value=MagicMock(st_mtime=100)):
            opt1 = JmOptionCache.get_option(path)
            opt2 = JmOptionCache.get_option(path)
            assert opt1 is opt2
            assert mock_from_file.call_count == 1  # 第二次走缓存


class TestJmDownloader:
    def test_downloads_album(self, tmp_path):
        JmOptionCache.invalidate()
        with (
            patch("jmcomic.JmOption.from_file") as mock_from_file,
            patch("jmcomic.JmDownloader") as mock_dler_cls,
        ):
            mock_album = MagicMock()
            mock_album.title = "テスト"
            mock_album.episode_list = [("350234", 1, "ch1")]
            mock_client = MagicMock()
            mock_client.get_album_detail.return_value = mock_album
            mock_option = MagicMock()
            mock_option.dir_rule.base_dir = str(tmp_path)
            mock_from_file.return_value = mock_option
            mock_dler = MagicMock()
            mock_dler.client = mock_client
            mock_dler_cls.return_value = mock_dler

            ch_dir = tmp_path / "350234_テスト"
            ch_dir.mkdir(parents=True, exist_ok=True)

            repo = BookRepository()
            dl = JmDownloader(tmp_path, Path("option.yml"), repo)
            result = dl.download_album("350234")

            assert len(result) > 0
            assert result[0]["title"] == "テスト"

    def test_downloads_only_requested_photo_for_series_album(self, tmp_path):
        JmOptionCache.invalidate()
        with (
            patch("jmcomic.JmOption.from_file") as mock_from_file,
            patch("jmcomic.JmDownloader") as mock_dler_cls,
        ):
            mock_album = MagicMock()
            mock_album.title = "系列本"
            mock_album.episode_list = [("1205492", 1, "ch1"), ("1205522", 29, "ch29")]
            mock_client = MagicMock()
            mock_client.get_album_detail.return_value = mock_album
            mock_option = MagicMock()
            mock_option.dir_rule.base_dir = str(tmp_path / "temp")
            mock_from_file.return_value = mock_option
            mock_dler = MagicMock()
            mock_dler.client = mock_client
            mock_dler_cls.return_value = mock_dler

            wanted = tmp_path / "temp" / "1205492_1205522_29_系列本"

            def create_requested_photo(photo_id):
                assert photo_id == "1205522"
                wanted.mkdir(parents=True, exist_ok=True)

            mock_dler.download_photo.side_effect = create_requested_photo

            repo = BookRepository()
            dl = JmDownloader(tmp_path / "temp", Path("option.yml"), repo)
            result = dl.download_album("1205522")

            mock_dler.download_photo.assert_called_once_with("1205522")
            mock_dler.download_album.assert_not_called()
            assert len(result) == 1
            assert result[0]["id"] == "1205522"
            assert result[0]["path"].name == "1205492_1205522_29_系列本.zip"

    def test_uses_local_zip_when_exists(self, tmp_path, clean_books_dir):
        """本地已有 ZIP 时应跳过下载。"""
        JmOptionCache.invalidate()
        repo = BookRepository()
        # 预创建本地 ZIP
        existing_zip = repo.books_dir / "350234_测试.zip"
        with zipfile.ZipFile(existing_zip, "w") as zf:
            zf.writestr("001.jpg", "fake")

        with (
            patch("jmcomic.JmOption.from_file") as mock_from_file,
            patch("jmcomic.JmDownloader") as mock_dler_cls,
        ):
            mock_album = MagicMock()
            mock_album.title = "测试标题"
            mock_album.episode_list = [("350234", 1, "ch1")]
            mock_client = MagicMock()
            mock_client.get_album_detail.return_value = mock_album
            mock_option = MagicMock()
            mock_from_file.return_value = mock_option
            mock_dler = MagicMock()
            mock_dler.client = mock_client
            mock_dler_cls.return_value = mock_dler

            dl = JmDownloader(tmp_path, Path("option.yml"), repo)
            result = dl.download_album("350234")

            assert len(result) == 1
            assert result[0]["path"] == existing_zip
            # 不应调用 download_photo / download_album
            mock_dler.download_photo.assert_not_called()
            mock_dler.download_album.assert_not_called()

    def test_redownloads_when_local_zip_is_corrupt(self, tmp_path, clean_books_dir):
        """本地 ZIP 损坏时应删除缓存并重新下载。"""
        JmOptionCache.invalidate()
        repo = BookRepository()
        existing_zip = repo.books_dir / "350234_测试.zip"
        existing_zip.write_bytes(b"PK\x03\x04broken")

        with (
            patch("jmcomic.JmOption.from_file") as mock_from_file,
            patch("jmcomic.JmDownloader") as mock_dler_cls,
        ):
            mock_album = MagicMock()
            mock_album.title = "测试标题"
            mock_album.episode_list = [("350234", 1, "ch1")]
            mock_client = MagicMock()
            mock_client.get_album_detail.return_value = mock_album
            mock_option = MagicMock()
            mock_option.dir_rule.base_dir = str(tmp_path)
            mock_from_file.return_value = mock_option
            mock_dler = MagicMock()
            mock_dler.client = mock_client
            mock_dler_cls.return_value = mock_dler

            ch_dir = tmp_path / "350234_测试标题"

            def create_requested_photo(photo_id):
                assert photo_id == "350234"
                ch_dir.mkdir(parents=True, exist_ok=True)
                (ch_dir / "001.jpg").write_bytes(b"fake image")

            mock_dler.download_photo.side_effect = create_requested_photo

            dl = JmDownloader(tmp_path, Path("option.yml"), repo)
            result = dl.download_album("350234")

            mock_dler.download_photo.assert_called_once_with("350234")
            assert len(result) == 1
            assert result[0]["path"].name == "350234_测试标题.zip"
            assert zipfile.is_zipfile(result[0]["path"])

    def test_returns_empty_on_exception(self, tmp_path):
        """下载异常时应返回空列表而非抛出。"""
        JmOptionCache.invalidate()
        with patch("jmcomic.JmOption.from_file", side_effect=Exception("boom")):
            repo = BookRepository()
            dl = JmDownloader(tmp_path, Path("option.yml"), repo)
            result = dl.download_album("350234")
            assert result == []


class TestExtractPhotoId:
    def test_extracts_from_two_parts(self):
        assert JmDownloader._extract_photo_id("350234_1205522", "fallback") == "1205522"

    def test_extracts_from_four_parts(self):
        assert JmDownloader._extract_photo_id("1205492_1205522_29_系列本", "fallback") == "1205522"

    def test_falls_back_when_not_digit(self):
        assert JmDownloader._extract_photo_id("only_one", "fallback") == "fallback"

    def test_falls_back_when_single_part(self):
        assert JmDownloader._extract_photo_id("350234", "fallback") == "fallback"


class TestTitleFromLocalName:
    def test_extracts_title(self):
        from pathlib import Path
        # {Aid}_{Pid}_{Pindex}_{Ptitle}
        p = Path("/tmp/1205492_1205522_29_系列本.zip")
        title = JmDownloader._title_from_local_name(p, "1205522")
        assert title == "系列本"

    def test_falls_back_to_album_id_when_no_title(self):
        from pathlib import Path
        p = Path("/tmp/350234.zip")
        title = JmDownloader._title_from_local_name(p, "350234")
        assert title == "350234"

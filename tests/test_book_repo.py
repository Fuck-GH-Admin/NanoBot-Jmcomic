from pathlib import Path

from plugins.chatbot.repositories.book_repo import BookRepository


class TestBookRepository:
    def test_init_creates_dirs(self):
        repo = BookRepository()
        assert repo.books_dir.exists()
        assert repo.output_dir.exists()

    def test_get_all_books_empty(self, clean_books_dir):
        repo = BookRepository()
        assert repo.get_all_books() == []

    def test_get_all_books_with_files(self, clean_books_dir):
        repo = BookRepository()
        (repo.books_dir / "test_12345.zip").write_text("fake content")
        books = repo.get_all_books()
        assert len(books) == 1
        assert books[0].name == "test_12345.zip"

    def test_get_all_books_skips_unsupported(self, clean_books_dir):
        """SUPPORTED_EXTS 只含 .zip/.pdf，其他后缀应被过滤。"""
        repo = BookRepository()
        (repo.books_dir / "test.txt").write_text("fake")
        (repo.books_dir / "test.exe").write_text("fake")
        (repo.books_dir / "ok.pdf").write_text("fake")
        books = repo.get_all_books()
        names = [b.name for b in books]
        assert "test.txt" not in names
        assert "test.exe" not in names
        assert "ok.pdf" in names

    def test_find_local_zip_by_id(self, clean_books_dir):
        """按章节 ID 查找本地 ZIP（命名规则 {Aid}_{Pid}_{Pindex}_{Ptitle}）。"""
        repo = BookRepository()
        (repo.books_dir / "1205492_1205522_29_系列本.zip").write_text("fake")
        found = repo.find_local_zip_by_id("1205522")
        assert found is not None
        assert "1205522" in found.name

    def test_find_local_zip_by_id_no_collision(self, clean_books_dir):
        repo = BookRepository()
        (repo.books_dir / "350234_测试.zip").write_text("fake")
        # 3502345 不应被 350234 误匹配（段分隔符保护）
        (repo.books_dir / "3502345_其他.zip").write_text("fake")
        found = repo.find_local_zip_by_id("350234")
        assert found is not None
        assert "3502345" not in found.name

    def test_find_local_zip_by_id_not_found(self, clean_books_dir):
        repo = BookRepository()
        assert repo.find_local_zip_by_id("nonexistent") is None

    def test_zip_save_path(self):
        repo = BookRepository()
        path = repo.zip_save_path("350234_测试")
        assert path.name == "350234_测试.zip"
        assert path.parent == repo.books_dir

    def test_pdf_output_path(self):
        repo = BookRepository()
        source = repo.books_dir / "test.zip"
        pdf = repo.pdf_output_path(source)
        assert pdf.name == "test.pdf"
        assert pdf.parent == repo.output_dir

    def test_encrypted_output_path_has_enc_prefix(self):
        repo = BookRepository()
        source = repo.output_dir / "test.pdf"
        enc = repo.encrypted_output_path(source)
        assert enc.name.startswith("enc_")
        assert enc.name.endswith("_test.pdf")
        assert enc.parent == repo.output_dir

    def test_encrypted_output_path_unique(self):
        """每次调用生成不同的随机文件名。"""
        repo = BookRepository()
        source = repo.output_dir / "test.pdf"
        enc1 = repo.encrypted_output_path(source)
        enc2 = repo.encrypted_output_path(source)
        assert enc1 != enc2

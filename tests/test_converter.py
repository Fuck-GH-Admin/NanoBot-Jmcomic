"""测试 PDFConverter / PDFEncryptor。"""
from pathlib import Path
from unittest.mock import MagicMock, patch


class TestPDFConverter:
    @patch("plugins.chatbot.services.jm.converter.PDFUtils.convert_zip_to_pdf")
    def test_converts_zip(self, mock_conv, tmp_path):
        from plugins.chatbot.services.jm.converter import PDFConverter
        inp = tmp_path / "test" / "123.zip"
        inp.parent.mkdir(parents=True, exist_ok=True)
        inp.write_text("zip content")
        out = tmp_path / "output" / "123.pdf"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("pdf content")
        mock_conv.return_value = str(out)
        result = PDFConverter.convert_zip(inp, tmp_path / "output")
        assert result is not None
        assert result.suffix == ".pdf"
        assert "123" in result.stem

    @patch("plugins.chatbot.services.jm.converter.PDFUtils.convert_zip_to_pdf", return_value=None)
    def test_returns_none_on_failure(self, mock_conv):
        from plugins.chatbot.services.jm.converter import PDFConverter
        result = PDFConverter.convert_zip(Path("/tmp/test.zip"), Path("/tmp/out"))
        assert result is None

    @patch("plugins.chatbot.services.jm.converter.PDFUtils.convert_zip_to_pdf")
    def test_returns_none_when_file_not_exists(self, mock_conv, tmp_path):
        from plugins.chatbot.services.jm.converter import PDFConverter
        mock_conv.return_value = str(tmp_path / "nonexistent.pdf")
        result = PDFConverter.convert_zip(Path("/tmp/test.zip"), tmp_path)
        assert result is None


class TestPDFEncryptor:
    def test_returns_none_without_pypdf2(self):
        with patch("plugins.chatbot.services.jm.converter.PdfWriter", None):
            from plugins.chatbot.services.jm.converter import PDFEncryptor
            result = PDFEncryptor.encrypt(Path("in.pdf"), Path("/tmp"))
            assert result is None

    @patch("plugins.chatbot.services.jm.converter.PdfWriter")
    @patch("plugins.chatbot.services.jm.converter.PdfReader")
    def test_encrypts_pdf(self, mock_reader_cls, mock_writer_cls, tmp_path):
        from plugins.chatbot.services.jm.converter import PDFEncryptor
        mock_writer = MagicMock()
        mock_writer_cls.return_value = mock_writer
        mock_reader = MagicMock()
        mock_reader.pages = [MagicMock()]
        mock_reader.metadata = {"/Title": "T"}
        mock_reader_cls.return_value = mock_reader

        input_pdf = tmp_path / "input.pdf"
        input_pdf.write_text("dummy")
        result = PDFEncryptor.encrypt(input_pdf, tmp_path, password="secret")
        assert result is not None
        assert result.name.startswith("enc_")
        assert result.exists()
        assert mock_writer.encrypt.called
        mock_writer.encrypt.assert_called_once_with("secret")

    @patch("plugins.chatbot.services.jm.converter.PdfWriter")
    @patch("plugins.chatbot.services.jm.converter.PdfReader")
    def test_injects_uuid_metadata(self, mock_reader_cls, mock_writer_cls, tmp_path):
        """加密时应注入随机 UUID 元数据。"""
        from plugins.chatbot.services.jm.converter import PDFEncryptor
        mock_writer = MagicMock()
        mock_writer_cls.return_value = mock_writer
        mock_reader = MagicMock()
        mock_reader.pages = [MagicMock()]
        mock_reader.metadata = {}
        mock_reader_cls.return_value = mock_reader

        input_pdf = tmp_path / "input.pdf"
        input_pdf.write_text("dummy")
        PDFEncryptor.encrypt(input_pdf, tmp_path)

        # 验证 add_metadata 被调用，且包含 UUID 字段
        mock_writer.add_metadata.assert_called_once()
        meta = mock_writer.add_metadata.call_args.args[0]
        assert "/Custom-UUID" in meta
        assert "/Producer" in meta
        assert "JM-Bot-" in meta["/Producer"]

    @patch("plugins.chatbot.services.jm.converter.PdfWriter")
    @patch("plugins.chatbot.services.jm.converter.PdfReader")
    def test_preserves_original_metadata(self, mock_reader_cls, mock_writer_cls, tmp_path):
        """加密时应保留原始元数据。"""
        from plugins.chatbot.services.jm.converter import PDFEncryptor
        mock_writer = MagicMock()
        mock_writer_cls.return_value = mock_writer
        mock_reader = MagicMock()
        mock_reader.pages = [MagicMock()]
        mock_reader.metadata = {"/Title": "Original Title", "/Author": "Original Author"}
        mock_reader_cls.return_value = mock_reader

        input_pdf = tmp_path / "input.pdf"
        input_pdf.write_text("dummy")
        PDFEncryptor.encrypt(input_pdf, tmp_path)

        meta = mock_writer.add_metadata.call_args.args[0]
        assert meta["/Title"] == "Original Title"
        assert meta["/Author"] == "Original Author"

    @patch("plugins.chatbot.services.jm.converter.PdfReader", side_effect=Exception("read failed"))
    def test_returns_none_on_exception(self, mock_reader, tmp_path):
        from plugins.chatbot.services.jm.converter import PDFEncryptor
        input_pdf = tmp_path / "input.pdf"
        input_pdf.write_text("dummy")
        result = PDFEncryptor.encrypt(input_pdf, tmp_path)
        assert result is None

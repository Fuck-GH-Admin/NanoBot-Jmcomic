"""PDF 转换与加密：ZIP→PDF 转换 + PDF 加密（注入 UUID 元数据防指纹）。

依赖外部库：Pillow / img2pdf / PyPDF2。
"""
import uuid
from pathlib import Path
from typing import Optional

from nonebot.log import logger

from ...utils.pdf_utils import PDFUtils

try:
    from PyPDF2 import PdfReader, PdfWriter
except ImportError:
    PdfReader = None  # type: ignore
    PdfWriter = None  # type: ignore


class PDFConverter:
    """ZIP → PDF 转换器。"""

    @staticmethod
    def convert_zip(input_zip: Path, output_dir: Path) -> Optional[Path]:
        """把 ZIP 转换为 PDF，输出到 output_dir。"""
        result = PDFUtils.convert_zip_to_pdf(str(input_zip), str(output_dir))
        if result and Path(result).exists():
            return Path(result)
        return None


class PDFEncryptor:
    """PDF 加密器：注入随机 UUID 元数据防指纹 + 用户密码加密。"""

    @staticmethod
    def encrypt(input_pdf: Path, output_dir: Path, password: str = "114514") -> Optional[Path]:
        """加密 PDF，输出到 output_dir。PyPDF2 未安装时返回 None。"""
        if PdfWriter is None:
            logger.warning("[PDFEncryptor] PyPDF2 未安装，跳过加密")
            return None
        try:
            reader = PdfReader(str(input_pdf))
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            random_uid = str(uuid.uuid4())
            new_meta = {}
            if reader.metadata:
                new_meta = {k: v for k, v in reader.metadata.items()}
            new_meta["/Custom-UUID"] = random_uid
            new_meta["/Producer"] = f"JM-Bot-{random_uid[:8]}"
            writer.add_metadata(new_meta)
            writer.encrypt(password)
            out_path = output_dir / f"enc_{uuid.uuid4().hex[:8]}_{input_pdf.name}"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "wb") as f:
                writer.write(f)
            return out_path
        except Exception:
            logger.exception("PDF加密失败")
            return None

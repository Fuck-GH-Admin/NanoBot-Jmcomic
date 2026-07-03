"""书籍仓库：管理本地文件路径、扫描和查找已有书籍。

只暴露 service/downloader 实际需要的方法，避免无用代码堆积。
路径策略统一由本模块决定，service 层通过 repo 取路径。
"""
import re
from pathlib import Path
from typing import List, Optional

from ..config import plugin_config


class BookRepository:
    """书籍文件仓储。"""

    # JM 下载流程只会产生 .zip（原始打包）和 .pdf（转换后）
    SUPPORTED_EXTS = {".zip", ".pdf"}

    def __init__(self) -> None:
        self.books_dir = Path(plugin_config.books_folder)
        # 统一输出目录：books/output
        self.output_dir = self.books_dir / "output"
        self._ensure_dirs()

    def refresh(self) -> None:
        """配置热更新后重新计算路径并补建目录。"""
        self.books_dir = Path(plugin_config.books_folder)
        self.output_dir = self.books_dir / "output"
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        self.books_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ---------------- 查询 ----------------

    def get_all_books(self) -> List[Path]:
        """获取书架目录下所有支持格式的文件（不递归 output 子目录）。"""
        if not self.books_dir.exists():
            return []
        return [
            p
            for p in self.books_dir.iterdir()
            if p.is_file() and p.suffix.lower() in self.SUPPORTED_EXTS
        ]

    def find_local_zip_by_id(self, album_id: str) -> Optional[Path]:
        """按章节 ID 在书架查找已存在的 ZIP。

        与 downloader 的命名规则 Bd / {Aid}_{Pid}_{Pindex}_{Ptitle} 对齐：
        album_id 可能出现在 stem 的任意段（Aid 段或 Pid 段）。
        用 _ 作为段分隔符，避免 350234 误匹配 3502345。
        """
        if not self.books_dir.exists():
            return None
        escaped = re.escape(album_id)
        pattern = re.compile(rf"(^|_){escaped}(_|$)")
        for f in self.books_dir.iterdir():
            if f.suffix == ".zip" and pattern.search(f.stem):
                return f
        return None

    # ---------------- 路径生成 ----------------

    def zip_save_path(self, chapter_dir_name: str) -> Path:
        """章节目录打包后的 ZIP 保存路径。"""
        return self.books_dir / f"{chapter_dir_name}.zip"

    def pdf_output_path(self, source_zip: Path) -> Path:
        """ZIP 转换后的 PDF 输出路径：/books/output/{stem}.pdf。"""
        return self.output_dir / f"{source_zip.stem}.pdf"

    def encrypted_output_path(self, source_pdf: Path) -> Path:
        """加密 PDF 的输出路径（带随机前缀，避免覆盖原文件）。"""
        import uuid

        return self.output_dir / f"enc_{uuid.uuid4().hex[:8]}_{source_pdf.name}"

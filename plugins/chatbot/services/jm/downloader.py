"""jmcomic 下载器：负责下载、系列本检测、ZIP 打包。

路径策略由 BookRepository 提供；本模块只负责调用 jmcomic 库 + 打包。
"""
import os
import shutil
import zipfile
from pathlib import Path
from typing import Any, Dict, List

from nonebot.log import logger

from ...repositories.book_repo import BookRepository


class JmOptionCache:
    """jmcomic JmOption 单例缓存，按 option.yml mtime 失效。

    测试时可通过 invalidate() 重置，避免跨用例状态泄漏。
    """

    _option = None
    _mtime: float = 0

    @classmethod
    def get_option(cls, option_path: Path):
        """获取 JmOption 实例，按 mtime 判断是否需要重新加载。"""
        import jmcomic

        current_mtime = option_path.stat().st_mtime if option_path.exists() else 0
        if cls._option is None or current_mtime != cls._mtime:
            cls._option = jmcomic.JmOption.from_file(str(option_path))
            cls._mtime = current_mtime
            logger.info(f"[JmCache] 已加载 option.yml (mtime={current_mtime})")
        return cls._option

    @classmethod
    def invalidate(cls) -> None:
        """重置缓存（测试或 option.yml 被外部修改后调用）。"""
        cls._option = None
        cls._mtime = 0


class JmDownloader:
    """jmcomic 下载器封装。"""

    def __init__(self, temp_dir: Path, option_path: Path, repo: BookRepository) -> None:
        self.temp_dir = temp_dir
        self.option_path = option_path
        self.repo = repo

    # ---------------- 公开接口 ----------------

    def download_album(self, album_id: str) -> List[Dict[str, Any]]:
        """下载单个 album_id，返回 [{id, title, path, series_ids}]。

        系列本可能多章节，但只下载当前请求的章节，其余章节 ID 收集到 series_ids。
        """
        try:
            # 1. 本地查重：直接复用已有 ZIP，但仍需查询系列本关联
            existing = self.repo.find_local_zip_by_id(album_id)
            if existing:
                if self._is_valid_zip(existing):
                    logger.info(f"[JmDL] 本地已有 {existing.name}，跳过下载")
                    title, series_ids = self._fetch_album_meta(album_id)
                    return [
                        {
                            "id": album_id,
                            "title": title or self._title_from_local_name(existing, album_id),
                            "path": existing,
                            "series_ids": series_ids,
                        }
                    ]
                logger.warning(f"[JmDL] 本地 ZIP 损坏，删除后重新下载: {existing}")
                existing.unlink(missing_ok=True)

            # 2. 远程下载
            import jmcomic

            option = JmOptionCache.get_option(self.option_path)
            option.dir_rule.base_dir = str(self.temp_dir)
            downloader = jmcomic.JmDownloader(option)

            title, series_ids = self._fetch_album_meta(album_id, downloader=downloader)
            if series_ids:
                logger.info(f"[JmDL] 系列本 {album_id}，关联ID: {series_ids}")

            # 系列本只下载当前请求的章节
            if hasattr(downloader, "download_photo"):
                downloader.download_photo(album_id)
            else:
                downloader.download_album(album_id)

            chapter_dirs = self._find_chapter_dirs(album_id)
            if not chapter_dirs:
                logger.warning(f"[JmDL] 未找到下载内容: {album_id}")
                return []

            return self._package_chapters(chapter_dirs, album_id, title, series_ids)
        except Exception:
            logger.exception(f"[JmDL] 下载失败 {album_id}")
            return []

    # ---------------- 元信息获取 ----------------

    def _fetch_album_meta(
        self, album_id: str, downloader=None
    ) -> tuple[str, List[str]]:
        """获取本子标题与系列本关联 ID。

        - title: 失败时回退 JM_{album_id}
        - series_ids: 同 album 下其他章节 ID（排除当前请求的 album_id）
        downloader 可复用已创建的实例，避免重复构造。
        """
        try:
            import jmcomic

            if downloader is None:
                option = JmOptionCache.get_option(self.option_path)
                downloader = jmcomic.JmDownloader(option)
            album = downloader.client.get_album_detail(album_id)
            if not album:
                return f"JM_{album_id}", []
            title = album.title or f"JM_{album_id}"
            series_ids: List[str] = []
            if len(album.episode_list) > 1:
                for ep in album.episode_list:
                    photo_id = str(ep[0])
                    if photo_id != album_id:
                        series_ids.append(photo_id)
            return title, series_ids
        except Exception:
            logger.exception(f"[JmDL] 获取本子详情失败 {album_id}")
            return f"JM_{album_id}", []

    # ---------------- 打包 ----------------

    def _package_chapters(
        self,
        chapter_dirs: List[str],
        album_id: str,
        title: str,
        series_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """把章节目录打包成 ZIP，路径由 repo 决定。"""
        results: List[Dict[str, Any]] = []
        for c_dir in chapter_dirs:
            c_name = os.path.basename(c_dir)
            photo_id = self._extract_photo_id(c_name, album_id)
            zip_path = self.repo.zip_save_path(c_name)

            if not zip_path.exists():
                self._zip_folder(c_dir, zip_path)
                if zip_path.exists():
                    try:
                        shutil.rmtree(c_dir)
                    except Exception:
                        logger.exception(f"[JmDL] 清理源文件失败 {c_name}")

            if zip_path.exists():
                results.append(
                    {
                        "id": photo_id,
                        "title": title,
                        "path": zip_path,
                        "series_ids": series_ids,
                    }
                )
        return results

    # ---------------- 辅助 ----------------

    def _find_chapter_dirs(self, aid: str) -> List[str]:
        """在 temp_dir 查找本次下载产生的章节目录。"""
        found: List[str] = []
        if not self.temp_dir.exists():
            return found
        for d in os.listdir(self.temp_dir):
            full = self.temp_dir / d
            if full.is_dir() and (d == aid or d.startswith(aid + "_") or f"_{aid}_" in d):
                found.append(str(full))
        return found

    @staticmethod
    def _extract_photo_id(folder_name: str, fallback: str) -> str:
        """从章节目录名提取真实 photo_id；失败回退 album_id。"""
        parts = folder_name.split("_")
        if len(parts) >= 2 and parts[1].isdigit():
            return parts[1]
        return fallback

    @staticmethod
    def _title_from_local_name(existing: Path, album_id: str) -> str:
        """从本地文件名回退解析标题。

        option.yml 命名规则 Bd / {Aid}_{Pid}_{Pindex}_{Ptitle}：
        跳过开头的数字段，剩余部分作为标题。
        """
        stem = existing.stem
        parts = stem.split("_")
        idx = 0
        while idx < len(parts) and parts[idx].isdigit():
            idx += 1
        clean_title = "_".join(parts[idx:]) if idx > 0 else stem
        return clean_title.strip("_ ") or album_id

    @staticmethod
    def _is_valid_zip(path: Path) -> bool:
        """校验本地缓存是否为完整 ZIP。"""
        try:
            with zipfile.ZipFile(path, "r") as zf:
                return zf.testzip() is None
        except zipfile.BadZipFile:
            return False

    @staticmethod
    def _zip_folder(folder_path: str, output_path: Path) -> None:
        """把文件夹打包成 ZIP。"""
        try:
            with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for root, _, files in os.walk(folder_path):
                    for file in files:
                        p = os.path.join(root, file)
                        arcname = os.path.relpath(p, os.path.dirname(folder_path))
                        zf.write(p, arcname)
        except Exception:
            logger.exception("ZIP打包失败")

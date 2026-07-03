"""下载业务编排：去重、并发、超时、失败降级。

职责：协调 JmDownloader / PDFConverter / PDFEncryptor，编排下载全流程。
不负责：网络检查（由 NetworkChecker 处理）、文件发送（由 SendService 处理）。
"""
import asyncio
from pathlib import Path
from typing import Awaitable, Callable, List, Optional

from nonebot.log import logger

from ..config import plugin_config
from ..consts import (
    BITTER_LOVEBIRDS_IDS,
    CONVERT_TIMEOUT,
    DOWNLOAD_CONCURRENCY,
    DOWNLOAD_TIMEOUT,
    ENCRYPT_TIMEOUT,
    MIN_VALID_FILE_SIZE,
)
from ..models import ProgressCallback, TaskResult
from ..repositories.book_repo import BookRepository
from .jm.converter import PDFConverter, PDFEncryptor
from .jm.downloader import JmDownloader, JmOptionCache
from .jm.network import NetworkChecker

try:
    import jmcomic
except ImportError:
    jmcomic = None  # type: ignore


class BookService:
    """下载/转换/加密 全流程编排。"""

    def __init__(self) -> None:
        self.repo = BookRepository()
        self.temp_dir = Path(plugin_config.jm_download_dir)
        self.option_path = Path(plugin_config.jm_option_path)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.dl = JmDownloader(self.temp_dir, self.option_path, self.repo)

    # ---------------- 环境检查 ----------------

    def check_env(self) -> bool:
        """jmcomic 已安装且 option.yml 存在。"""
        return (jmcomic is not None) and self.option_path.exists()

    def refresh_paths(self) -> None:
        """配置热更新回调：重建路径与下载器。"""
        self.repo.refresh()
        self.temp_dir = Path(plugin_config.jm_download_dir)
        self.option_path = Path(plugin_config.jm_option_path)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.dl = JmDownloader(self.temp_dir, self.option_path, self.repo)
        JmOptionCache.invalidate()

    # ---------------- 主流程 ----------------

    async def process_download(
        self,
        ids: List[str],
        progress: Optional[ProgressCallback] = None,
        on_result: Optional[Callable[[TaskResult], Awaitable[None]]] = None,
    ) -> List[TaskResult]:
        """处理下载请求：去重 -> 并发下载 -> 转换 -> 加密 -> 回调。

        ids 为空或环境不完整时返回失败结果列表。
        """
        if not self.check_env():
            return [TaskResult("", "", False, error_msg="环境配置不完整")]
        if not ids:
            return [TaskResult("", "", False, error_msg="请提供 ID")]

        # 输入去重（保持顺序）
        ids = list(dict.fromkeys(ids))
        request_ids = set(ids)
        loop = asyncio.get_running_loop()
        semaphore = asyncio.Semaphore(DOWNLOAD_CONCURRENCY)

        password = plugin_config.encrypt_password
        if progress:
            await progress(f"⏳ 开始处理 {len(ids)} 个本子...\n🔒 加密密码：{password}")

        results: List[TaskResult] = []

        async def _emit(tr: TaskResult) -> None:
            """追加结果并触发回调（成功/失败均触发）。"""
            results.append(tr)
            if on_result:
                await on_result(tr)

        async def process_one(aid: str) -> None:
            async with semaphore:
                try:
                    items = await asyncio.wait_for(
                        loop.run_in_executor(None, self.dl.download_album, aid),
                        timeout=DOWNLOAD_TIMEOUT,
                    )
                    if not items:
                        await _emit(
                            TaskResult(aid, aid, False, error_msg="下载失败，未找到内容")
                        )
                        return

                    for item in items:
                        await self._process_item(
                            item, aid, request_ids, password, loop, results, on_result, progress, _emit
                        )
                except asyncio.TimeoutError:
                    logger.exception(f"[JM] 超时 {aid}")
                    await _emit(TaskResult(aid, aid, False, error_msg="处理超时"))
                except Exception:
                    logger.exception(f"[JM] 处理失败 {aid}")
                    await _emit(TaskResult(aid, aid, False, error_msg="处理异常"))

        await asyncio.gather(*[process_one(aid) for aid in ids])
        return results

    async def _process_item(
        self,
        item: dict,
        aid: str,
        request_ids: set,
        password: str,
        loop,
        results: List[TaskResult],
        on_result: Optional[Callable[[TaskResult], Awaitable[None]]],
        progress: Optional[ProgressCallback],
        _emit: Callable[[TaskResult], Awaitable[None]],
    ) -> None:
        """处理单个下载项：文件校验 -> 转 PDF -> 加密 -> 产出 TaskResult。"""
        item_id = item.get("id", aid)
        source = item["path"]
        title = item["title"]
        sids = [s for s in item["series_ids"] if s not in request_ids]

        # 文件校验：<10KB 视为无效下载
        if source.exists() and source.stat().st_size < MIN_VALID_FILE_SIZE:
            await _emit(TaskResult(aid, title, False, error_msg="文件过小，视为无效"))
            return

        # ZIP -> PDF（输出路径由 repo 决定）
        pdf = await asyncio.wait_for(
            loop.run_in_executor(
                None, lambda src=source: PDFConverter.convert_zip(src, self.repo.output_dir)
            ),
            timeout=CONVERT_TIMEOUT,
        )
        if not pdf:
            await _emit(TaskResult(aid, title, False, error_msg="PDF转换失败"))
            return

        # PDF 加密（输出到 output_dir，发送后清理）
        enc = await asyncio.wait_for(
            loop.run_in_executor(
                None, lambda p=pdf: PDFEncryptor.encrypt(p, self.repo.output_dir, password)
            ),
            timeout=ENCRYPT_TIMEOUT,
        )
        send_path = enc if (enc and enc.exists()) else pdf
        cleanup = [enc] if (enc and enc.exists()) else []

        tr = TaskResult(
            album_id=item_id,
            title=title,
            success=True,
            file_path=send_path,
            series_ids=sids,
            cleanup_paths=cleanup,
        )
        await _emit(tr)
        if progress:
            await progress(f"✅ [{title}] 处理完成")

    # ---------------- 失败降级 ----------------

    async def retry_with_proxy_fallback(
        self,
        aid: str,
        download_fn: Callable[[str], Awaitable],
    ) -> Optional[object]:
        """下载失败时尝试降级到代理重试一次。

        返回重试结果；若降级失败或已是代理模式，返回 None。
        """
        if NetworkChecker.fallback_to_proxy():
            JmOptionCache.invalidate()
            try:
                return await download_fn(aid)
            except Exception:
                logger.exception(f"[JM] 代理重试失败 {aid}")
        return None

    # ---------------- 彩蛋 ----------------

    async def process_bitter_lovebirds(
        self,
        progress: Optional[ProgressCallback] = None,
        on_result: Optional[Callable[[TaskResult], Awaitable[None]]] = None,
    ) -> List[TaskResult]:
        """苦命鸳鸯彩蛋：下载固定 ID 列表。"""
        return await self.process_download(BITTER_LOVEBIRDS_IDS, progress, on_result)

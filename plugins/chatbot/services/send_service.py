"""发送服务：文件上传 + 重试 + 文件名生成 + 临时文件清理 + 搜索编排。

通过依赖注入接收 book_srv / search_srv，避免 utils 层反向依赖 services 层。
"""
import asyncio
from typing import List, Optional, Callable, Awaitable

from nonebot.adapters.onebot.v11 import Bot
from nonebot.log import logger

from ..consts import (
    MAX_SERIES_DISPLAY,
    UPLOAD_MAX_RETRIES,
    UPLOAD_TIMEOUT_BASE,
    UPLOAD_TIMEOUT_PER_BYTE,
)
from ..models import TaskResult, ProgressCallback
from ..utils.filename import build_send_filename
from ..utils.string_utils import StringUtils


class SendService:
    """文件上传与进度通知服务。"""

    async def send_progress(
        self, bot: Bot, target: int, mtype: str, msg: str
    ) -> None:
        """向群/私聊发送文本进度消息，吞掉异常以免中断主流程。"""
        try:
            if mtype == "group":
                await bot.send_group_msg(group_id=target, message=msg)
            else:
                await bot.send_private_msg(user_id=target, message=msg)
        except Exception:
            logger.debug("[JM] 进度消息发送失败，已忽略")

    async def handle_search_and_send(
        self, bot: Bot, target: int, mtype: str, keyword: str, search_srv
    ) -> None:
        """搜索编排：解析类型 -> 调用 search_srv -> 格式化发送。"""
        stype, cleaned = search_srv.parse_query(keyword)
        await self.send_progress(bot, target, mtype, f"🔍 正在搜索: {cleaned}...")
        try:
            loop = asyncio.get_running_loop()
            results = await loop.run_in_executor(None, search_srv.search, cleaned, stype)
            await self.send_progress(
                bot, target, mtype, search_srv.format_results(cleaned, results)
            )
        except Exception:
            logger.exception("[JM] 搜索处理失败")
            await self.send_progress(bot, target, mtype, "搜索失败，请稍后重试")

    async def cleanup_result(self, result: TaskResult) -> None:
        """清理任务产生的临时文件（加密 PDF 等）。"""
        for p in result.cleanup_paths:
            if p and p.exists():
                try:
                    p.unlink()
                except Exception:
                    logger.debug(f"[JM] 清理临时文件失败: {p}")

    async def upload_file(
        self, bot: Bot, target: int, mtype: str, result: TaskResult
    ) -> None:
        """上传文件，失败重试最多 UPLOAD_MAX_RETRIES 次（首次尝试 + N 次重试）。"""
        send_name = build_send_filename(result)
        fp = result.file_path
        if not fp:
            raise RuntimeError("file_path 为 None")
        if not fp.exists():
            raise RuntimeError(f"文件不存在: {fp}")

        file_size = fp.stat().st_size
        upload_timeout = UPLOAD_TIMEOUT_BASE + (file_size * UPLOAD_TIMEOUT_PER_BYTE)
        api = "upload_group_file" if mtype == "group" else "upload_private_file"
        key = "group_id" if mtype == "group" else "user_id"

        last_error: Optional[Exception] = None
        for attempt in range(UPLOAD_MAX_RETRIES + 1):
            try:
                await asyncio.wait_for(
                    bot.call_api(
                        api, **{key: target}, file=str(fp.absolute()), name=send_name
                    ),
                    timeout=upload_timeout,
                )
                logger.info(f"[JM] ✅ 发送成功: {send_name}")
                return
            except asyncio.TimeoutError as e:
                last_error = e
                if attempt < UPLOAD_MAX_RETRIES:
                    logger.warning(
                        f"[JM] 发送超时 {send_name}，重试 {attempt + 1}/{UPLOAD_MAX_RETRIES}"
                    )
                    await asyncio.sleep(2)
            except Exception as e:
                last_error = e
                if attempt < UPLOAD_MAX_RETRIES:
                    logger.warning(
                        f"[JM] 发送失败 {send_name}: {e}，重试 {attempt + 1}/{UPLOAD_MAX_RETRIES}"
                    )
                    await asyncio.sleep(2)
        raise RuntimeError(f"发送失败（已重试 {UPLOAD_MAX_RETRIES} 次）: {last_error}")

    async def run_download_and_send(
        self,
        bot: Bot,
        target: int,
        mtype: str,
        book_srv,
        progress_cb: ProgressCallback,
        ids: Optional[List[str]] = None,
        bitter_lovebirds: bool = False,
    ) -> List[TaskResult]:
        """执行下载并在每个结果就绪时立即发送文件，发送完清理临时文件。"""

        async def send_and_clean(r: TaskResult) -> None:
            if r.success and r.file_path:
                try:
                    await self.upload_file(bot, target, mtype, r)
                except Exception as e:
                    logger.exception(f"[JM] 发送 {r.album_id} 失败")
                    await self.send_progress(
                        bot, target, mtype, f"❌ [{r.album_id}] 发送失败: {e}"
                    )
            await self.cleanup_result(r)

        if bitter_lovebirds:
            return await book_srv.process_bitter_lovebirds(
                progress=progress_cb, on_result=send_and_clean
            )
        return await book_srv.process_download(
            ids or [], progress=progress_cb, on_result=send_and_clean
        )

    async def send_results_summary(
        self, bot: Bot, target: int, mtype: str, results: List[TaskResult]
    ) -> None:
        """发送汇总结果：系列本关联提示 + 成功/失败统计。"""
        # 按系列分组，避免同一系列重复提示
        seen_series: set = set()
        messages: List[str] = []

        for r in results:
            if not r.success or not r.series_ids:
                continue
            # 用整个系列 ID 集合作为去重键（包含当前本子）
            series_key = frozenset(r.series_ids) | {r.album_id}
            if series_key in seen_series:
                continue
            seen_series.add(series_key)

            all_ids = sorted(series_key)
            ids_str = " ".join(all_ids[:MAX_SERIES_DISPLAY])
            if len(all_ids) > MAX_SERIES_DISPLAY:
                ids_str += f"... 等{len(all_ids)}个"

            safe_title = StringUtils.sanitize_filename(r.title) or r.album_id
            display = (
                r.album_id if safe_title == r.album_id else f"{r.album_id}_{safe_title}"
            )
            messages.append(
                f"📚 [{display}] 属于系列本，其他章节：\n/jm {ids_str}\n（复制上方指令可直接下载）"
            )

        for msg in messages:
            await self.send_progress(bot, target, mtype, msg)

        success = sum(1 for r in results if r.success)
        failed = [r for r in results if not r.success]
        summary = f"✅ 任务完成：成功 {success}/{len(results)} 本"
        if failed:
            unique_f = list(dict.fromkeys(r.album_id for r in failed))[:10]
            summary += f"\n❌ 失败：{', '.join(unique_f)}"
            if len(failed) > 10:
                summary += f" 等{len(failed)}个"
        await self.send_progress(bot, target, mtype, summary)

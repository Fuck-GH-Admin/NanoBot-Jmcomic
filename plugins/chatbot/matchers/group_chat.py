"""群聊消息处理器。

优先级 10，block=False：匹配 /jm、/jms、苦命鸳鸯等指令。
"""
import re

from nonebot import on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent
from nonebot.log import logger
from nonebot.params import EventPlainText

from ..services import get_book_srv, get_perm_srv, get_search_srv, get_send_srv
from ..utils.rate_limiter import rate_limiter
from .common import (
    help_text,
    is_bitter_lovebirds,
    is_group_help_command,
    parse_jm_ids,
    parse_search_keyword,
)

group_chat = on_message(priority=10, block=False)


@group_chat.handle()
async def handle_group_chat(
    bot: Bot, event: GroupMessageEvent, text: str = EventPlainText()
):
    text = text.strip()
    if not text:
        return

    user_id = str(event.user_id)
    group_id = str(event.group_id)

    if not get_perm_srv().is_group_allowed(group_id, user_id):
        return

    # 去掉 [CQ:at,...] 再匹配
    text = re.sub(r"\[CQ:at,qq=\d+\]\s*", "", text).strip()
    logger.info(f"[JM] 群消息: User:{user_id} Group:{group_id} | {text}")

    send_srv = get_send_srv()

    # /jm 帮助
    if is_group_help_command(text):
        await group_chat.finish(help_text())
        return

    # 苦命鸳鸯彩蛋
    if is_bitter_lovebirds(text):
        if not rate_limiter.check(user_id):
            await group_chat.finish(
                f"⏳ 操作过于频繁，请 {rate_limiter.remaining(user_id)} 秒后重试"
            )
            return
        try:
            results = await send_srv.run_download_and_send(
                bot, event.group_id, "group",
                get_book_srv(),
                lambda p: send_srv.send_progress(bot, event.group_id, "group", p),
                bitter_lovebirds=True,
            )
            await send_srv.send_results_summary(bot, event.group_id, "group", results)
            if any(r.success for r in results):
                await group_chat.finish("…这何尝不是一种苦命鸳鸯")
            else:
                await group_chat.finish()
        except Exception:
            logger.exception("[JM] 彩蛋失败")
            await group_chat.finish("彩蛋触发失败，请稍后重试")
        return

    # 搜索 /jmsearch 或 /jms
    keyword = parse_search_keyword(text)
    if keyword:
        if not rate_limiter.check(user_id):
            await group_chat.finish(
                f"⏳ 操作过于频繁，请 {rate_limiter.remaining(user_id)} 秒后重试"
            )
            return
        await send_srv.handle_search_and_send(
            bot, event.group_id, "group", keyword, get_search_srv()
        )
        return

    # 下载 /jm <IDs>
    ids = parse_jm_ids(text)
    if ids:
        if not rate_limiter.check(user_id):
            await group_chat.finish(
                f"⏳ 操作过于频繁，请 {rate_limiter.remaining(user_id)} 秒后重试"
            )
            return
        await send_srv.send_progress(
            bot, event.group_id, "group", f"⏳ 正在调度下载任务: {' '.join(ids)}"
        )
        try:
            results = await send_srv.run_download_and_send(
                bot, event.group_id, "group",
                get_book_srv(),
                lambda p: send_srv.send_progress(bot, event.group_id, "group", p),
                ids=ids,
            )
            await send_srv.send_results_summary(bot, event.group_id, "group", results)
            await group_chat.finish()
        except Exception:
            logger.exception("[JM] 下载任务失败")
            await group_chat.finish("下载任务执行失败，请稍后重试或检查网络")
        return

    logger.debug(f"[JM] 忽略非JM消息: {text}")

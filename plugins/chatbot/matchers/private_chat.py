"""私聊消息处理器。

优先级 1，block=True：仅好友私聊，匹配 /jm、jm、下载本子、禁漫 等前缀。
"""
from nonebot import on_message
from nonebot.adapters.onebot.v11 import Bot, PrivateMessageEvent
from nonebot.log import logger
from nonebot.params import EventPlainText
from nonebot.rule import Rule

from ..services import get_book_srv, get_perm_srv, get_search_srv, get_send_srv
from ..utils.rate_limiter import rate_limiter
from .common import (
    help_text,
    is_bitter_lovebirds,
    is_help_command,
    parse_private_jm_ids,
    parse_search_keyword,
)


async def _is_friend_private(event: PrivateMessageEvent) -> bool:
    return event.sub_type == "friend"


private_chat = on_message(rule=Rule(_is_friend_private), priority=1, block=True)


@private_chat.handle()
async def handle_private(
    bot: Bot, event: PrivateMessageEvent, text: str = EventPlainText()
):
    text = text.strip()
    if not text:
        return

    user_id = str(event.user_id)

    if not get_perm_srv().is_private_allowed(user_id):
        logger.warning(f"[JM] 私聊拒绝 User:{user_id}")
        await private_chat.finish("⛔ 你没有使用权限")
        return

    logger.info(f"[JM] 私聊: User:{user_id} | {text}")

    send_srv = get_send_srv()

    # 帮助
    if is_help_command(text):
        await private_chat.finish(help_text())
        return

    # 搜索
    keyword = parse_search_keyword(text)
    if keyword:
        if not rate_limiter.check(user_id):
            await private_chat.finish(
                f"⏳ 操作过于频繁，请 {rate_limiter.remaining(user_id)} 秒后重试"
            )
            return
        await send_srv.handle_search_and_send(
            bot, event.user_id, "private", keyword, get_search_srv()
        )
        return

    # 下载：私聊支持多种前缀（来自 consts.JM_TRIGGERS）
    ids = parse_private_jm_ids(text)
    if ids:
        if not rate_limiter.check(user_id):
            await private_chat.finish(
                f"⏳ 操作过于频繁，请 {rate_limiter.remaining(user_id)} 秒后重试"
            )
            return
        await send_srv.send_progress(
            bot, event.user_id, "private", f"⏳ [私聊] 正在调度下载任务: {' '.join(ids)}"
        )
        try:
            results = await send_srv.run_download_and_send(
                bot, event.user_id, "private",
                get_book_srv(),
                lambda p: send_srv.send_progress(bot, event.user_id, "private", p),
                ids=ids,
            )
            await send_srv.send_results_summary(bot, event.user_id, "private", results)
            await private_chat.finish()
        except Exception:
            logger.exception("[JM] 私聊下载失败")
            await private_chat.finish("下载任务执行失败，请稍后重试或检查网络")
        return

    # 苦命鸳鸯彩蛋（私聊也支持）
    if is_bitter_lovebirds(text):
        if not rate_limiter.check(user_id):
            await private_chat.finish(
                f"⏳ 操作过于频繁，请 {rate_limiter.remaining(user_id)} 秒后重试"
            )
            return
        try:
            results = await send_srv.run_download_and_send(
                bot, event.user_id, "private",
                get_book_srv(),
                lambda p: send_srv.send_progress(bot, event.user_id, "private", p),
                bitter_lovebirds=True,
            )
            await send_srv.send_results_summary(bot, event.user_id, "private", results)
            if any(r.success for r in results):
                await private_chat.finish("…这何尝不是一种苦命鸳鸯")
            else:
                await private_chat.finish()
        except Exception:
            logger.exception("[JM] 私聊彩蛋失败")
            await private_chat.finish("彩蛋触发失败，请稍后重试")
        return

    logger.debug(f"[JM] 忽略非JM私聊: {text}")

"""REST API：HTTP 接口触发下载/搜索/状态查询。

Bearer Token 鉴权：api_token 为空时所有 /api/* 端点返回 404（视为禁用）。
"""
import asyncio
from typing import List

from fastapi import Body, Depends, Header, HTTPException
from nonebot import get_driver

from .config import plugin_config
from .services import get_book_srv, get_search_srv


def verify_token(authorization: str = Header(default=None)) -> None:
    """Bearer Token 鉴权依赖。

    - api_token 为空：所有 /api/* 请求直接 404（视为禁用）。
    - 否则要求 Authorization: Bearer <token> 与配置一致。
    """
    expected = plugin_config.api_token
    if not expected:
        # 未配置 token 则禁用 API
        raise HTTPException(status_code=404, detail="API disabled (api_token not configured)")
    if not authorization:
        raise HTTPException(status_code=401, detail="missing Authorization header")
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or parts[1] != expected:
        raise HTTPException(status_code=403, detail="invalid token")


driver = get_driver()
app = driver.server_app


@app.post("/api/jm/download")
async def jm_download(
    payload: dict = Body(...),
    _: None = Depends(verify_token),
):
    """通过 HTTP 触发 JM 下载。Body: {"ids": ["350234", "350235"]}"""
    ids: List[str] = payload.get("ids") or []
    if not ids:
        raise HTTPException(status_code=400, detail="ids is required and non-empty")
    results = await get_book_srv().process_download(ids)
    return {
        "results": [
            {
                "id": r.album_id,
                "title": r.title,
                "success": r.success,
                "file": str(r.file_path) if r.file_path else None,
                "series_ids": r.series_ids,
                "error": r.error_msg or None,
            }
            for r in results
        ]
    }


@app.get("/api/jm/status")
async def jm_status(_: None = Depends(verify_token)):
    """查询机器人状态。"""
    book_srv = get_book_srv()
    return {
        "ready": book_srv.check_env(),
        "temp_dir": str(book_srv.temp_dir),
    }


@app.get("/api/jm/search")
async def jm_search(
    keyword: str,
    type: str = "",
    _: None = Depends(verify_token),
):
    """通过 HTTP 搜索本子。type: "" | "author" | "tag"。"""
    search_srv = get_search_srv()
    stype, cleaned = search_srv.parse_query(keyword) if not type else (type, keyword)
    results = await _run_search(cleaned, stype)
    return {
        "keyword": cleaned,
        "type": stype,
        "results": [
            {
                "id": r.id,
                "title": r.title,
                "author": r.author,
                "score": r.score,
            }
            for r in results
        ],
    }


async def _run_search(keyword: str, stype: str):
    """搜索是同步阻塞调用，放到线程池执行。"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_search_srv().search, keyword, stype)

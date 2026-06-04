from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request

router = APIRouter()


@router.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    config = request.app.state.config
    if config.telegram.webhook_secret and x_telegram_bot_api_secret_token != config.telegram.webhook_secret:
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")
    update: dict[str, Any] = await request.json()
    await request.app.state.telegram_bot.process_webhook_update(update)
    return {"ok": True}


@router.post("/api/setup/telegram/webhook/set")
async def set_telegram_webhook(request: Request) -> dict[str, Any]:
    try:
        return await request.app.state.telegram_bot.set_webhook(drop_pending_updates=False)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/setup/telegram/webhook/info")
async def get_telegram_webhook_info(request: Request) -> dict[str, Any]:
    try:
        return await request.app.state.telegram_bot.get_webhook_info()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


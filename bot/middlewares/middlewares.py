from typing import Callable, Awaitable, Dict, Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User, Update
from cachetools import TTLCache
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from zoneinfo import ZoneInfo
import logging

from db.requests import (
    upsert_user,
    check_banned_user,
    get_user_by_telegram_id,
    upsert_user_professions,
    get_all_professions,
    give_three_days_free,
)

MOSCOW_TZ = ZoneInfo("Europe/Moscow")
logging = logging.getLogger(__name__)


class DbSessionMiddleware(BaseMiddleware):
    def __init__(self, session_pool: async_sessionmaker):
        super().__init__()
        self.session_pool = session_pool

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        async with self.session_pool() as session:
            data["session"] = session
            return await handler(event, data)


class TrackAllUsersMiddleware(BaseMiddleware):
    def __init__(self):
        super().__init__()
        self.cache = TTLCache(
            maxsize=1000,
            ttl=60 * 60 * 6,
        )

    async def __call__(
        self,
        handler: Callable[[Update, Dict[str, Any]], Awaitable[Any]],
        event: Update,
        data: Dict[str, Any],
    ) -> Any:
        # Определяем пользователя из события
        event_user = None
        if event.message:
            event_user = event.message.from_user
        elif event.callback_query:
            event_user = event.callback_query.from_user
        elif event.inline_query:
            event_user = event.inline_query.from_user
        else:
            return await handler(event, data)

        if not event_user:
            return await handler(event, data)

        user_id = event_user.id

        if user_id not in self.cache:
            session: AsyncSession = data["session"]
            await upsert_user(
                session=session,
                telegram_id=event_user.id,
                first_name=event_user.first_name,
                last_name=event_user.last_name,
            )
            self.cache[user_id] = None

        return await handler(event, data)


class ShadowBanMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:

        tg_user: User = data.get("event_from_user")
        if not tg_user:
            return await handler(event, data)

        session: AsyncSession = data["session"]
        is_banned = await check_banned_user(session, tg_user.id)

        if is_banned:
            return

        return await handler(event, data)


class FreeThreeDaysMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: Update,
        data: Dict[str, Any],
    ):
        result = await handler(event, data)

        if not event.message or not event.message.text:
            return result

        text = event.message.text
        if not text.startswith("/start"):
            return result

        payload = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else None

        event_user = event.message.from_user
        if not event_user:
            return result

        user_id = event_user.id
        user = await get_user_by_telegram_id(user_id)

        if not user or user.three_days_free_active in ["active", "used", "used_with", "admin"]:
            return result

        await give_three_days_free(user_id)

        return result


class UserProfessionsMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        session: AsyncSession = data["session"]

        event_user = data.get("event_from_user")
        if not event_user:
            return await handler(event, data)

        user_id = event_user.id

        all_professions = [prof.id for prof in await get_all_professions()]
        await upsert_user_professions(session, user_id, all_professions)

        return await handler(event, data)
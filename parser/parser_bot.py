from telethon import events
import asyncio
from find_job_process.find_job import find_job_func
from DeepSeek.DS_proff_check import ai_proff_check
from utils.bot_send_mes_queue import send_message
import random
from typing import Optional
from cachetools import TTLCache
import re
import hashlib
from config.config import load_config
import logging
from schemas.message_payload import MessagePayload
from db.requests import (
    get_vacancy_by_hash,
    save_vacancy_hash,
    record_vacancy_sent,
    save_in_trash,
    is_in_trash,
    add_vac_point,
    update_vacancy_hash_admin_chat_url,
    get_all_stop_ids,
    add_stop_id,
)
from schemas.message_payload import MessagePayload
from utils.nats_connect import get_nats_connection
from find_job_process.job_dispatcher import send_vacancy_to_users
from bot_setup import bot
from bot.keyboards.admin_keyboard import get_delete_vacancy_kb
from bot.lexicon.lexicon import LEXICON_PARSER
from parser.telethon_client import app



from telethon import events
from telethon.tl.types import User


config = load_config()
logger = logging.getLogger(__name__)

EXCLUDED_CHAT_IDS = config.bot.excluded_chat_ids

processed_messages = set()


def get_message_link(message):
    try:
        if message.link:
            return message.link
    except Exception:
        pass

    if str(message.chat_id).startswith("-100"):
        return f"https://t.me/c/{str(message.chat_id)[4:]}/{message.id}"
    return "ссылка недоступна"


def markdown_to_html(text: str) -> str:
    text = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"_(.*?)_", r"<i>\1</i>", text)
    return text


def message_to_html(text: str, entities: Optional[list] = None) -> str:
    if not entities:
        return text

    html = text
    entities = sorted(entities, key=lambda e: e["offset"] + e["length"], reverse=True)

    for ent in entities:
        start, end = ent["offset"], ent["offset"] + ent["length"]
        entity_text = html[start:end]
        entity_type = ent.get("_") or ent.get("type")

        match entity_type:
            case "MessageEntityBold" | "bold":
                html = html[:start] + f"<b>{entity_text}</b>" + html[end:]
            case "MessageEntityItalic" | "italic":
                html = html[:start] + f"<i>{entity_text}</i>" + html[end:]
            case "MessageEntityUnderline" | "underline":
                html = html[:start] + f"<u>{entity_text}</u>" + html[end:]
            case "MessageEntityStrike" | "strikethrough":
                html = html[:start] + f"<s>{entity_text}</s>" + html[end:]
            case "MessageEntityCode" | "code":
                html = html[:start] + f"<code>{entity_text}</code>" + html[end:]
            case "MessageEntityPre" | "pre":
                html = html[:start] + f"<pre>{entity_text}</pre>" + html[end:]
            case "MessageEntityTextUrl" | "text_link":
                url = ent.get("url", "#")
                html = html[:start] + f'<a href="{url}">{entity_text}</a>' + html[end:]
            case "MessageEntityUrl" | "url":
                html = (
                    html[:start]
                    + f'<a href="{entity_text}">{entity_text}</a>'
                    + html[end:]
                )
            case "MessageEntityMention" | "mention":
                html = (
                    html[:start]
                    + f'<a href="https://t.me/{entity_text[1:]}">{entity_text}</a>'
                    + html[end:]
                )

    return html


async def process_message(
    payload: MessagePayload | None = None,
    hh_message: str | None = None,
    flag: str | None = None,
):
    if flag == None or hh_message is None:

        if payload.id in processed_messages:
            logger.info(f"Сообщение {payload.id} уже обработано, пропускаем.")
            return
        processed_messages.add(payload.id)


        message_text = (payload.text or "").strip()
        if not message_text:
            logger.info(f"Сообщение {payload.id} пустое, пропускаем.")
            return

        logger.info(f"Проверяем сообщение {payload.id}: {payload.date}")

        original_link = payload.link or get_message_link(payload)

        message_hash = hashlib.sha256(message_text.encode("utf-8")).hexdigest()

        if await is_in_trash(message_hash):
            logger.info(
                f"Вакансия с хэшем {message_hash} находится в корзине, пропускаем."
            )
            return


        existing = await get_vacancy_by_hash(message_hash)
        if existing:
            logger.info(
                f"Вакансия с хэшем {message_hash} уже существует (ID {existing.id}), пропускаем."
            )
            return

        markdown_text = markdown_to_html(message_text)
        html_text = message_to_html(markdown_text, getattr(payload, "entities", None))

        if payload.flag == "Технический специалист онлайн-школ":
            found_proffs = [(payload.flag, 3.0)]
            unique_proffs = {prof_name: score for prof_name, score in found_proffs}
            text = "Сообщение из чата технических специалистов:\n"
        else:
            found_proffs = await find_job_func(vacancy_text=message_text)
            if not found_proffs:
                logger.info(
                    f"⚠️ Вакансия не подходит ни под одну из профессий: {payload.id}"
                )
                await save_in_trash(html_text, message_hash)
                return

            unique_proffs = {prof_name: score for prof_name, score in found_proffs}

            filtered_proffs = []
            text = ""
            for prof_name, score in found_proffs:
                res = await ai_proff_check(html_text, prof_name)
                text += f"{prof_name} : {res}\n"
                if res == "1":
                    filtered_proffs.append((prof_name, score))
                else:
                    logger.info(f"Отсутствует пара профессия/вакансия: {payload.id}")

            unique_proffs = {prof_name: score for prof_name, score in filtered_proffs}
        text += html_text
        await send_message(-4822276897, text)
        if not unique_proffs:
            logger.info(
                f"⚠️ Вакансия не подходит ни под одну из профессий: {payload.id}"
            )
            await save_in_trash(html_text, message_hash)
            return

        try:
            entity = await app.get_input_entity(payload.chat_id)
            messages = await app.get_messages(entity, ids=[payload.id])
            message = messages[0] if messages else None
        except Exception as e:
            logger.error(f"Ошибка получения сообщения для форварда: {e}")
            message = None

        link = None
        if message:

            try:
                forwarded_msg = await app.forward_messages(
                    entity=config.bot.wacancy_chat_id,
                    messages=message.id,
                    from_peer=message.chat_id,
                )
                chat_id = forwarded_msg.chat_id
                msg_id = forwarded_msg.id
                link = f"https://t.me/c/{str(chat_id)[4:]}/{msg_id}"
                logger.info(f"Вакансия переслана в канал: {link}")
            except Exception as e:
                logger.error(f"Ошибка пересылки вакансии: {e}")
        sender_name = (
            (
                payload.sender_name
                if not payload.sender_username
                else f"@{payload.sender_username}"
            ),
        )
        fwd_info = (payload.fwd_from or "Нет",)
        sender_link = (
            payload.sender_link
            if payload.sender_link
            and "ссылка недоступна" not in payload.sender_link.lower()
            else "Ссылка недоступна"
        )
    else:
        message_text = hh_message
        if not message_text:
            logger.info(f"Сообщение пустое, пропускаем.")
            return

        logger.info(f"Проверяем сообщение c HH с флагом {flag}")

        message_hash = hashlib.sha256(message_text.encode("utf-8")).hexdigest()

        if await is_in_trash(message_hash):
            logger.info(
                f"HH Вакансия с хэшем {message_hash} находится в корзине, пропускаем."
            )
            return

        existing = await get_vacancy_by_hash(message_hash)
        if existing:
            logger.info(
                f"HH Вакансия с хэшем {message_hash} уже существует (flag {flag}), пропускаем."
            )
            return
        

        res = await ai_proff_check(message_text, flag)
        if res == "1":
            text = f"Вакансия подходит под профессию (HH):\n{flag}\n{message_text}"
            await send_message(-4822276897, text)
            
            found_proffs = [(flag, 3.0)]
            unique_proffs = {prof_name: score for prof_name, score in found_proffs}
            html_text = message_text
            original_link = "Вакансия с hh.ru"
            link = "Вакансия с hh.ru"
            sender_name = "Вакансия с hh.ru"
            fwd_info = "Вакансия с hh.ru"
            sender_link = "Вакансия с hh.ru"
        else:
            text = f"Отсутствует пара профессия/вакансия для HH вакансии:\n{flag}\n{message_text}"
            await send_message(-4822276897, text)
            logger.info(f"Отсутствует пара профессия/вакансия для HH вакансии")
            return

    for_admin_prof = {}

    for prof_name, score in unique_proffs.items():
        vacancy_id = await save_vacancy_hash(
            text=html_text,
            proffname=prof_name,
            score=score,
            url=original_link,
            text_hash=message_hash,
            vacancy_source=sender_name,
            forwarding_source=fwd_info,
        )
        if vacancy_id:
            for_admin_prof[prof_name] = vacancy_id
            logger.info(f"Вакансия по '{prof_name}' сохранена с ID {vacancy_id}")
            await add_vac_point(prof_name)
            await send_vacancy_to_users(vacancy_id)
        else:
            logger.info(f"Вакансия по '{prof_name}' уже существует в БД, пропускаем.")

    if for_admin_prof:
        reply = await bot.send_message(
            config.bot.chat_id,
            text=LEXICON_PARSER["vacancy_data"].format(
                profession_name=", ".join(for_admin_prof.keys()),
                vacancy_id=vacancy_id,
                score=score,
                orig_vacancy_link=original_link,
                source=sender_name,
                vacancy_link=link if link else "Закрытый чат",
                fwd_info=fwd_info,
                vacancy_text=html_text,
                sender_link=sender_link,
            ),
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=await get_delete_vacancy_kb(vacancy_id),
        )
        await record_vacancy_sent(
            user_id=config.bot.chat_id,
            vacancy_id=vacancy_id,
            message_id=reply.message_id,
        )

    try:
        for prof_name, vacancy_id in for_admin_prof.items():
            await update_vacancy_hash_admin_chat_url(vacancy_id, reply.message_id)
    except Exception as e:
        logger.error(f"Ошибка обновления URL вакансии: {e}")

    await asyncio.sleep(
        random.uniform(config.parser.delay_min, config.parser.delay_max)
    )


stoplist_cache = TTLCache(maxsize=1, ttl=5400)


async def get_stoplist() -> set[int]:
    if "stoplist_ids" not in stoplist_cache:
        ids = await get_all_stop_ids()  # Получаем все ID из БД
        stoplist_cache["stoplist_ids"] = set(int(uid) for uid in ids)
        logger.info("♻️ Кэш стоп-листа обновлён")
    return stoplist_cache["stoplist_ids"]


async def add_to_stoplist_cache(stop_id: int, nickname: Optional[str] = None):
    if await add_stop_id(stop_id=stop_id, nickname=nickname):
        if "stoplist_ids" in stoplist_cache:
            stoplist_cache["stoplist_ids"].add(stop_id)
            logger.info(f"➕ User ID {stop_id} добавлен в кэш стоп-листа")
            return True
    else:
        logger.error(f"❌ Ошибка добавления User ID {stop_id} в стоп-лист БД")
        return False


async def is_stoplisted(user_id: int) -> bool:
    stoplist_ids = await get_stoplist()
    return user_id in stoplist_ids


@app.on(events.NewMessage())
async def on_new_message(event):
    if event.out or event.chat_id in EXCLUDED_CHAT_IDS:
        return
    
    if await is_stoplisted(event.sender_id):
        logger.info(f"❌ Сообщение от {event.sender_id} в стоп-листе, пропускаем")
        return

    try:
        sender = await event.get_sender()
    except Exception as e:
        logger.info(f"⚠️ Не удалось получить отправителя: {e}")
        sender = None
        
    if isinstance(sender, User) and sender.bot and sender.id != 1234567890:
        return

    if event.message.action:
        logger.info("🟡 Системное сообщение — пропускаем")
        return

    flag = (
        "Технический специалист онлайн-школ"
        if event.chat_id == -12345678910
        else None
    )
    if flag:
        logger.info(f"🔵 Сообщение из админчата, устанавливаем флаг: {flag}")
        


    try:
        nc, js = await get_nats_connection()
    except Exception as e:
        logger.error(f"❌ Ошибка подключения к NATS: {e}")
        return
    

    try:
        payload = await MessagePayload.from_telethon(message=event.message, flag=flag)
        json_data = payload.model_dump_json()
    except Exception as e:
        logger.error(f"❌ Ошибка сериализации сообщения: {e}")
        return

    try:
        await js.publish("vacancy.queue", json_data.encode())
        logger.info(f"📨 Задача добавлена в очередь (сообщение {payload.id})")
    except Exception as e:
        logger.error(f"❌ Ошибка публикации задачи в NATS: {e}")

    await asyncio.sleep(0.5)


async def main():
    await app.connect()

    if not await app.is_user_authorized():
        logger.error("❌ Сессия не авторизована! Загрузите parser.session в контейнер.")
        return

    logger.info("✅ Userbot запущен без повторной авторизации.")
    logger.info("Парсер перешёл в режим ожидания новых сообщений...")

    await app.run_until_disconnected()

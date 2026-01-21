import datetime
import re
from typing import Optional, Any
from pydantic import BaseModel, Field
from parser.extract_sender import extract_sender_info
from telethon.errors import TypeNotFoundError



MENTION_RE = re.compile(r'@[A-Za-z0-9_]{5,32}')

def restore_mentions(text: str) -> str:
    matches = MENTION_RE.findall(text)
    return text if matches else text


async def get_full_text(message) -> str:

    text = getattr(message, "message", None) \
        or getattr(message, "text", None) \
        or getattr(message, "caption", None) \
        or ""

    cleaned = text.replace("\r", "")
    cleaned = restore_mentions(cleaned)
    return cleaned

class MessagePayload(BaseModel):
    id: int = Field(..., description="ID сообщения")
    chat_id: int = Field(..., description="ID чата, откуда пришло сообщение")
    sender_id: Optional[int] = None
    sender_name: Optional[str] = None
    sender_username: Optional[str] = None
    sender_link: Optional[str] = None
    text: Optional[str] = None
    date: Optional[datetime.datetime] = None
    flag: Optional[str] = None
    link: Optional[str] = None
    forward: bool = False
    fwd_from: Optional[str] = None
    raw: Optional[dict[str, Any]] = None

    @classmethod
    async def from_telethon(cls, message, flag: Optional[str] = None) -> "MessagePayload":

        import logging
        logger = logging.getLogger("parser.parser_bot")


        try:
            entity_name, entity_username, fwd_info = await extract_sender_info(message)
        except Exception as e:
            logger.warning(f"⚠️ Не удалось получить инфо отправителя: {e}")
            entity_name = entity_username = None
            fwd_info = []

        sender_name = sender_username = sender_id = None

        try:
            sender = await message.get_sender()
            sender_name = getattr(sender, "first_name", None)
            sender_username = getattr(sender, "username", None)
            sender_id = getattr(sender, "id", None)
        except TypeNotFoundError as e:
            logger.warning(f"⚠️ TypeNotFoundError при получении sender: {e}")
            sender_id = getattr(message, "sender_id", None)
        except Exception as e:
            logger.warning(f"⚠️ Ошибка при получении sender: {e}")
            sender_id = getattr(message, "sender_id", None)

        link = get_message_link(message)

        if sender_username:
            sender_link = f"https://t.me/{sender_username}"
        elif sender_id:
            sender_link = f"tg://user?id={sender_id}"
        else:
            sender_link = "ссылка недоступна"

        entities = []
        for e in getattr(message, "entities", []) or []:
            try:
                entities.append(e.to_dict())
            except Exception as e:
                logger.warning(f"⚠️ Ошибка сериализации entity: {e}")
                continue

        fwd_from = " ".join(fwd_info) if fwd_info else None

        text = await get_full_text(message)

        date = getattr(message, "date", None)
        
        logger.info(f"🦔 {entity_name}, {entity_username}, {sender_name}, {sender_username}, {link}")

        return cls(
            id=getattr(message, "id", 0),
            chat_id=getattr(message, "chat_id", 0),
            sender_id=sender_id,
            sender_name=sender_name or entity_name,
            sender_username=sender_username or entity_username,
            sender_link=sender_link,
            text=text,
            date=date,
            flag=flag,
            link=link,
            forward=bool(getattr(message, "forward", None)),
            fwd_from=fwd_from,
            raw={"entities": entities or None},
        )



def get_message_link(message) -> str:
    try:
        if getattr(message, "link", None):  # для публичных чатов
            return message.link
    except Exception:
        pass

    if str(message.chat_id).startswith("-100"):  # приватный канал/группа
        return f"https://t.me/c/{str(message.chat_id)[4:]}/{message.id}"
    return "ссылка недоступна"
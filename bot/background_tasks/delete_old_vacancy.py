from .broker import broker, schedule_source
from db.crud import (
    delete_old_vacancie_button,
    delete_old_vacancie_list,
    delete_old_vacancie_sent,
    delete_old_vacancie_two_hours,
    delete_old_vacancie_trash,
)
from utils.bot_utils import send_message
from zoneinfo import ZoneInfo
from logging import getLogger
from ..keyboards.admin_keyboard import cancel_task_kb

logger = getLogger(__name__)

MOSCOW_TZ = ZoneInfo("Europe/Moscow")


@broker.task
async def vacancy_clear_func(scheduled_task_id: str):
    try:
        await delete_old_vacancie_sent()
        await delete_old_vacancie_button()
        await delete_old_vacancie_two_hours()
        await delete_old_vacancie_list()
        await delete_old_vacancie_trash()
        logger.info("Задача удаления старых вакансий выполнена.")
    except Exception as e:
        logger.error(e)
        


async def schedule_vacancy_clear():
    await broker.startup()

    # ⏰ Создаём задачу
    await vacancy_clear_func.schedule_by_cron(
        scheduled_task_id="auto_delete",
        cron="0 12 * * *",
        source=schedule_source
    )
    logger.info("✅ Задача удаления старых вакансий создана заново.")
    await send_message(
        chat_id=1058760541,
        text="Задача автоудаления старых вакансий создана.",
        reply_markup=cancel_task_kb("auto_delete")
    )

    await broker.shutdown()
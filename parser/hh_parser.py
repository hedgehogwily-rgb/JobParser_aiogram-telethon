import requests
import json
from db.requests import get_all_professions_parser
from utils.nats_connect import get_nats_connection
from logging import getLogger

logger = getLogger(__name__)


async def hh_parser():
    professions = await get_all_professions_parser()

    prof_names = [item["name"] for item in professions]

    for prof in prof_names:
        vacancies = get_hh_vacancies(prof)
        
        for vac in vacancies:
            name = vac.get("name", "Без названия")
            company = vac.get("employer", {}).get("name", "Компания не указана")
            salary = vac.get("salary")
            if salary:
                salary_text = f"{salary.get('from', '') or ''}–{salary.get('to', '') or ''} {salary.get('currency', '')}"
            else:
                salary_text = "Не указана"

            requirement = vac.get("snippet", {}).get("requirement", "")
            responsibility = vac.get("snippet", {}).get("responsibility", "")
            link = vac.get("alternate_url", "")
            
            formatted = (
                f"📌 *{name}*\n"
                f"🏢 Компания: {company}\n"
                f"💰 Зарплата: {salary_text}\n\n"
                f"🧠 Требования: {requirement}\n"
                f"💼 Обязанности: {responsibility}\n\n"
                f"🔗 [Открыть вакансию]({link})"
            )
            
            try:
                nc, js = await get_nats_connection()
            except Exception as e:
                logger.error(f"❌ Ошибка подключения к NATS: {e}")
                return
            
            try:
                data = {
                    "message": formatted,
                    "profession": prof
                }
                await js.publish("hh.vacancy.queue", json.dumps(data).encode())
                logger.info(f"📤 Отправлена вакансия из HH по профессии '{prof}' в очередь")
            except Exception as e:
                logger.error(f"❌ Ошибка публикации задачи в NATS: {e}")
        

def get_hh_vacancies(prof, per_page=5):
    """Возвращает список вакансий для профессии по всей России"""
    url = "https://api.hh.ru/vacancies"
    params = {
        "text": f'NAME:"{prof}"',
        "area": 113,
        "order_by": "publication_time",
        "per_page": per_page
    }
    response = requests.get(url, params=params)
    data = response.json()
    return data.get("items", [])

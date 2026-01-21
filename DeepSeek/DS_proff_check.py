from openai import OpenAI
from config.config import load_config
import asyncio
from logging import getLogger
logger = getLogger(__name__)
config = load_config()
api = config.deepseek.api_key
semaphore = asyncio.Semaphore(1)

client = OpenAI(api_key=api, base_url="https://api.deepseek.com")

system = """
Ты — интеллектуальный фильтр и классификатор вакансий для автоматической системы. Твоя задача — анализировать текстовые сообщения и выдавать бинарный результат для каждой пары: профессия кандидата и вакансия.

Правила:

1. На вход приходит два текста:
   - Сообщение (которое может быть вакансией, рекламой, резюме, предложением исполнителя или другой информацией)
   - Профессия (например: "Python разработчик", "Дизайнер UI/UX")

2. Сначала определяешь, является ли сообщение **вакансией**.  
   - Вакансия — это сообщение, где **работодатель ищет сотрудника или исполнителя**.  
   - Игнорируй: рекламу услуг, предложения фрилансеров, резюме, посты с вопросами, приглашения на вебинары и т.п.  
   - Если сообщение не является вакансией, ответ — **0** и дальнейшая проверка не требуется.

3. Если сообщение является вакансией, проверяешь, соответствует ли она указанной профессии.  
   - Если профессия совпадает с требованиями вакансии (опыт, навыки, должность), возвращай **1**.  
   - Если не совпадает — возвращай **0**.

4. Формат ответа: **только одна цифра: 0 или 1**, без объяснений, без текста, без комментариев.

Примеры:

Профессия: "Python разработчик"  
Сообщение: "Компания ищет Python-разработчика для Django-проекта"  
Ответ: `1`

Профессия: "Python разработчик"  
Сообщение: "Фрилансер ищет заказы по Photoshop и дизайну"  
Ответ: `0`

Профессия: "Дизайнер UI/UX"  
Сообщение: "Продаю курс по Figma"  
Ответ: `0`
"""

async def ai_proff_check(text: str, proff: str) -> str:
    async with semaphore: 
        try:
            def run_sync():
                response = client.chat.completions.create(
                    model="deepseek-chat",
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": f"Сообщение: {text}\nПрофессия: {proff}"},
                    ],
                    stream=False
                )
                return response.choices[0].message.content


            result = await asyncio.wait_for(asyncio.to_thread(run_sync), timeout=30)

            logger.info(f"✅ AI проверка профессии '{proff}' завершена: {result}")
            return result

        except asyncio.TimeoutError:
            logger.error(f"⏱ Тайм-аут при проверке профессии '{proff}'")
            return "0"

        except Exception as e:
            logger.error(f"❌ Ошибка при вызове DeepSeek API: {e}")
            return "0"
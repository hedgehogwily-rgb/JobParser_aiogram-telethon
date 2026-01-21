from aiogram.fsm.state import StatesGroup, State

class BotStates(StatesGroup):
    reply_id = State()
    

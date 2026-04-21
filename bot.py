import asyncio
import re
import os
import logging
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)

logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 458432402

if not BOT_TOKEN:
    raise RuntimeError("Не найден BOT_TOKEN в переменных окружения.")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

class GenshenAnketa(StatesGroup):
    waiting_for_role = State()
    waiting_for_chat = State()
    waiting_for_photo = State()

def make_chat_keyboard():
    return types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="15+")], [types.KeyboardButton(text="18+")]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

def parse_chat_choice(text):
    text = text.strip()
    if text in ["15+", "15", "15+ / 15"]:
        return "15+"
    if text in ["18+", "18", "18+ / 18"]:
        return "18+"
    return None

def extract_user_id_from_reply(message):
    match = re.search(r"ID:\s*(\d+)", message.text or message.caption or "")
    return int(match.group(1)) if match else None

@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        f"Привет, {message.from_user.first_name or 'друг'}!\n\n"
        "Я бот-анкетница. Ответь на пару вопросов, и админы свяжутся с тобой.\n\n"
        "За какую роль ты хочешь вступить?"
    )
    await state.set_state(GenshenAnketa.waiting_for_role)

@dp.message(GenshenAnketa.waiting_for_role)
async def process_role(message: types.Message, state: FSMContext):
    role = message.text
    await state.update_data(role=role)
    await message.answer(
        "✅ Роль принята!\n\nВыбери чат, в который хочешь вступить:",
        reply_markup=make_chat_keyboard()
    )
    await state.set_state(GenshenAnketa.waiting_for_chat)

@dp.message(GenshenAnketa.waiting_for_chat)
async def process_chat(message: types.Message, state: FSMContext):
    chat_choice = parse_chat_choice(message.text)
    
    if not chat_choice:
        await message.answer(
            "❌ Пожалуйста, выбери вариант кнопкой:",
            reply_markup=make_chat_keyboard()
        )
        return
    
    await state.update_data(chat=chat_choice)
    await message.answer(
        f"✅ Выбрано: {chat_choice}\n\n"
        "📸 Теперь отправь фотографию даты из документов для подтверждения возраста.\n"
        "⚠️ Не забудь приложить бумажку со своим юзернеймом.\n"
        "Всё остальное можешь замазать.\n\n"
        "❗️ Если бот не ответил - отправь фото еще раз",
        reply_markup=types.ReplyKeyboardRemove()
    )
    await state.set_state(GenshenAnketa.waiting_for_photo)

@dp.message(GenshenAnketa.waiting_for_photo, F.photo)
async def process_photo(message: types.Message, state: FSMContext):
    user_data = await state.get_data()
    photo_file_id = message.photo[-1].file_id
    
    # Отправляем подтверждение пользователю СРАЗУ
    await message.answer("📤 Фото получено! Отправляю админу...")
    
    admin_text = (
        f"🆕 НОВЫЙ УЧАСТНИК!\n\n"
        f"🆔 ID: {message.from_user.id}\n"
        f"👤 Имя: {message.from_user.full_name}\n"
        f"🎭 Роль: {user_data.get('role', 'не указано')}\n"
        f"💬 Чат: {user_data.get('chat', 'не указано')}\n\n"
        "Чтобы ответить - нажми «Ответить» на это сообщение"
    )
    
    await bot.send_message(ADMIN_ID, admin_text)
    await bot.send_photo(ADMIN_ID, photo_file_id, caption=f"📸 Фото пользователя\nID: {message.from_user.id}")
    
    await message.answer(
        "✅ Спасибо! Анкета отправлена админу.\n"
        "Ожидай ответа в ближайшее время.\n\n"
        "Если админ не ответил в течение часа - напиши /start заново"
    )
    await state.clear()

@dp.message(GenshenAnketa.waiting_for_photo)
async def process_photo_invalid(message: types.Message, state: FSMContext):
    await message.answer(
        "❌ Пожалуйста, отправь именно ФОТОГРАФИЮ.\n\n"
        "Сделай фото документа с бумажкой, где написан твой юзернейм.\n"
        "❗️ Если ты уже отправил фото - бот мог не успеть обработать, отправь еще раз"
    )

@dp.message(F.reply_to_message)
async def admin_reply(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    user_id = extract_user_id_from_reply(message.reply_to_message)
    if not user_id:
        await message.answer("❌ Не найден ID пользователя в сообщении")
        return
    
    try:
        await bot.send_message(user_id, f"📩 Ответ от админа:\n\n{message.text}")
        await message.answer("✅ Ответ отправлен пользователю!")
    except Exception as e:
        await message.answer(f"❌ Ошибка: пользователь мог заблокировать бота")

# Обработчик для любых других сообщений (вне состояний)
@dp.message()
async def handle_other_messages(message: types.Message, state: FSMContext):
    if message.from_user.id == ADMIN_ID:
        return
    
    current_state = await state.get_state()
    if current_state is None:
        await message.answer(
            "❓ Я тебя не понимаю.\n\n"
            "Чтобы заполнить анкету - отправь команду /start\n"
            "Если ты уже отправил фото - подожди ответа админа"
        )

async def main():
    logger.info("🚀 Бот запущен")
    logger.info("👀 Ожидание сообщений...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
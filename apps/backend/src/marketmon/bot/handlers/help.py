"""/help — справка по командам."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from marketmon.bot.keyboards import main_menu_keyboard

router = Router(name="help")

HELP_TEXT = (
    "<b>Droppy — слежу за ценами на Wildberries</b>\n\n"
    "Что я умею:\n"
    "• Пришли WB-ссылку или чистый артикул товара — добавлю в отслеживание\n"
    "• /list — список твоих подписок, удалить можно прямо там\n"
    "• /delete 123456 — удалить товар\n"
    "• /privacy — данные, privacy и terms\n"
    "• /support — куда писать по вопросам\n"
    "• /delete_me — удалить профиль и подписки\n"
    "• /help — это сообщение\n\n"
    "Когда цена упадёт — пришлю уведомление сюда же."
)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=main_menu_keyboard())

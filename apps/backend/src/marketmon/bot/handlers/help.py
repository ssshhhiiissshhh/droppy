"""/help — справка по командам."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from marketmon.bot.keyboards import main_menu_keyboard

router = Router(name="help")

HELP_TEXT = (
    "<b>Droppy — слежу за ценами на Wildberries и Ozon</b>\n\n"
    "Что я умею:\n"
    "• Пришли ссылку WB или Ozon. Для WB также подойдёт чистый артикул\n"
    "• /list — список твоих подписок, удалить можно прямо там\n"
    "• /ozon — баланс и пакеты проверок Ozon\n"
    "• /delete 123456 — удалить товар\n"
    "• /privacy — данные, privacy и terms\n"
    "• /terms — условия использования и покупки\n"
    "• /support — куда писать по вопросам\n"
    "• /delete_me — удалить профиль и подписки\n"
    "• /help — это сообщение\n\n"
    "Когда цена упадёт — пришлю уведомление сюда же."
)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=main_menu_keyboard())

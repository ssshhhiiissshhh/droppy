"""/help — справка по командам."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from marketmon.bot.keyboards import miniapp_button

router = Router(name="help")

HELP_TEXT = (
    "<b>Droppy — слежу за ценами на Wildberries</b>\n\n"
    "Что я умею:\n"
    "• Пришли WB-ссылку или чистый артикул товара — добавлю в отслеживание\n"
    "• /list — список твоих подписок, удалить можно прямо там\n"
    "• /pause 123456 — временно отключить уведомления по товару\n"
    "• /resume 123456 — снова включить уведомления\n"
    "• /delete 123456 — удалить товар\n"
    "• /help — это сообщение\n\n"
    "Когда цена упадёт — пришлю уведомление сюда же."
)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=miniapp_button())

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.game import quota
from bot.storage.stores import Stores
from bot.ui.texts import text

router = Router()


@router.message(Command("guide"), F.from_user)
async def guide_command(message: Message) -> None:
    await message.reply(text("guide.text"))


@router.message(Command("quota"), F.from_user)
async def quota_command(message: Message, stores: Stores) -> None:
    trainer = await stores.trainers.get(message.from_user.id) or {}
    moment = quota.now()
    used = quota.used_today(trainer, moment)
    hours, rest = divmod(quota.seconds_to_reset(moment), 3600)
    await message.reply(
        text(
            "quota.status",
            used=f"{used:,}",
            left=f"{max(0, quota.DAILY_HUNTS - used):,}",
            limit=f"{quota.DAILY_HUNTS:,}",
            bar=quota.bar(used),
            hours=hours,
            minutes=rest // 60,
        )
    )


@router.message(Command("commands"), F.from_user)
async def commands_command(message: Message) -> None:
    await message.reply(text("commands.list"))

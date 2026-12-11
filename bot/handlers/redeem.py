from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from bot.handlers.admin import IsAdmin
from bot.services import redeem
from bot.storage.stores import Stores
from bot.ui.texts import text

router = Router()


def reward_text(field: str, amount: int) -> str:
    if field == redeem.MONEY:
        return text("redeem.money", amount=f"{amount:,}")
    group, key = field.split(".", 1)
    return f"{amount} {text(f'inventory.{group}.{key}.' + ('one' if amount == 1 else 'many'))}"


@router.message(Command("redeem"), F.from_user)
async def redeem_command(message: Message, command: CommandObject, stores: Stores) -> None:
    result = await redeem.redeem(stores, message.from_user.id, command.args)
    if result.status == redeem.DONE:
        await message.reply(text("redeem.done", reward=reward_text(result.field, result.amount)))
    elif result.status == redeem.NOT_STARTED:
        await message.reply(text("common.start_journey"))
    else:
        await message.reply(text(f"redeem.{result.status}"))


@router.message(Command("addcode"), F.from_user, IsAdmin())
async def add_code_command(message: Message, command: CommandObject, stores: Stores) -> None:
    result = await redeem.create(stores, message.from_user.id, command.args)
    if result.status == redeem.DONE:
        code = redeem.normalized(command.args.split()[0])
        await message.reply(text("redeem.created", code=code, reward=reward_text(result.field, result.amount)))
    else:
        await message.reply(text(f"redeem.admin_{result.status}"))


@router.message(Command("delcode"), F.from_user, IsAdmin())
async def delete_code_command(message: Message, command: CommandObject, stores: Stores) -> None:
    deleted = await stores.redeem.delete(redeem.normalized(command.args))
    await message.reply(text("redeem.deleted" if deleted else "redeem.invalid"))

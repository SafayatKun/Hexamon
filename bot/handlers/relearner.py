from html import escape

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.game import creatures, pokedex
from bot.handlers.pokemon_picker import pokemon_command
from bot.services import relearner
from bot.storage.stores import Stores
from bot.ui.texts import text

router = Router()
MAX_SHOWN = 30
REFUSALS = {
    relearner.GONE: "relearner.stale",
    relearner.IN_BATTLE: "hunt.already_in_battle",
    relearner.IN_TRADE: "trade.locked",
}


class RelearnAction(CallbackData, prefix="rl"):
    owner_id: int
    pokemon_id: str
    index: int
    forget: int = -1


def _button(label: str, owner_id: int, pokemon_id: str, index: int, forget: int = -1) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=label,
        callback_data=RelearnAction(owner_id=owner_id, pokemon_id=pokemon_id, index=index, forget=forget).pack(),
    )


def _moves_keyboard(owner_id: int, pokemon: dict, moves: list[str]) -> InlineKeyboardMarkup:
    buttons = [
        _button(pokedex.display_name(move), owner_id, str(pokemon["_id"]), index)
        for index, move in enumerate(moves[:MAX_SHOWN])
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[start:start + 2] for start in range(0, len(buttons), 2)])


def _forget_keyboard(owner_id: int, pokemon: dict, index: int) -> InlineKeyboardMarkup:
    buttons = [
        _button(pokedex.display_name(move), owner_id, str(pokemon["_id"]), index, slot)
        for slot, move in enumerate(pokemon["moves"])
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[start:start + 2] for start in range(0, len(buttons), 2)])


async def _nothing_to_relearn(pokemon: dict, trainer_id: int, stores: Stores) -> str | None:
    if relearner.relearnable(pokemon):
        return None
    return text("relearner.none", name=escape(creatures.shown_name(pokemon)))


@pokemon_command("relearner", code="rl", refuse=_nothing_to_relearn)
async def show_relearnable(message: Message, owner_id: int, pokemon: dict, quoted_id: int | None, stores: Stores) -> None:
    moves = relearner.relearnable(pokemon)
    await message.answer(
        text("relearner.choose", name=escape(creatures.shown_name(pokemon))),
        reply_markup=_moves_keyboard(owner_id, pokemon, moves),
    )


@router.callback_query(RelearnAction.filter())
async def relearn_pressed(callback: CallbackQuery, callback_data: RelearnAction, stores: Stores) -> None:
    trainer_id = callback.from_user.id
    if trainer_id != callback_data.owner_id or not isinstance(callback.message, Message):
        await callback.answer(text("common.not_your_buttons"), show_alert=True)
        return
    forget = callback_data.forget if callback_data.forget >= 0 else None
    result = await relearner.relearn(stores, trainer_id, callback_data.pokemon_id, callback_data.index, forget)
    if result.status in REFUSALS:
        await callback.answer(text(REFUSALS[result.status]), show_alert=True)
        return
    await callback.answer()
    name = escape(creatures.shown_name(result.pokemon))
    move = pokedex.display_name(result.move)
    if result.status == relearner.NEEDS_FORGET:
        body = text("relearner.forget", name=name, move=move)
        markup = _forget_keyboard(trainer_id, result.pokemon, callback_data.index)
    else:
        forgotten = pokedex.display_name(result.forgotten) if result.forgotten else None
        body = text("relearner.learned_over", name=name, move=move, old=forgotten) if forgotten else text(
            "relearner.learned", name=name, move=move
        )
        markup = None
    try:
        await callback.message.edit_text(body, reply_markup=markup)
    except TelegramBadRequest:
        await callback.message.answer(body, reply_markup=markup)

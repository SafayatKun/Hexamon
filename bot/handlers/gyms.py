from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from bot.game import gyms as rules
from bot.handlers.journey import JourneyRequired
from bot.handlers.private import private_only
from bot.services import gyms, hunting
from bot.storage.stores import Stores
from bot.ui import battle_view, gyms_view
from bot.ui.gyms_view import GymAction
from bot.ui.keyboards import expert_appeared_keyboard
from bot.ui.texts import text

router = Router()
router.message.middleware(JourneyRequired())

REFUSALS = {
    gyms.LOCKED: "gyms.locked",
    gyms.EARNED: "gyms.already_earned",
    gyms.NO_GYM: "gyms.no_gym",
    gyms.BUSY: "hunt.already_in_battle",
    gyms.EMPTY_TEAM: "hunt.empty_team",
    gyms.NOT_STARTED: "common.start_journey",
}


async def _edit(message: Message, body: str, markup) -> None:
    try:
        await message.edit_text(body, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):
            raise


@router.message(Command("gyms"), F.from_user)
@private_only("gyms")
async def gyms_command(message: Message, stores: Stores) -> None:
    view = await gyms.overview(stores, message.from_user.id)
    if view is None:
        await message.reply(text("common.start_journey"))
        return
    await message.reply(gyms_view.overview_text(view), reply_markup=gyms_view.overview_keyboard(message.from_user.id, view))


@router.callback_query(GymAction.filter())
async def gym_pressed(callback: CallbackQuery, callback_data: GymAction, stores: Stores) -> None:
    trainer_id = callback.from_user.id
    if trainer_id != callback_data.owner_id or not isinstance(callback.message, Message):
        await callback.answer(text("common.not_your_buttons"), show_alert=True)
        return
    if callback_data.action == "close":
        await callback.answer()
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            pass
        return
    view = await gyms.overview(stores, trainer_id)
    if view is None:
        await callback.answer(text("common.start_journey"), show_alert=True)
        return
    gym = rules.gym_at(view.region, callback_data.number)
    if callback_data.action == "battle" and gym is not None:
        await _start_battle(callback, stores, callback_data.number)
        return
    await callback.answer()
    if callback_data.action == "gym" and gym is not None:
        await _edit(callback.message, gyms_view.gym_text(view, gym), gyms_view.gym_keyboard(trainer_id, view, gym))
    else:
        await _edit(callback.message, gyms_view.overview_text(view), gyms_view.overview_keyboard(trainer_id, view))


async def _start_battle(callback: CallbackQuery, stores: Stores, number: int) -> None:
    trainer_id = callback.from_user.id
    challenge = await gyms.challenge(stores, trainer_id, number)
    if challenge.status == gyms.BROKEN_RULES:
        await callback.answer(gyms_view.problems_text(challenge.problems), show_alert=True)
        return
    if challenge.status != gyms.READY:
        await callback.answer(text(REFUSALS[challenge.status]), show_alert=True)
        return
    await callback.answer()
    encounter = challenge.encounter
    sent = await callback.message.answer(
        battle_view.expert_text(encounter, "challenge"),
        reply_markup=expert_appeared_keyboard(trainer_id, encounter["id"]),
    )
    await hunting.remember_message(stores, trainer_id, encounter["id"], sent.chat.id, sent.message_id)

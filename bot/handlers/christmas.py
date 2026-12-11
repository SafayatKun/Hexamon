from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from bot.game import christmas as rules
from bot.game import creatures, pokedex
from bot.handlers.journey import JourneyRequired
from bot.handlers.pokemon_picker import pokemon_command
from bot.services import christmas as event
from bot.services import evolving
from bot.storage.stores import Stores
from bot.ui import christmas_view
from bot.ui.christmas_view import ChristmasAction, WishAction
from bot.ui.texts import text

router = Router()
router.message.middleware(JourneyRequired())


async def _edit(message: Message, body: str, markup) -> None:
    try:
        await message.edit_text(body, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):
            raise


async def _menu(stores: Stores, trainer_id: int) -> tuple[str, object] | None:
    status = await event.status(stores, trainer_id)
    if status is None:
        return None
    return christmas_view.menu_text(status), christmas_view.menu_keyboard(trainer_id, status)


async def _bless(message: Message, stores: Stores) -> None:
    receiver = message.reply_to_message.from_user
    if receiver.is_bot:
        await message.reply(text("christmas.bless_bot"))
        return
    outcome = await event.bless(stores, message.from_user.id, receiver.id)
    key = {
        event.DONE: "christmas.blessed",
        event.SELF: "christmas.bless_self",
        event.LIMIT: "christmas.bless_limit",
        event.CLOSED: "christmas.closed",
        event.NOT_STARTED: "christmas.bless_not_started",
    }[outcome.status]
    await message.reply(text(key, name=escape(receiver.first_name), limit=rules.BLESSINGS_PER_DAY))


@router.message(Command("christmas"), F.from_user)
async def christmas_command(message: Message, stores: Stores) -> None:
    replied = message.reply_to_message
    if replied and replied.from_user and not replied.forum_topic_created:
        await _bless(message, stores)
        return
    if not rules.is_running(rules.now()):
        await message.reply(text("christmas.closed"))
        return
    menu = await _menu(stores, message.from_user.id)
    if menu is None:
        await message.reply(text("common.start_journey"))
        return
    body, markup = menu
    await message.reply(body, reply_markup=markup)


@router.message(Command("christmasinfo"), F.from_user)
async def christmas_info_command(message: Message) -> None:
    moment = rules.now()
    state = "christmas.state_running" if rules.is_running(moment) else "christmas.state_over"
    await message.reply(text("christmas.info", state=text(state)))


@router.message(Command("use"), F.from_user)
async def use_command(message: Message, command: CommandObject, stores: Stores) -> None:
    item = (command.args or "").strip().casefold()
    if item == "snowball":
        await message.reply(await _open_snowball(stores, message.from_user.id))
    elif item.startswith("wish"):
        await message.reply(text("christmas.wish_usage"))
    else:
        await message.reply(text("christmas.use_usage"))


async def _open_snowball(stores: Stores, trainer_id: int) -> str:
    outcome = await event.open_snowball(stores, trainer_id)
    if outcome.status == event.NOT_ENOUGH:
        return text("christmas.no_snowball")
    if outcome.status == event.NOT_STARTED:
        return text("common.start_journey")
    return text("christmas.snowball_opened", reward=christmas_view.snowball_text(outcome.reward))


def _give_reply(outcome: event.Outcome) -> str:
    return {
        event.DONE: text("christmas.given", count=outcome.amount),
        event.NOTHING: text("christmas.nothing_to_give"),
        event.BUSY: text("christmas.busy"),
        event.CLOSED: text("christmas.swarm_over"),
        event.NOT_STARTED: text("common.start_journey"),
    }[outcome.status]


def _claim_reply(outcome: event.Outcome) -> str:
    return {
        event.DONE: text("christmas.claimed", count=outcome.amount),
        event.NOTHING: text("christmas.nothing_to_claim", per=rules.GIVEN_PER_SNOWBALL, cap=rules.SNOWBALL_CAP),
        event.BUSY: text("christmas.busy"),
        event.NOT_STARTED: text("common.start_journey"),
    }[outcome.status]


def _buy_reply(outcome: event.Outcome) -> str:
    return {
        event.DONE: text("christmas.bought"),
        event.NOT_ENOUGH: text("christmas.cannot_afford"),
        event.LIMIT: text("christmas.snowball_cap", cap=rules.SNOWBALL_CAP),
        event.CLOSED: text("christmas.closed"),
        event.NOTHING: text("christmas.busy"),
        event.NOT_STARTED: text("common.start_journey"),
    }[outcome.status]


def _tree_reply(outcome: event.Outcome) -> str:
    if outcome.status == event.DONE:
        return christmas_view.tree_reward_text(outcome.gains)
    return text(
        {
            event.CLOSED: "christmas.tree_closed",
            event.NOTHING: "christmas.tree_nothing",
            event.CLAIMED: "christmas.tree_claimed",
            event.NOT_STARTED: "common.start_journey",
        }[outcome.status]
    )


@router.callback_query(ChristmasAction.filter())
async def christmas_pressed(callback: CallbackQuery, callback_data: ChristmasAction, stores: Stores) -> None:
    trainer_id = callback.from_user.id
    if trainer_id != callback_data.owner_id or not isinstance(callback.message, Message):
        await callback.answer(text("common.not_your_buttons"), show_alert=True)
        return
    action = callback_data.action
    if action == "guide":
        await callback.answer()
        await _edit(callback.message, text("christmas.guide"), christmas_view.back_keyboard(trainer_id))
        return
    if action == "buckets":
        status = await event.status(stores, trainer_id)
        await callback.answer()
        if status:
            await _edit(callback.message, christmas_view.buckets_text(status), christmas_view.buckets_keyboard(trainer_id))
        return
    notice = None
    if action == "give":
        notice = _give_reply(await event.give_swarm_pokemon(stores, trainer_id))
    elif action == "claim":
        notice = _claim_reply(await event.claim_snowballs(stores, trainer_id))
    elif action == "open":
        notice = await _open_snowball(stores, trainer_id)
    elif action == "buy":
        notice = _buy_reply(await event.buy_bucket(stores, trainer_id, callback_data.key))
    elif action == "tree":
        notice = _tree_reply(await event.claim_tree_reward(stores, trainer_id))
    await callback.answer()
    if notice:
        await callback.message.answer(notice)
    if action == "buy":
        status = await event.status(stores, trainer_id)
        if status:
            await _edit(callback.message, christmas_view.buckets_text(status), christmas_view.buckets_keyboard(trainer_id))
        return
    menu = await _menu(stores, trainer_id)
    if menu:
        await _edit(callback.message, *menu)


async def _cannot_wish(pokemon: dict, trainer_id: int, stores: Stores) -> str | None:
    name = escape(creatures.shown_name(pokemon))
    if not rules.can_wish(pokemon["dex_id"]):
        return text("christmas.wish_no_branch", name=name)
    if not rules.ready_wish_targets(pokemon):
        return text("evolve.not_yet", name=name)
    return None


@pokemon_command("wish", code="wi", refuse=_cannot_wish)
async def ask_wish(message: Message, owner_id: int, pokemon: dict, quoted_id: int | None, stores: Stores) -> None:
    targets = rules.ready_wish_targets(pokemon)
    await message.answer(
        text("christmas.wish_choose", name=escape(creatures.shown_name(pokemon))),
        reply_markup=christmas_view.wish_keyboard(owner_id, pokemon, targets),
    )


WISH_REFUSALS = {
    event.NOT_ENOUGH: "christmas.no_wish",
    evolving.IN_BATTLE: "hunt.already_in_battle",
    evolving.IN_TRADE: "trade.locked",
    evolving.GONE: "evolve.stale",
    evolving.FAILED: "evolve.failed",
    evolving.NOT_YET: "evolve.not_yet",
    evolving.NEVER: "evolve.never",
}


@router.callback_query(WishAction.filter())
async def wish_pressed(callback: CallbackQuery, callback_data: WishAction, stores: Stores) -> None:
    trainer_id = callback.from_user.id
    if trainer_id != callback_data.owner_id or not isinstance(callback.message, Message):
        await callback.answer(text("common.not_your_buttons"), show_alert=True)
        return
    await callback.answer()
    result = await event.use_wish(
        stores, trainer_id, callback_data.pokemon_id, callback_data.dex_id, callback_data.target
    )
    if result.status == evolving.EVOLVED:
        body = text(
            "christmas.wish_done",
            name=escape(creatures.shown_name(result.pokemon)),
            target=pokedex.species_name(result.new_dex_id),
        )
    else:
        name = escape(creatures.shown_name(result.pokemon)) if result.pokemon else ""
        body = text(WISH_REFUSALS[result.status], name=name)
    await _edit(callback.message, body, None)

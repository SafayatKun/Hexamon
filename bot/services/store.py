from dataclasses import dataclass
from datetime import datetime, timezone

from bot.game import inventory as inventory_rules
from bot.game import zmoves
from bot.game import store as rules
from bot.game.encounters import BATTLE_IDLE_SECONDS
from bot.storage.stores import Stores

DONE = "done"
BAD_FORMAT = "bad_format"
NO_MONEY = "no_money"
NOT_ENOUGH = "not_enough"
KEY_ITEM_NOT_OWNED = "key_item_not_owned"
KEY_ITEM_LOCKED = "key_item_locked"
CRYSTAL_NOT_OWNED = "crystal_not_owned"


@dataclass
class Order:
    status: str
    good: rules.Good | None = None
    amount: int = 0
    total: int = 0


async def available_tms(stores: Stores, trainer_id: int) -> list[int]:
    trainer = await stores.trainers.get(trainer_id) or {}
    return rules.available_tms(trainer_id, trainer, datetime.now(timezone.utc).date())


async def _buy_key_item(stores: Stores, trainer_id: int, good: rules.Good, amount: int) -> Order:
    if amount != 1:
        return Order(f"{good.key}_single")
    trainer = await stores.trainers.get(trainer_id) or {}
    if not rules.can_buy(good, trainer.get("exp_points", 0)):
        return Order(f"{good.key}_locked")
    cost = rules.price_of(good.price_key)
    if await stores.trainers.buy_key_item(trainer_id, good.field, cost):
        return Order(DONE, good, amount, cost)
    owned = await stores.trainers.has_key_item(trainer_id, good.field)
    return Order(f"{good.key}_owned" if owned else NO_MONEY)


async def buy(stores: Stores, trainer_id: int, args: str | None) -> Order:
    order = rules.parse_order(args)
    if order is None:
        return Order(BAD_FORMAT)
    good, amount = order
    if good.key in rules.KEY_PURCHASES:
        return await _buy_key_item(stores, trainer_id, good, amount)
    cost = rules.price_of(good.price_key) * amount
    if not await stores.trainers.buy_goods(trainer_id, good.field, amount, cost):
        return Order(NO_MONEY)
    return Order(DONE, good, amount, cost)


async def owned_key_items(stores: Stores, trainer_id: int) -> list[str]:
    trainer = await stores.trainers.get(trainer_id) or {}
    return inventory_rules.sorted_stones(trainer.get("mega_stones", []))


async def sell_key_item(stores: Stores, trainer_id: int, stone: str) -> str:
    price = rules.key_item_price()
    if await stores.trainers.sell_stone(trainer_id, stone, price, BATTLE_IDLE_SECONDS):
        return DONE
    if stone not in await owned_key_items(stores, trainer_id):
        return KEY_ITEM_NOT_OWNED
    return KEY_ITEM_LOCKED


async def sell_crystal(stores: Stores, trainer_id: int, crystal: str) -> str:
    if await stores.trainers.sell_crystal(trainer_id, crystal, zmoves.CRYSTAL_SELL_PRICE, BATTLE_IDLE_SECONDS):
        return DONE
    trainer = await stores.trainers.get(trainer_id) or {}
    return KEY_ITEM_LOCKED if crystal in trainer.get("z_crystals", []) else CRYSTAL_NOT_OWNED


async def sell(stores: Stores, trainer_id: int, args: str | None) -> Order:
    order = rules.parse_order(args)
    if order is None:
        return Order(BAD_FORMAT)
    good, amount = order
    if good.key in rules.KEY_PURCHASES:
        return Order(f"{good.key}_no_sell")
    gain = rules.sell_price_of(good) * amount
    if not await stores.trainers.sell_goods(trainer_id, good.field, amount, gain):
        return Order(NOT_ENOUGH)
    return Order(DONE, good, amount, gain)

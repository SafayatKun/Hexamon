from dataclasses import dataclass

from bot.game import store as store_rules
from bot.storage.stores import Stores

DONE = "done"
INVALID = "invalid"
USED = "used"
NOT_STARTED = "not_started"
BAD_FORMAT = "bad_format"
EXISTS = "exists"
MONEY = "money"
UNLIMITED = 1_000_000_000


@dataclass
class Redeemed:
    status: str
    field: str = ""
    amount: int = 0


def normalized(code: str | None) -> str:
    return (code or "").strip().upper()


def parse_reward(words: list[str]) -> tuple[str, int] | None:
    """'money 5000', 'ultra 10', 'candy 3' and so on; same item names as /buy."""
    if len(words) == 2 and words[0].casefold() == MONEY and words[1].isdecimal():
        return MONEY, int(words[1])
    order = store_rules.parse_order(" ".join(words))
    if order is None or order[0].key in store_rules.KEY_PURCHASES:
        return None
    return order[0].field, order[1]


async def create(stores: Stores, admin_id: int, args: str | None) -> Redeemed:
    words = (args or "").split()
    if len(words) < 3:
        return Redeemed(BAD_FORMAT)
    code, rest = normalized(words[0]), words[1:]
    uses = UNLIMITED
    if len(rest) >= 3 and rest[-1].isdecimal():
        uses, rest = int(rest[-1]), rest[:-1]
    reward = parse_reward(rest)
    if reward is None or uses < 1:
        return Redeemed(BAD_FORMAT)
    field, amount = reward
    if not await stores.redeem.create(code, field, amount, uses, admin_id):
        return Redeemed(EXISTS)
    return Redeemed(DONE, field, amount)


async def redeem(stores: Stores, trainer_id: int, args: str | None) -> Redeemed:
    code = normalized(args)
    if not code:
        return Redeemed(BAD_FORMAT)
    trainer = await stores.trainers.get(trainer_id)
    if not trainer or trainer.get("first_partner_id") is None:
        return Redeemed(NOT_STARTED)
    claimed = await stores.redeem.claim(code, trainer_id)
    if claimed is None:
        existing = await stores.redeem.get(code)
        return Redeemed(USED if existing and trainer_id in existing["redeemed_by"] else INVALID)
    if not await stores.redeem.give(trainer_id, claimed["field"], claimed["amount"]):
        await stores.redeem.unclaim(code, trainer_id)
        return Redeemed(INVALID)
    return Redeemed(DONE, claimed["field"], claimed["amount"])

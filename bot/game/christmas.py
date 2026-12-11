"""Rules of the Christmas event: dates, swarms, Santa, snowballs, buckets and the community tree."""
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from random import Random

from bot.data import catalog
from bot.game import creatures, encounters, evolution, pokedex

YEAR = 2026
STARTS = datetime(YEAR, 12, 1, tzinfo=timezone.utc)
SWARMS_END = datetime(YEAR, 12, 26, tzinfo=timezone.utc)
EVENT_ENDS = datetime(YEAR, 12, 31, tzinfo=timezone.utc)
TREE_ID = f"tree-{YEAR}"

SWARM_MINUTES = 30
SWARM_ODDS = 6
SANTA_ODDS = 120
GIFT_BOXES_PER_DAY = 2
BLESSINGS_PER_DAY = 3
GIVEN_PER_SNOWBALL = 6
SNOWBALL_CAP = 15
GIVE_BATCH = 100
TREE_GOAL = 25_000
TREE_EXP_PER_POKEMON = 1
SANTA_WIN_REWARD = 300

FESTIVE_TYPES = {"ice"}
FESTIVE_EXTRAS = (225, 234, 143, 124, 238, 459, 460, 582, 583, 584, 613, 614, 712, 713, 872, 873, 875)
SANTA_POOL = (225, 234, 124, 460, 473, 478, 584, 614, 713, 873, 875, 362, 365, 91, 131, 144)

SOCKS = "socks"
CANES = "canes"
BOXES = "boxes"
CURRENCIES = (SOCKS, CANES, BOXES)


def now() -> datetime:
    return datetime.now(timezone.utc)


def is_running(moment: datetime) -> bool:
    return STARTS <= moment < EVENT_ENDS


def swarms_running(moment: datetime) -> bool:
    return STARTS <= moment < SWARMS_END


def day_key(moment: datetime) -> str:
    return moment.date().isoformat()


@lru_cache(maxsize=None)
def swarm_pool() -> tuple[int, ...]:
    regular = set(encounters.regular_spawns())
    festive = {
        dex_id
        for dex_id in regular
        if FESTIVE_TYPES.intersection(pokedex.entry(dex_id)["types"])
    }
    return tuple(sorted(festive | {dex_id for dex_id in FESTIVE_EXTRAS if dex_id in regular}))


def _slot(moment: datetime) -> int:
    return int(moment.timestamp()) // (SWARM_MINUTES * 60)


def swarm_species(moment: datetime) -> int:
    return Random(f"swarm:{YEAR}:{_slot(moment)}").choice(swarm_pool())


def next_swarm_in(moment: datetime) -> timedelta:
    ends = datetime.fromtimestamp((_slot(moment) + 1) * SWARM_MINUTES * 60, timezone.utc)
    return ends - moment


def roll_swarm(moment: datetime) -> dict | None:
    if not swarms_running(moment) or random.randint(1, SWARM_ODDS) != 1:
        return None
    dex_id = swarm_species(moment)
    level_range = pokedex.entry(dex_id)["wild_range"]
    level = random.randint(level_range["min"], level_range["max"])
    return {**creatures.with_shiny_roll(creatures.new_pokemon(dex_id, level)), "swarm": True}


def gift_boxes_today(event: dict, moment: datetime) -> int:
    return event.get("boxes_today", 0) if event.get("boxes_day") == day_key(moment) else 0


def roll_santa(event: dict, moment: datetime) -> bool:
    if not is_running(moment) or gift_boxes_today(event, moment) >= GIFT_BOXES_PER_DAY:
        return False
    return random.randint(1, SANTA_ODDS) == 1


def santa_team(members: list[dict]) -> list[dict]:
    picks = random.sample(SANTA_POOL, len(members))
    return [
        {**creatures.new_pokemon(dex_id, member["level"]), "ivs": member["ivs"], "evs": creatures.evs_of(member)}
        for dex_id, member in zip(picks, members)
    ]


def blessings_sent_today(event: dict, moment: datetime) -> int:
    return event.get("blessed_today", 0) if event.get("bless_day") == day_key(moment) else 0


def snowballs_to_claim(event: dict) -> int:
    earned = event.get("given", 0) // GIVEN_PER_SNOWBALL - event.get("snowballs_earned", 0)
    room = SNOWBALL_CAP - event.get("snowballs", 0)
    return max(0, min(earned, room))


@dataclass(frozen=True)
class Reward:
    kind: str
    field: str = ""
    amount: int = 0
    dex_id: int = 0
    level: int = 0


SNOWBALL_TABLE = (
    (34, "money"),
    (20, "balls"),
    (14, "tm"),
    (12, "candy"),
    (10, "wish"),
    (6, "egg"),
    (4, "pokemon"),
)


def snowball_reward() -> Reward:
    kind = random.choices([kind for _, kind in SNOWBALL_TABLE], [weight for weight, _ in SNOWBALL_TABLE])[0]
    if kind == "money":
        return Reward("money", "money", random.choice((1000, 1500, 2000, 3000)))
    if kind == "balls":
        ball, amount = random.choice((("great", 10), ("ultra", 5), ("quick", 5), ("net", 5)))
        return Reward("balls", f"balls.{ball}", amount)
    if kind == "tm":
        return Reward("tm", f"tms.{random.choice(list(catalog.load('technical_machines')))}", 1)
    if kind == "candy":
        return Reward("candy", "items.rare_candy", random.randint(1, 3))
    if kind == "wish":
        return Reward("wish", "christmas.wishes", 1)
    if kind == "egg":
        return Reward("egg")
    dex_id = random.choice(swarm_pool())
    return Reward("pokemon", dex_id=dex_id, level=random.randint(25, 40))


@dataclass(frozen=True)
class Bucket:
    key: str
    currency: str
    price: int
    field: str
    amount: int


BUCKETS = (
    Bucket("ultra", SOCKS, 10, "balls.ultra", 5),
    Bucket("candy", SOCKS, 25, "items.rare_candy", 3),
    Bucket("vitamin", SOCKS, 15, "items.vitamin", 3),
    Bucket("money", CANES, 3, "money", 2500),
    Bucket("boost", CANES, 6, "items.boost", 1),
    Bucket("snowball", BOXES, 1, "christmas.snowballs", 2),
    Bucket("master", BOXES, 4, "balls.master", 1),
)


def bucket_named(key: str) -> Bucket | None:
    return next((bucket for bucket in BUCKETS if bucket.key == key), None)


def tree_percent(tree_exp: int) -> float:
    return min(100.0, 100 * tree_exp / TREE_GOAL)


def contribution_percent(given: int, tree_exp: int) -> float:
    return 100 * given * TREE_EXP_PER_POKEMON / tree_exp if tree_exp else 0.0


TREE_BIG_SHARE = 1.0


def tree_reward(given: int, tree_exp: int) -> dict[str, int]:
    """Items each giver gets once the tree closes; bigger givers get more."""
    if given <= 0:
        return {}
    reward = {"items.rare_candy": 3, "balls.ultra": 10, "money": 3000}
    if given >= 60:
        reward["items.rare_candy"] += 5
        reward["christmas.snowballs"] = 2
    if contribution_percent(given, tree_exp) >= TREE_BIG_SHARE:
        reward["balls.master"] = 1
    return reward


def tree_reward_open(moment: datetime) -> bool:
    return SWARMS_END <= moment < EVENT_ENDS


def can_wish(dex_id: int) -> bool:
    return len(evolution.branches_of(dex_id)) > 1


def ready_wish_targets(pokemon: dict) -> list[int]:
    return [target for target in evolution.branches_of(pokemon["dex_id"]) if evolution.ready_branch(pokemon, target)]

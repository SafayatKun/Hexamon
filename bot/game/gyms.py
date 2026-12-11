"""Gym rules: leaders per region, level caps, gym trainers and badges."""
import random
from dataclasses import dataclass
from functools import lru_cache
from random import Random

from bot.data import catalog
from bot.game import creatures, encounters, evolution, pokedex

GYM_COUNT = 8
BASE_CAP = 10
CAP_STEP = 10
TRAINER_REWARD = 150
LEADER_REWARD = 1000
TRAINER_CLASSES = ("Youngster", "Lass", "Camper", "Picnicker", "Ace Trainer", "Hiker", "Swimmer", "Psychic", "Black Belt", "Beauty")
TRAINER_NAMES = (
    "Sean", "Mia", "Leo", "Ivy", "Owen", "Ruby", "Finn", "Nora", "Theo", "Lila",
    "Jude", "Cleo", "Remy", "Tess", "Axel", "Maya", "Hugo", "Zara", "Ezra", "Luna",
)


@dataclass(frozen=True)
class Gym:
    region: str
    number: int
    leader: str
    type: str
    badge: str

    @property
    def key(self) -> str:
        return badge_key(self.region, self.number)

    @property
    def level_cap(self) -> int:
        return level_cap(self.number)

    @property
    def trainer_count(self) -> int:
        return 1 + (self.number + 1) // 2


def badge_key(region: str, number: int) -> str:
    return f"{region}-{number}"


def level_cap(number: int) -> int:
    return BASE_CAP + CAP_STEP * number


def gyms_of(region: str) -> list[Gym]:
    data = catalog.load("gyms").get(region, [])
    return [Gym(region, number, **gym) for number, gym in enumerate(data, start=1)]


def gym_at(region: str, number: int) -> Gym | None:
    gyms = gyms_of(region)
    return gyms[number - 1] if 1 <= number <= len(gyms) else None


def earned_numbers(badges: list[str], region: str) -> list[int]:
    return sorted(int(key.split("-")[1]) for key in badges if key.startswith(f"{region}-"))


def next_gym_number(badges: list[str], region: str) -> int:
    earned = set(earned_numbers(badges, region))
    return next((number for number in range(1, GYM_COUNT + 1) if number not in earned), GYM_COUNT + 1)


def is_unlocked(badges: list[str], gym: Gym) -> bool:
    return gym.number <= next_gym_number(badges, gym.region)


def obedience_cap(badges: list[str], region: str) -> int:
    """Highest level that obeys in this region's gyms: the cap of the next gym to beat."""
    return level_cap(min(next_gym_number(badges, region), GYM_COUNT))


def is_banned(dex_id: int) -> bool:
    data = pokedex.entry(dex_id)
    return bool(data.get("is_legendary") or data.get("is_mythical") or dex_id in encounters.ULTRA_BEAST_RATE_IDS)


def team_problems(members: list[dict], gym: Gym) -> list[dict]:
    return [member for member in members if member["level"] > gym.level_cap or is_banned(member["dex_id"])]


def opponent_name(gym: Gym, stage: int) -> str:
    if stage >= gym.trainer_count:
        return gym.leader
    picker = Random(f"{gym.key}:{stage}")
    return f"{picker.choice(TRAINER_CLASSES)} {picker.choice(TRAINER_NAMES)}"


@lru_cache(maxsize=None)
def _type_pool(type_name: str) -> tuple[int, ...]:
    return tuple(
        dex_id
        for dex_id in encounters.regular_spawns()
        if type_name in pokedex.entry(dex_id)["types"] and not is_banned(dex_id)
    )


def _fits(dex_id: int, level: int) -> bool:
    return evolution.reached_at(dex_id) <= level


def _base_total(dex_id: int) -> int:
    return sum(pokedex.entry(dex_id)["stats"].values())


def _pick(type_name: str, level: int, strongest: bool, used: set[int]) -> int:
    pool = [dex_id for dex_id in _type_pool(type_name) if _fits(dex_id, level) and dex_id not in used]
    pool = pool or [dex_id for dex_id in _type_pool(type_name) if dex_id not in used] or list(_type_pool(type_name))
    pool.sort(key=_base_total)
    half = pool[len(pool) // 2:] if strongest else pool[: max(1, len(pool) // 2 + 1)]
    return random.choice(half)


def team_size(gym: Gym, leader: bool) -> int:
    if leader:
        return min(6, 2 + gym.number // 2)
    return 2 if gym.number <= 3 else 3


def rival_team(gym: Gym, stage: int) -> list[dict]:
    leader = stage >= gym.trainer_count
    cap = gym.level_cap
    used: set[int] = set()
    team = []
    for slot in range(team_size(gym, leader)):
        level = cap - random.randint(0, 2) if leader else cap - random.randint(3, 8)
        dex_id = _pick(gym.type, level, strongest=leader and slot >= 1, used=used)
        used.add(dex_id)
        team.append(creatures.new_pokemon(dex_id, max(2, level)))
    return team


def reward_for(gym: Gym, leader: bool) -> int:
    return (LEADER_REWARD if leader else TRAINER_REWARD) * gym.number

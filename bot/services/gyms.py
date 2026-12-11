from dataclasses import dataclass

from bot.game import encounters, expert_trainers, zmoves
from bot.game import gyms as rules
from bot.storage.pokemon import new_id
from bot.storage.stores import Stores

READY = "ready"
LOCKED = "locked"
EARNED = "earned"
NO_GYM = "no_gym"
BROKEN_RULES = "broken_rules"
BUSY = "busy"
NOT_STARTED = "not_started"
EMPTY_TEAM = "empty_team"

TRAINER_BEATEN = "trainer"
BADGE_EARNED = "badge"


@dataclass
class Overview:
    region: str
    gyms: list[rules.Gym]
    badges: list[str]
    progress: dict[str, int]

    @property
    def earned(self) -> list[int]:
        return rules.earned_numbers(self.badges, self.region)

    @property
    def next_number(self) -> int:
        return rules.next_gym_number(self.badges, self.region)

    @property
    def obedience(self) -> int:
        return rules.obedience_cap(self.badges, self.region)

    def stage_of(self, gym: rules.Gym) -> int:
        return self.progress.get(gym.key, 0)


@dataclass
class Challenge:
    status: str
    gym: rules.Gym | None = None
    encounter: dict | None = None
    problems: list[dict] | None = None


def _overview(trainer: dict) -> Overview:
    region = trainer["region"].lower()
    return Overview(region, rules.gyms_of(region), trainer.get("badges", []), trainer.get("gym_progress", {}))


async def overview(stores: Stores, trainer_id: int) -> Overview | None:
    trainer = await stores.trainers.get(trainer_id)
    if not trainer or trainer.get("first_partner_id") is None:
        return None
    return _overview(trainer)


async def _active_members(stores: Stores, trainer: dict) -> list[dict]:
    team_ids = trainer["teams"][str(trainer["active_team"])]
    found = await stores.pokemon.by_ids(trainer["_id"], team_ids)
    return [found[member_id] for member_id in team_ids if member_id in found]


async def challenge(stores: Stores, trainer_id: int, number: int) -> Challenge:
    trainer = await stores.trainers.get(trainer_id)
    if not trainer or trainer.get("first_partner_id") is None:
        return Challenge(NOT_STARTED)
    view = _overview(trainer)
    gym = rules.gym_at(view.region, number)
    if gym is None:
        return Challenge(NO_GYM)
    if gym.key in view.badges:
        return Challenge(EARNED, gym)
    if not rules.is_unlocked(view.badges, gym):
        return Challenge(LOCKED, gym)
    members = await _active_members(stores, trainer)
    if not members:
        return Challenge(EMPTY_TEAM, gym)
    problems = rules.team_problems(members, gym)
    if problems:
        return Challenge(BROKEN_RULES, gym, problems=problems)
    stage = view.stage_of(gym)
    encounter = {
        **expert_trainers.new_encounter(new_id()),
        "gym": {
            "region": gym.region,
            "number": gym.number,
            "stage": stage,
            "opponent": rules.opponent_name(gym, stage),
            "leader": stage >= gym.trainer_count,
        },
    }
    started = await stores.trainers.start_expert_encounter(trainer_id, encounter, encounters.BATTLE_IDLE_SECONDS)
    return Challenge(READY, gym, encounter) if started else Challenge(BUSY, gym)


def gym_of(encounter: dict) -> rules.Gym | None:
    details = encounter.get("gym")
    return rules.gym_at(details["region"], details["number"]) if details else None


def battle_problems(encounter: dict, members: list[dict]) -> list[dict]:
    gym = gym_of(encounter)
    return rules.team_problems(members, gym) if gym else []


def rivals_for(encounter: dict) -> list[dict]:
    return rules.rival_team(gym_of(encounter), encounter["gym"]["stage"])


def win_reward(encounter: dict) -> int:
    return rules.reward_for(gym_of(encounter), encounter["gym"]["leader"])


async def record_win(stores: Stores, trainer_id: int, encounter: dict) -> str | None:
    gym = gym_of(encounter)
    if gym is None:
        return None
    if encounter["gym"]["leader"]:
        earned = await stores.gyms.earn_badge(trainer_id, gym.key, zmoves.type_crystal(gym.type))
        return BADGE_EARNED if earned else None
    beaten = await stores.gyms.beat_trainer(trainer_id, gym.key, encounter["gym"]["stage"])
    return TRAINER_BEATEN if beaten else None

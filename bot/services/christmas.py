from dataclasses import dataclass
from datetime import datetime, timedelta

from bot.game import christmas as rules
from bot.game import creatures, eggs, teams
from bot.game.encounters import BATTLE_IDLE_SECONDS
from bot.game.teams import team_numbers
from bot.services import evolving
from bot.services.settling import settle_pending
from bot.storage.pokemon import as_document, new_id
from bot.storage.stores import Stores

DONE = "done"
CLOSED = "closed"
NOT_STARTED = "not_started"
NOTHING = "nothing"
BUSY = "busy"
NOT_ENOUGH = "not_enough"
LIMIT = "limit"
SELF = "self"
CLAIMED = "claimed"


@dataclass
class Status:
    event: dict
    tree_exp: int
    moment: datetime

    @property
    def tree_percent(self) -> float:
        return rules.tree_percent(self.tree_exp)

    @property
    def contribution(self) -> float:
        return rules.contribution_percent(self.event.get("given", 0), self.tree_exp)

    @property
    def next_swarm(self) -> timedelta | None:
        return rules.next_swarm_in(self.moment) if rules.swarms_running(self.moment) else None

    @property
    def snowballs_ready(self) -> int:
        return rules.snowballs_to_claim(self.event)


@dataclass
class Outcome:
    status: str
    amount: int = 0
    reward: rules.Reward | None = None
    gains: dict | None = None


async def _started_trainer(stores: Stores, trainer_id: int) -> dict | None:
    trainer = await stores.trainers.get(trainer_id)
    return trainer if trainer and trainer.get("first_partner_id") is not None else None


async def status(stores: Stores, trainer_id: int) -> Status | None:
    trainer = await _started_trainer(stores, trainer_id)
    if trainer is None:
        return None
    return Status(trainer.get("christmas", {}), await stores.christmas.tree_exp(rules.TREE_ID), rules.now())


async def give_swarm_pokemon(stores: Stores, trainer_id: int) -> Outcome:
    moment = rules.now()
    if not rules.swarms_running(moment):
        return Outcome(CLOSED)
    trainer = await _started_trainer(stores, trainer_id)
    if trainer is None:
        return Outcome(NOT_STARTED)
    await settle_pending(stores, trainer_id, trainer)
    team_ids = [member for number in team_numbers() for member in trainer.get("teams", {}).get(str(number), [])]
    candidates = await stores.christmas.swarm_ids(trainer_id, team_ids, rules.GIVE_BATCH)
    if not candidates:
        return Outcome(NOTHING)
    given = 0
    for pokemon_id in candidates:
        if not await stores.trainers.begin_release(trainer_id, pokemon_id, list(team_numbers()), BATTLE_IDLE_SECONDS):
            break
        deleted = await stores.pokemon.delete(trainer_id, pokemon_id)
        await stores.trainers.finish_release(trainer_id, pokemon_id, counted=deleted is not None)
        given += deleted is not None
    if given:
        await stores.christmas.record_given(trainer_id, given)
        await stores.christmas.grow_tree(rules.TREE_ID, given * rules.TREE_EXP_PER_POKEMON)
    return Outcome(DONE, given) if given else Outcome(BUSY)


async def claim_snowballs(stores: Stores, trainer_id: int) -> Outcome:
    trainer = await _started_trainer(stores, trainer_id)
    if trainer is None:
        return Outcome(NOT_STARTED)
    event = trainer.get("christmas", {})
    count = rules.snowballs_to_claim(event)
    if count == 0:
        return Outcome(NOTHING)
    if not await stores.christmas.claim_snowballs(trainer_id, event, count):
        return Outcome(BUSY)
    return Outcome(DONE, count)


async def open_snowball(stores: Stores, trainer_id: int) -> Outcome:
    trainer = await _started_trainer(stores, trainer_id)
    if trainer is None:
        return Outcome(NOT_STARTED)
    reward = rules.snowball_reward()
    gains = {reward.field: reward.amount} if reward.field else {}
    if not await stores.christmas.spend(trainer_id, "christmas.snowballs", 1, gains):
        return Outcome(NOT_ENOUGH)
    if reward.kind == "egg":
        await stores.trainers.admin_add_eggs(trainer_id, [eggs.new_egg(new_id(), rules.now())])
    elif reward.kind == "pokemon":
        creature = creatures.with_sort_fields(
            creatures.with_shiny_roll(creatures.new_pokemon(reward.dex_id, reward.level))
        )
        document = as_document(trainer_id, new_id(), creature)
        active = trainer["active_team"]
        has_room = len(trainer["teams"][str(active)]) < teams.TEAM_SIZE
        await stores.trainers.admin_add_pokemon(trainer_id, document, active if has_room else None)
        await settle_pending(stores, trainer_id)
    return Outcome(DONE, reward=reward)


async def buy_bucket(stores: Stores, trainer_id: int, key: str) -> Outcome:
    bucket = rules.bucket_named(key)
    if bucket is None:
        return Outcome(NOTHING)
    if not rules.is_running(rules.now()):
        return Outcome(CLOSED)
    if await _started_trainer(stores, trainer_id) is None:
        return Outcome(NOT_STARTED)
    if bucket.field == "christmas.snowballs":
        trainer = await stores.trainers.get(trainer_id)
        if trainer.get("christmas", {}).get("snowballs", 0) + bucket.amount > rules.SNOWBALL_CAP:
            return Outcome(LIMIT)
    bought = await stores.christmas.spend(
        trainer_id, f"christmas.{bucket.currency}", bucket.price, {bucket.field: bucket.amount}
    )
    return Outcome(DONE, bucket.amount) if bought else Outcome(NOT_ENOUGH)


async def bless(stores: Stores, sender_id: int, receiver_id: int) -> Outcome:
    moment = rules.now()
    if not rules.is_running(moment):
        return Outcome(CLOSED)
    if sender_id == receiver_id:
        return Outcome(SELF)
    if await _started_trainer(stores, sender_id) is None or await _started_trainer(stores, receiver_id) is None:
        return Outcome(NOT_STARTED)
    sent = await stores.christmas.bless(sender_id, receiver_id, rules.day_key(moment), rules.BLESSINGS_PER_DAY)
    return Outcome(DONE) if sent else Outcome(LIMIT)


async def claim_tree_reward(stores: Stores, trainer_id: int) -> Outcome:
    if not rules.tree_reward_open(rules.now()):
        return Outcome(CLOSED)
    trainer = await _started_trainer(stores, trainer_id)
    if trainer is None:
        return Outcome(NOT_STARTED)
    event = trainer.get("christmas", {})
    gains = rules.tree_reward(event.get("given", 0), await stores.christmas.tree_exp(rules.TREE_ID))
    if not gains:
        return Outcome(NOTHING)
    if not await stores.christmas.claim_tree_reward(trainer_id, rules.TREE_ID, gains):
        return Outcome(CLAIMED)
    return Outcome(DONE, gains=gains)


async def wish_options(stores: Stores, trainer_id: int, pokemon: dict) -> list[int]:
    return rules.ready_wish_targets(pokemon)


async def use_wish(stores: Stores, trainer_id: int, pokemon_id: str, dex_id: int, target: int) -> evolving.EvolveResult:
    if not await stores.christmas.spend(trainer_id, "christmas.wishes", 1, {}):
        return evolving.EvolveResult(NOT_ENOUGH)
    result = await evolving.evolve(stores, trainer_id, pokemon_id, dex_id, target)
    if result.status != evolving.EVOLVED:
        await stores.christmas.refund(trainer_id, "christmas.wishes", 1)
    return result


async def award_santa_win(stores: Stores, trainer_id: int) -> bool:
    moment = rules.now()
    return await stores.christmas.award_gift_box(trainer_id, rules.day_key(moment), rules.GIFT_BOXES_PER_DAY)

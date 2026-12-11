from dataclasses import dataclass

from bot.game import pokedex
from bot.game.encounters import BATTLE_IDLE_SECONDS
from bot.game.tms import after_teaching
from bot.storage.stores import Stores

LEARNED = "learned"
NEEDS_FORGET = "needs_forget"
GONE = "gone"
IN_BATTLE = "in_battle"
IN_TRADE = "in_trade"


@dataclass
class Relearn:
    status: str
    move: str = ""
    pokemon: dict | None = None
    forgotten: str | None = None


def relearnable(pokemon: dict) -> list[str]:
    """Level-up attacking moves this Pokemon could know at its level and doesn't know now."""
    known = set(pokemon["moves"])
    return [
        move
        for move in pokedex.learnable_moves(pokemon["dex_id"], pokemon["level"])
        if move not in known and move != pokedex.FALLBACK_MOVE
    ]


async def relearn(stores: Stores, trainer_id: int, pokemon_id: str, index: int, forgotten: int | None) -> Relearn:
    pokemon = await stores.pokemon.get(trainer_id, pokemon_id)
    if pokemon is None:
        return Relearn(GONE)
    options = relearnable(pokemon)
    if not 0 <= index < len(options):
        return Relearn(GONE, pokemon=pokemon)
    move, moves = options[index], pokemon["moves"]
    if forgotten is None and len(moves) >= pokedex.MAX_MOVES:
        return Relearn(NEEDS_FORGET, move, pokemon)
    if forgotten is not None and not 0 <= forgotten < len(moves):
        return Relearn(GONE, move, pokemon)
    if await stores.trainers.in_trade(trainer_id):
        return Relearn(IN_TRADE, move, pokemon)
    if await stores.trainers.in_battle(trainer_id, BATTLE_IDLE_SECONDS):
        return Relearn(IN_BATTLE, move, pokemon)
    if not await stores.pokemon.replace_moves(trainer_id, pokemon_id, moves, after_teaching(moves, move, forgotten)):
        return Relearn(GONE, move, pokemon)
    return Relearn(LEARNED, move, pokemon, moves[forgotten] if forgotten is not None else None)

"""Z-Moves: a Z-Ring plus a Z-Crystal turn one move into a stronger Z-Move, once per battle."""
import random
from dataclasses import dataclass

from bot.game import pokedex

PREFIX = "z:"
POWER_STEPS = ((55, 100), (65, 120), (75, 140), (85, 160), (95, 175), (100, 180), (110, 185), (125, 190), (130, 195))
TOP_POWER = 200
HELD_CRYSTAL_ODDS = 20
CRYSTAL_SELL_PRICE = 2000

TYPE_MOVES = {
    "normal": ("Normalium Z", "Breakneck Blitz"),
    "fire": ("Firium Z", "Inferno Overdrive"),
    "water": ("Waterium Z", "Hydro Vortex"),
    "electric": ("Electrium Z", "Gigavolt Havoc"),
    "grass": ("Grassium Z", "Bloom Doom"),
    "ice": ("Icium Z", "Subzero Slammer"),
    "fighting": ("Fightinium Z", "All-Out Pummeling"),
    "poison": ("Poisonium Z", "Acid Downpour"),
    "ground": ("Groundium Z", "Tectonic Rage"),
    "flying": ("Flyinium Z", "Supersonic Skystrike"),
    "psychic": ("Psychium Z", "Shattered Psyche"),
    "bug": ("Buginium Z", "Savage Spin-Out"),
    "rock": ("Rockium Z", "Continental Crush"),
    "ghost": ("Ghostium Z", "Never-Ending Nightmare"),
    "dragon": ("Dragonium Z", "Devastating Drake"),
    "dark": ("Darkinium Z", "Black Hole Eclipse"),
    "steel": ("Steelium Z", "Corkscrew Crash"),
    "fairy": ("Fairium Z", "Twinkle Tackle"),
}


@dataclass(frozen=True)
class Exclusive:
    crystal: str
    species: tuple[int, ...]
    move: str
    name: str
    power: int


EXCLUSIVES = (
    Exclusive("Pikanium Z", (25,), "volt-tackle", "Catastropika", 210),
    Exclusive("Decidium Z", (724,), "spirit-shackle", "Sinister Arrow Raid", 180),
    Exclusive("Incinium Z", (727,), "darkest-lariat", "Malicious Moonsault", 180),
    Exclusive("Primarium Z", (730,), "sparkling-aria", "Oceanic Operetta", 195),
    Exclusive("Snorlium Z", (143,), "giga-impact", "Pulverizing Pancake", 210),
    Exclusive("Mewnium Z", (151,), "psychic", "Genesis Supernova", 185),
    Exclusive("Marshadium Z", (802,), "spectral-thief", "Soul-Stealing 7-Star Strike", 195),
    Exclusive("Aloraichium Z", (10100,), "thunderbolt", "Stoked Sparksurfer", 175),
    Exclusive("Kommonium Z", (784,), "clanging-scales", "Clangorous Soulblaze", 185),
    Exclusive("Lycanium Z", (745, 10126, 10152), "stone-edge", "Splintered Stormshards", 190),
    Exclusive("Mimikium Z", (778, 10143), "play-rough", "Let's Snuggle Forever", 190),
    Exclusive("Lunalium Z", (792, 10156), "moongeist-beam", "Menacing Moonraze Maelstrom", 200),
    Exclusive("Solganium Z", (791, 10155), "sunsteel-strike", "Searing Sunraze Smash", 200),
    Exclusive("Ultranecrozium Z", (10157,), "photon-geyser", "Light That Burns the Sky", 200),
)
_EXCLUSIVES_BY_CRYSTAL = {exclusive.crystal: exclusive for exclusive in EXCLUSIVES}


@dataclass(frozen=True)
class ZOption:
    slot: int
    move: str
    crystal: str
    name: str

    @property
    def key(self) -> str:
        return f"{PREFIX}{self.crystal}:{self.move}"


def type_crystal(type_name: str) -> str:
    return TYPE_MOVES[type_name][0]


def is_z(move_name: str) -> bool:
    return move_name.startswith(PREFIX)


def z_power(base_power: int) -> int:
    return next((power for limit, power in POWER_STEPS if base_power <= limit), TOP_POWER)


def _option(slot: int, move: str, species_id: int, crystals: set[str]) -> ZOption | None:
    data = pokedex.move_data(move)
    if not data["power"]:
        return None
    exclusive = next(
        (
            item
            for item in EXCLUSIVES
            if item.crystal in crystals and item.move == move and species_id in item.species
        ),
        None,
    )
    if exclusive:
        return ZOption(slot, move, exclusive.crystal, exclusive.name)
    crystal, name = TYPE_MOVES[data["type"]]
    return ZOption(slot, move, crystal, name) if crystal in crystals else None


def options_for(species_id: int, moves: list[str], crystals: list[str]) -> list[ZOption]:
    owned = set(crystals)
    found = (_option(slot, move, species_id, owned) for slot, move in enumerate(moves))
    return [option for option in found if option]


def _parts(z_move: str) -> tuple[str, str]:
    crystal, move = z_move[len(PREFIX):].rsplit(":", 1)
    return crystal, move


def move_data(z_move: str) -> dict:
    crystal, move = _parts(z_move)
    base = pokedex.move_data(move)
    exclusive = _EXCLUSIVES_BY_CRYSTAL.get(crystal)
    return {
        **base,
        "power": exclusive.power if exclusive else z_power(base["power"]),
        "accuracy": None,
        "priority": 0,
        "min_hits": None,
        "max_hits": None,
    }


def display_name(move_name: str) -> str:
    if not is_z(move_name):
        return pokedex.display_name(move_name)
    crystal, move = _parts(move_name)
    exclusive = _EXCLUSIVES_BY_CRYSTAL.get(crystal)
    return exclusive.name if exclusive else TYPE_MOVES[pokedex.move_data(move)["type"]][1]


def roll_held_crystal(species_id: int, owned: list[str], has_ring: bool) -> str | None:
    if not has_ring:
        return None
    missing = [item.crystal for item in EXCLUSIVES if species_id in item.species and item.crystal not in owned]
    if not missing or random.randint(1, HELD_CRYSTAL_ODDS) != 1:
        return None
    return random.choice(missing)


def all_crystals() -> list[str]:
    return [crystal for crystal, _ in TYPE_MOVES.values()] + [item.crystal for item in EXCLUSIVES]


def crystal_named(words: str | None) -> str | None:
    wanted = "".join((words or "").casefold().split()).replace("-", "")
    return next((crystal for crystal in all_crystals() if crystal.casefold().replace(" ", "") == wanted), None)

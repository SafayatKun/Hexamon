from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.data import catalog
from bot.game import christmas as rules
from bot.game import pokedex
from bot.ui.texts import text

BAR_LENGTH = 10
CURRENCY_ICONS = {rules.SOCKS: "🧦", rules.CANES: "🍭", rules.BOXES: "🎁"}


class ChristmasAction(CallbackData, prefix="xmas"):
    owner_id: int
    action: str
    key: str = ""


def _button(owner_id: int, label: str, action: str, key: str = "") -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=label,
        callback_data=ChristmasAction(owner_id=owner_id, action=action, key=key).pack(),
    )


def _bar(percent: float) -> str:
    filled = min(BAR_LENGTH, int(percent / 100 * BAR_LENGTH))
    return "▰" * filled + "▱" * (BAR_LENGTH - filled)


def _duration(delta) -> str:
    minutes = max(0, int(delta.total_seconds()) // 60)
    return text("christmas.minutes", minutes=minutes, seconds=int(delta.total_seconds()) % 60)


def menu_text(status) -> str:
    event = status.event
    if status.next_swarm is not None:
        swarm = text(
            "christmas.swarm_now",
            name=pokedex.species_name(rules.swarm_species(status.moment)),
            time=_duration(status.next_swarm),
        )
    else:
        swarm = text("christmas.swarm_over")
    return text(
        "christmas.menu",
        socks=event.get("socks", 0),
        canes=event.get("canes", 0),
        boxes=event.get("boxes", 0),
        snowballs=event.get("snowballs", 0),
        wishes=event.get("wishes", 0),
        given=event.get("given", 0),
        per=rules.GIVEN_PER_SNOWBALL,
        swarm=swarm,
        bar=_bar(status.tree_percent),
        percent=status.tree_percent,
        share=status.contribution,
    )


def menu_keyboard(owner_id: int, status) -> InlineKeyboardMarkup:
    rows = [
        [
            _button(owner_id, text("christmas.give_button"), "give"),
            _button(owner_id, text("christmas.claim_button", count=status.snowballs_ready), "claim"),
        ],
        [
            _button(owner_id, text("christmas.open_button"), "open"),
            _button(owner_id, text("christmas.buckets_button"), "buckets"),
        ],
    ]
    if rules.tree_reward_open(status.moment):
        rows.append([_button(owner_id, text("christmas.tree_button"), "tree")])
    rows.append(
        [
            _button(owner_id, text("christmas.guide_button"), "guide"),
            _button(owner_id, text("christmas.refresh_button"), "menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _bucket_reward(bucket: rules.Bucket) -> str:
    return text(f"christmas.bucket.{bucket.key}", amount=bucket.amount)


def buckets_text(status) -> str:
    event = status.event
    lines = [
        text(
            "christmas.bucket_line",
            reward=_bucket_reward(bucket),
            price=bucket.price,
            icon=CURRENCY_ICONS[bucket.currency],
        )
        for bucket in rules.BUCKETS
    ]
    return text(
        "christmas.buckets",
        socks=event.get("socks", 0),
        canes=event.get("canes", 0),
        boxes=event.get("boxes", 0),
        lines="\n".join(lines),
    )


def buckets_keyboard(owner_id: int) -> InlineKeyboardMarkup:
    rows = [
        [_button(owner_id, f"{_bucket_reward(bucket)} ({bucket.price} {CURRENCY_ICONS[bucket.currency]})", "buy", bucket.key)]
        for bucket in rules.BUCKETS
    ]
    rows.append([_button(owner_id, text("christmas.back_button"), "menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_keyboard(owner_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_button(owner_id, text("christmas.back_button"), "menu")]])


def snowball_text(reward: rules.Reward) -> str:
    if reward.kind == "pokemon":
        return text("christmas.snowball.pokemon", name=pokedex.species_name(reward.dex_id), level=reward.level)
    if reward.kind == "tm":
        number = reward.field.split(".")[1]
        move = pokedex.display_name(catalog.load("technical_machines")[number]["name"])
        return text("christmas.snowball.tm", number=int(number), name=move)
    if reward.kind == "balls":
        ball = reward.field.split(".")[1]
        return text("christmas.snowball.balls", amount=reward.amount, ball=text(f"inventory.balls.{ball}.many"))
    return text(f"christmas.snowball.{reward.kind}", amount=reward.amount)


def tree_reward_text(gains: dict[str, int]) -> str:
    lines = [text(f"christmas.tree_gain.{field.replace('.', '_')}", amount=amount) for field, amount in gains.items()]
    return text("christmas.tree_reward", lines="\n".join(lines))


class WishAction(CallbackData, prefix="wish"):
    owner_id: int
    pokemon_id: str
    dex_id: int
    target: int


def wish_keyboard(owner_id: int, pokemon: dict, targets: list[int]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=pokedex.species_name(target),
                    callback_data=WishAction(
                        owner_id=owner_id, pokemon_id=str(pokemon["_id"]), dex_id=pokemon["dex_id"], target=target
                    ).pack(),
                )
            ]
            for target in targets
        ]
    )

from html import escape

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.game import creatures, pokedex, zmoves
from bot.game import gyms as rules
from bot.ui.texts import text

ALERT_LIMIT = 200


class GymAction(CallbackData, prefix="gym"):
    owner_id: int
    action: str
    number: int = 0


def _button(owner_id: int, label: str, action: str, number: int = 0) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=label, callback_data=GymAction(owner_id=owner_id, action=action, number=number).pack()
    )


def _mark(view, gym: rules.Gym) -> str:
    if gym.number in view.earned:
        return text("gyms.mark_earned")
    return text("gyms.mark_next") if gym.number == view.next_number else text("gyms.mark_locked")


def _type_name(gym: rules.Gym) -> str:
    return pokedex.display_name(gym.type)


def overview_text(view) -> str:
    region = view.region.title()
    if not view.gyms:
        return text("gyms.no_gyms", region=region)
    lines = [
        text("gyms.line", mark=_mark(view, gym), number=gym.number, leader=gym.leader, type=_type_name(gym))
        for gym in view.gyms
    ]
    return text(
        "gyms.overview",
        region=region,
        lines="\n".join(lines),
        earned=len(view.earned),
        total=len(view.gyms),
        cap=view.obedience,
    )


def overview_keyboard(owner_id: int, view) -> InlineKeyboardMarkup:
    buttons = [_button(owner_id, f"{_mark(view, gym)}{gym.number}", "gym", gym.number) for gym in view.gyms]
    rows = [buttons[index:index + 4] for index in range(0, len(buttons), 4)]
    rows.append([_button(owner_id, text("gyms.close_button"), "close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def gym_text(view, gym: rules.Gym) -> str:
    stage = view.stage_of(gym)
    if gym.key in view.badges:
        status = text("gyms.status_earned", badge=gym.badge)
    elif gym.number > view.next_number:
        status = text("gyms.status_locked", previous=gym.number - 1)
    else:
        status = text(
            "gyms.status_open",
            beaten=min(stage, gym.trainer_count),
            total=gym.trainer_count,
            next=rules.opponent_name(gym, stage),
        )
    return text(
        "gyms.gym",
        leader=gym.leader,
        type=_type_name(gym),
        badge=gym.badge,
        cap=gym.level_cap,
        reward=rules.reward_for(gym, True),
        crystal=zmoves.type_crystal(gym.type),
        status=status,
    )


def gym_keyboard(owner_id: int, view, gym: rules.Gym) -> InlineKeyboardMarkup:
    rows = []
    if gym.key not in view.badges and gym.number <= view.next_number:
        opponent = rules.opponent_name(gym, view.stage_of(gym))
        rows.append([_button(owner_id, text("gyms.battle_button", opponent=opponent), "battle", gym.number)])
    rows.append([_button(owner_id, text("gyms.back_button"), "list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def problems_text(problems: list[dict]) -> str:
    names = ", ".join(f"{creatures.shown_name(member)} (Lv. {member['level']})" for member in problems)
    body = text("gyms.team_problems", names=names)
    return body if len(body) <= ALERT_LIMIT else body[: ALERT_LIMIT - 1] + "…"


def result_text(encounter: dict, result: str) -> str:
    details = encounter["gym"]
    gym = rules.gym_at(details["region"], details["number"])
    if result == "badge":
        return text("gyms.badge_earned", badge=escape(gym.badge), leader=escape(gym.leader), crystal=zmoves.type_crystal(gym.type))
    return text("gyms.trainer_beaten", opponent=escape(details["opponent"]), next=rules.opponent_name(gym, details["stage"] + 1))

"""Daily hunt allowance, reset at 00:00 UTC."""
from datetime import datetime, timedelta, timezone

DAILY_HUNTS = 3555
BAR_LENGTH = 10


def now() -> datetime:
    return datetime.now(timezone.utc)


def day_key(moment: datetime) -> str:
    return moment.date().isoformat()


def used_today(trainer: dict, moment: datetime) -> int:
    return trainer.get("hunts_today", 0) if trainer.get("hunt_day") == day_key(moment) else 0


def seconds_to_reset(moment: datetime) -> int:
    tomorrow = datetime.combine(moment.date() + timedelta(days=1), datetime.min.time(), timezone.utc)
    return int((tomorrow - moment).total_seconds())


def bar(used: int) -> str:
    filled = min(BAR_LENGTH, round(BAR_LENGTH * used / DAILY_HUNTS))
    return "▰" * filled + "▱" * (BAR_LENGTH - filled)

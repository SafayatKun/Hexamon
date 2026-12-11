from motor.motor_asyncio import AsyncIOMotorDatabase


class GymStore:
    """Badges are kept in trainers.badges as "region-number"; trainers beaten so far in trainers.gym_progress."""

    def __init__(self, database: AsyncIOMotorDatabase):
        self._trainers = database["trainers"]

    async def beat_trainer(self, trainer_id: int, gym_key: str, stage: int) -> bool:
        field = f"gym_progress.{gym_key}"
        current = stage if stage else {"$in": [0, None]}
        result = await self._trainers.update_one(
            {"_id": trainer_id, field: current, "badges": {"$ne": gym_key}},
            {"$inc": {field: 1}},
        )
        return result.modified_count == 1

    async def earn_badge(self, trainer_id: int, gym_key: str, crystal: str) -> bool:
        result = await self._trainers.update_one(
            {"_id": trainer_id, "badges": {"$ne": gym_key}},
            {"$addToSet": {"badges": gym_key, "z_crystals": crystal}, "$unset": {f"gym_progress.{gym_key}": ""}},
        )
        return result.modified_count == 1

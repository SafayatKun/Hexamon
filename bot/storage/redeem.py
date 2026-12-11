from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorDatabase


class RedeemStore:
    """Codes live in redeem_codes keyed by the upper-case code; each trainer can use a code once."""

    def __init__(self, database: AsyncIOMotorDatabase):
        self._codes = database["redeem_codes"]
        self._trainers = database["trainers"]

    async def create(self, code: str, field: str, amount: int, uses: int, created_by: int) -> bool:
        result = await self._codes.update_one(
            {"_id": code},
            {
                "$setOnInsert": {
                    "field": field,
                    "amount": amount,
                    "uses_left": uses,
                    "redeemed_by": [],
                    "created_by": created_by,
                    "created_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )
        return result.upserted_id is not None

    async def delete(self, code: str) -> bool:
        return (await self._codes.delete_one({"_id": code})).deleted_count == 1

    async def get(self, code: str) -> dict | None:
        return await self._codes.find_one({"_id": code})

    async def claim(self, code: str, trainer_id: int) -> dict | None:
        """Marks the code used by this trainer and returns it, or None if it can't be used."""
        return await self._codes.find_one_and_update(
            {"_id": code, "uses_left": {"$gt": 0}, "redeemed_by": {"$ne": trainer_id}},
            {"$inc": {"uses_left": -1}, "$push": {"redeemed_by": trainer_id}},
        )

    async def give(self, trainer_id: int, field: str, amount: int) -> bool:
        result = await self._trainers.update_one({"_id": trainer_id}, {"$inc": {field: amount}})
        return result.modified_count == 1

    async def unclaim(self, code: str, trainer_id: int) -> None:
        await self._codes.update_one({"_id": code}, {"$inc": {"uses_left": 1}, "$pull": {"redeemed_by": trainer_id}})

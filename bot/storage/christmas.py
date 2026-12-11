from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

EVENT = "christmas"


def _field(name: str) -> str:
    return f"{EVENT}.{name}"


class ChristmasStore:
    """Per-trainer event counters live in trainers.christmas; the shared tree in its own collection."""

    def __init__(self, database: AsyncIOMotorDatabase):
        self._trainers = database["trainers"]
        self._pokemon = database["pokemon"]
        self._trees = database["christmas_trees"]

    async def tree_exp(self, tree_id: str) -> int:
        tree = await self._trees.find_one({"_id": tree_id})
        return tree.get("exp", 0) if tree else 0

    async def grow_tree(self, tree_id: str, exp: int) -> None:
        await self._trees.update_one({"_id": tree_id}, {"$inc": {"exp": exp}}, upsert=True)

    async def swarm_ids(self, trainer_id: int, excluded_ids: list[str], limit: int) -> list[str]:
        cursor = self._pokemon.find({"trainer_id": trainer_id, "swarm": True}, {"_id": 1}).limit(limit + len(excluded_ids))
        found = [str(document["_id"]) async for document in cursor]
        return [pokemon_id for pokemon_id in found if pokemon_id not in excluded_ids][:limit]

    async def record_given(self, trainer_id: int, count: int) -> None:
        await self._trainers.update_one(
            {"_id": trainer_id},
            {"$inc": {_field("given"): count, _field("socks"): count}},
        )

    async def claim_snowballs(self, trainer_id: int, event: dict, count: int) -> bool:
        result = await self._trainers.update_one(
            {
                "_id": trainer_id,
                _field("snowballs_earned"): event.get("snowballs_earned", 0) or {"$in": [0, None]},
                _field("snowballs"): event.get("snowballs", 0) or {"$in": [0, None]},
            },
            {"$inc": {_field("snowballs_earned"): count, _field("snowballs"): count}},
        )
        return result.modified_count == 1

    async def spend(self, trainer_id: int, field: str, amount: int, gains: dict[str, int]) -> bool:
        """Take `amount` of a trainer field and add every gain in one write."""
        increments = {field: -amount}
        for name, value in gains.items():
            increments[name] = increments.get(name, 0) + value
        result = await self._trainers.update_one(
            {"_id": trainer_id, field: {"$gte": amount}},
            {"$inc": increments},
        )
        return result.modified_count == 1

    async def refund(self, trainer_id: int, field: str, amount: int) -> None:
        await self._trainers.update_one({"_id": trainer_id}, {"$inc": {field: amount}})

    async def award_gift_box(self, trainer_id: int, day: str, cap: int) -> bool:
        result = await self._trainers.update_one(
            {
                "_id": trainer_id,
                "$or": [
                    {_field("boxes_day"): {"$ne": day}},
                    {_field("boxes_today"): {"$lt": cap}},
                ],
            },
            [
                {
                    "$set": {
                        _field("boxes_today"): {
                            "$cond": [
                                {"$eq": [f"${_field('boxes_day')}", day]},
                                {"$add": [f"${_field('boxes_today')}", 1]},
                                1,
                            ]
                        },
                        _field("boxes_day"): day,
                        _field("boxes"): {"$add": [{"$ifNull": [f"${_field('boxes')}", 0]}, 1]},
                    }
                }
            ],
        )
        return result.modified_count == 1

    async def bless(self, sender_id: int, receiver_id: int, day: str, cap: int) -> bool:
        sent = await self._trainers.find_one_and_update(
            {
                "_id": sender_id,
                "$or": [
                    {_field("bless_day"): {"$ne": day}},
                    {_field("blessed_today"): {"$lt": cap}},
                ],
            },
            [
                {
                    "$set": {
                        _field("blessed_today"): {
                            "$cond": [
                                {"$eq": [f"${_field('bless_day')}", day]},
                                {"$add": [f"${_field('blessed_today')}", 1]},
                                1,
                            ]
                        },
                        _field("bless_day"): day,
                    }
                }
            ],
            return_document=ReturnDocument.AFTER,
        )
        if sent is None:
            return False
        await self._trainers.update_one({"_id": receiver_id}, {"$inc": {_field("canes"): 1}})
        return True

    async def claim_tree_reward(self, trainer_id: int, tree_id: str, gains: dict[str, int]) -> bool:
        result = await self._trainers.update_one(
            {"_id": trainer_id, _field("tree_claimed"): {"$ne": tree_id}},
            {"$inc": gains, "$set": {_field("tree_claimed"): tree_id}},
        )
        return result.modified_count == 1

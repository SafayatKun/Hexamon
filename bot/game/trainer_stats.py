RANK_UNIT = 125_000
MAX_RANK = 10
NATIONAL_DEX_SIZE = 1025


def exp_for_rank(rank: int) -> int:
    """Rank 1 starts at RANK_UNIT and every later rank needs twice the points of the one before."""
    return 0 if rank <= 0 else RANK_UNIT * 2 ** (rank - 1)


def rank_of(exp_points: int) -> int:
    rank = 0
    while rank < MAX_RANK and exp_points >= exp_for_rank(rank + 1):
        rank += 1
    return rank


def to_next_rank(exp_points: int) -> int:
    rank = rank_of(exp_points)
    return exp_for_rank(rank + 1) - exp_points if rank < MAX_RANK else 0


def win_ratio(wins: int, losses: int) -> float:
    return wins / max(losses, 1)


def catch_rate(caught: int, balls_used: int) -> float:
    return 100 * caught / balls_used if balls_used else 0.0


def species_count(dex_ids: set[int]) -> int:
    return sum(1 for dex_id in dex_ids if 1 <= dex_id <= NATIONAL_DEX_SIZE)

"""
Run clock: lets a long job stop cleanly BEFORE GitHub's hard time limit kills it, so its
progress can be saved and the next run can pick up where it left off.
"""
import time

DEADLINE = None  # epoch seconds, or None for no limit


def set_budget(minutes):
    global DEADLINE
    DEADLINE = time.time() + minutes * 60 if minutes else None


def left():
    """Seconds left before the deadline (a very large number when there is none)."""
    return float("inf") if DEADLINE is None else DEADLINE - time.time()


class OutOfTime(RuntimeError):
    pass


def check(need_seconds=0):
    """Raise OutOfTime if less than `need_seconds` remain."""
    if left() < need_seconds:
        raise OutOfTime(f"run time budget used up ({int(max(0, left()) // 60)} min left)")

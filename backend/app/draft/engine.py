"""Draft rules: packs pass around the table, bots pick when a pack reaches them.

The state is a JSON-compatible dict so it can be stored as one document:

- ``seats``: ``[{"name", "player_id" or None, "bot", "pool": [names]}]``
- ``rounds``: packs not opened yet, ``rounds[r][seat]`` is a list of names
- ``round``: index of the round being drafted (``len(rounds)`` when done)
- ``queues``: per seat, packs waiting to be picked from, oldest first;
  each pack is ``{"id": int, "cards": [names]}``

Packs pass left in rounds 1 and 3 and right in round 2. Seats pick at their
own pace; a seat with several waiting packs picks from the oldest.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

State = dict[str, Any]

RARITY_SCORE = {"mythic": 4.0, "rare": 3.5, "uncommon": 2.0, "common": 1.0}


@dataclass(frozen=True)
class CardInfo:
    colors: tuple[str, ...]
    rarity: str
    basic_land: bool = False


Lookup = Callable[[str], CardInfo]


class DraftError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def new_state(seats: list[dict[str, Any]], rounds: list[list[list[str]]]) -> State:
    state: State = {
        "seats": [{**seat, "pool": []} for seat in seats],
        "rounds": rounds,
        "round": -1,
        "queues": [[] for _ in seats],
        "next_pack": 1,
    }
    _open_round(state)
    return state


def _open_round(state: State) -> None:
    state["round"] += 1
    if state["round"] >= len(state["rounds"]):
        return
    for seat, cards in enumerate(state["rounds"][state["round"]]):
        state["queues"][seat].append({"id": state["next_pack"], "cards": list(cards)})
        state["next_pack"] += 1


def finished(state: State) -> bool:
    return bool(state["round"] >= len(state["rounds"]))


def direction(state: State) -> int:
    return -1 if state["round"] % 2 == 1 else 1


def current_pack(state: State, seat: int) -> dict[str, Any] | None:
    queue = state["queues"][seat]
    return queue[0] if queue else None


def pick(state: State, seat: int, pack_id: int, card: str) -> None:
    """Take a card from the seat's oldest pack and pass the rest on."""
    pack = current_pack(state, seat)
    if pack is None or pack["id"] != pack_id:
        raise DraftError("pack_not_current")
    if card not in pack["cards"]:
        raise DraftError("card_not_in_pack")
    pack["cards"].remove(card)
    state["seats"][seat]["pool"].append(card)
    state["queues"][seat].pop(0)
    if pack["cards"]:
        target = (seat + direction(state)) % len(state["seats"])
        state["queues"][target].append(pack)
    if all(not queue for queue in state["queues"]):
        _open_round(state)


def bot_choice(cards: list[str], pool: list[str], lookup: Lookup) -> str:
    """Prefer rare cards early, then cards in the bot's two main colors."""
    counts: Counter[str] = Counter()
    for name in pool:
        counts.update(lookup(name).colors)
    main = {c for c, _ in counts.most_common(2)} if len(pool) >= 3 else set()

    def score(name: str) -> float:
        info = lookup(name)
        value = RARITY_SCORE.get(info.rarity, 1.0)
        if info.basic_land:
            return -5.0
        if not info.colors:
            return value + 0.5
        if main:
            value += 1.5 if set(info.colors) <= main else -1.0 * len(set(info.colors) - main)
        return value

    return max(cards, key=lambda name: (score(name), name))


def run_bots(state: State, lookup: Lookup) -> None:
    """Let bots pick until none of them has a pack waiting."""
    while not finished(state):
        moved = False
        for seat, info in enumerate(state["seats"]):
            pack = current_pack(state, seat) if info["bot"] else None
            if pack is not None:
                pick(state, seat, pack["id"], bot_choice(pack["cards"], info["pool"], lookup))
                moved = True
        if not moved:
            return

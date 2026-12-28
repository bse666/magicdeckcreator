"""Which cards may lead a Commander deck."""

import re

CAN_BE_COMMANDER = "can be your commander"
# Cards that are creatures everywhere but on the battlefield, e.g. Grist, the Hunger Tide.
CREATURE_OFF_BATTLEFIELD = "on the battlefield, it's a "
_CREATURE_OFF_BATTLEFIELD = re.compile(
    rf"isn't {CREATURE_OFF_BATTLEFIELD}[^.]*\bcreature\b", re.IGNORECASE
)


def can_be_commander(type_line: str, text: str, power: str | None) -> bool:
    """Legendary creatures and Vehicles, legendary Spacecraft with power and toughness, and
    cards whose text says so. Only the front face counts."""
    if CAN_BE_COMMANDER in text:
        return True
    front = type_line.split(" // ")[0]
    if "Legendary" not in front:
        return False
    return (
        "Creature" in front
        or "Vehicle" in front
        or ("Spacecraft" in front and power is not None)
        or _CREATURE_OFF_BATTLEFIELD.search(text) is not None
    )

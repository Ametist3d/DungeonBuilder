"""Puts the narrative's loot into the furniture already on the map.

The model is asked to do this, but cannot be relied on, so it is enforced here:
every room with a threat has a reward, rooms with a chest, rack or shelves have
something in it, and each reward carries the position of its container.
"""
from __future__ import annotations

import re
from typing import Iterable

from ..generator.props import Prop
from ..generator.rng import make_rng
from .llm import DungeonNarrative, NarrativeContent, NarrativeLootItem

THREATS = {"enemy", "trap", "hazard"}

# container kind -> loot types that suit it, best first
CONTAINERS: dict[str, tuple[str, ...]] = {
    "weaponRack": ("weapon", "armor"),
    "bigChest": ("treasure", "armor", "weapon", "spell", "hpPotion", "manaPotion"),
    "chest": ("treasure", "hpPotion", "manaPotion", "spell", "weapon", "armor"),
    "shelves": ("hpPotion", "manaPotion", "treasure"),
    "bookshelf": ("spell", "manaPotion"),
    "wardrobe": ("armor", "treasure"),
    "tomb": ("treasure", "weapon", "armor"),
    "sarcophagus": ("treasure", "weapon", "armor"),
    "altar": ("spell", "treasure", "manaPotion"),
    "crates": ("hpPotion", "treasure", "weapon"),
    "barrels": ("hpPotion", "manaPotion"),
    "sacks": ("treasure", "hpPotion"),
    "urns": ("manaPotion", "treasure"),
    "workbench": ("weapon", "armor", "hpPotion"),
    "anvil": ("weapon", "armor"),
}
# these look empty if nothing is ever in them
ALWAYS_STOCKED = {"chest", "bigChest", "weaponRack", "shelves"}

# how a description refers to each container
NAMED = {
    "weaponRack": r"rack", "bigChest": r"chest", "chest": r"chest|coffer", "shelves": r"shel(?:f|ves)",
    "bookshelf": r"bookshel(?:f|ves)|bookcase", "wardrobe": r"wardrobe|cabinet", "tomb": r"tomb|grave",
    "sarcophagus": r"sarcophag\w+|coffin", "altar": r"altar", "crates": r"crate", "barrels": r"barrel|cask",
    "sacks": r"sack|bag", "urns": r"urn", "workbench": r"workbench|bench", "anvil": r"anvil",
}

REWARDS: dict[str, tuple[tuple[str, int], ...]] = {
    "weapon": (("Notched War Axe", 6), ("Keen Short Sword", 5), ("Iron Spear", 4)),
    "armor": (("Dented Kite Shield", 2), ("Ringmail Shirt", 3), ("Boiled Leather Vest", 1)),
    "treasure": (("Pouch of Old Coins", 30), ("Silver Candlesticks", 45), ("Uncut Garnets", 75)),
    "spell": (("Faded Spell Scroll", 0), ("Rune-marked Page", 0), ("Ashen Grimoire Leaf", 0)),
    "hpPotion": (("Red Healing Draught", 10), ("Herbal Tonic", 6), ("Surgeon's Phial", 14)),
    "manaPotion": (("Blue Mana Vial", 6), ("Moonwater Flask", 8), ("Cloudy Elixir", 4)),
}


REWARD_CLASSES = {
    "Notched War Axe": "axe", "Keen Short Sword": "sword", "Iron Spear": "spear",
    "Dented Kite Shield": "shield", "Ringmail Shirt": "chainmail", "Boiled Leather Vest": "leather",
}


def apply_rewards(narrative: DungeonNarrative, props: Iterable[Prop], seed: str) -> DungeonNarrative:
    by_room: dict[int, list[Prop]] = {}
    for prop in props:
        if prop.kind in CONTAINERS:
            by_room.setdefault(prop.room_id, []).append(prop)

    for room in narrative.rooms:
        rng = make_rng(f"{seed}#reward#{room.id}")
        containers = by_room.get(room.id, [])
        loot = [item for item in room.content if item.type == "loot"]
        threatened = any(item.type in THREATS for item in room.content)
        stocked = any(p.kind in ALWAYS_STOCKED for p in containers)

        if not loot and (threatened or stocked):
            reward = _reward(containers, rng)
            room.content.append(reward)
            loot = [reward]

        free = list(containers)
        for item in loot:
            if not free:
                break  # no container left: the client finds a spot in the room
            kind = item.loot[0].type if item.loot else "treasure"
            text = " ".join([item.description, *(i.description for i in item.loot)])
            holder = min(free, key=lambda p: (not _mentions(text, p.kind), *_fit(p.kind, kind)))
            free.remove(holder)
            item.prop_id = holder.id
            item.prop_kind = holder.kind
            item.at = [holder.cx, holder.cy]
    return narrative


def _mentions(text: str, container: str) -> bool:
    return re.search(rf"\b(?:{NAMED[container]})s?\b", text, re.IGNORECASE) is not None


def _fit(container: str, loot_type: str) -> tuple[int, int]:
    """Lower is better: how well it suits the loot, then real stores first."""
    suits = CONTAINERS[container]
    rank = suits.index(loot_type) if loot_type in suits else len(REWARDS)
    return rank, 0 if container in ALWAYS_STOCKED else 1


def _reward(containers: list[Prop], rng) -> NarrativeContent:
    stores = [p for p in containers if p.kind in ALWAYS_STOCKED] or containers
    kind = rng.choice(CONTAINERS[rng.choice(stores).kind][:2]) if stores else "treasure"
    name, value = rng.choice(REWARDS[kind])
    return NarrativeContent(
        type="loot",
        quantity=1,
        description=f"{name}, left behind here.",
        loot=[NarrativeLootItem(name=name, type=kind, value=value, item_class=REWARD_CLASSES.get(name))],
    )

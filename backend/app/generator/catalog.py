"""Every prop kind: how big it is, where it naturally stands and what rank it has.

A drawing is `length` cells wide and `depth` cells deep, seen from above with its
back at the top. Clients never stretch it.

Size classes by cells covered: XS 1, S 2, M 3, L 4-5, XL 6-8.
"""

from __future__ import annotations

from dataclasses import dataclass

WALL = "wall"  # always backs onto a wall
LEAN = "lean"  # usually against a wall, sometimes not
FREE = "free"  # stands on its own


@dataclass(frozen=True)
class Kind:
    length: int
    depth: int
    stands: str
    rank: str  # "royal" | "normal" | "junk"

    @property
    def cells(self) -> int:
        return self.length * self.depth

    @property
    def size(self) -> str:
        return "XS" if self.cells == 1 else "S" if self.cells == 2 else "M" if self.cells == 3 \
            else "L" if self.cells <= 5 else "XL"


CATALOG: dict[str, Kind] = {
    # XL
    "banquetTable": Kind(4, 2, FREE, "normal"),
    "grandFountain": Kind(3, 2, FREE, "royal"),
    "throneDais": Kind(3, 2, WALL, "royal"),
    # L
    "fountain": Kind(2, 2, FREE, "royal"),
    "colossus": Kind(2, 2, LEAN, "royal"),
    "tomb": Kind(2, 2, FREE, "royal"),
    "well": Kind(2, 2, FREE, "normal"),
    "cage": Kind(2, 2, LEAN, "normal"),
    "rubblePile": Kind(2, 2, FREE, "junk"),
    # M
    "bookshelf": Kind(3, 1, LEAN, "normal"),
    "weaponRack": Kind(3, 1, LEAN, "normal"),
    "shelves": Kind(3, 1, WALL, "normal"),
    "fireplace": Kind(3, 1, WALL, "normal"),
    "table": Kind(3, 1, FREE, "normal"),
    # S
    "altar": Kind(2, 1, LEAN, "royal"),
    "sarcophagus": Kind(2, 1, FREE, "royal"),
    "bed": Kind(1, 2, LEAN, "normal"),
    "bedroll": Kind(1, 2, FREE, "normal"),
    "wardrobe": Kind(2, 1, WALL, "normal"),
    "bigChest": Kind(2, 1, LEAN, "normal"),
    "workbench": Kind(2, 1, LEAN, "normal"),
    "bench": Kind(2, 1, FREE, "normal"),
    "woodpile": Kind(2, 1, WALL, "normal"),
    # XS
    "pillar": Kind(1, 1, FREE, "royal"),
    "statue": Kind(1, 1, LEAN, "royal"),
    "brazier": Kind(1, 1, FREE, "royal"),
    "throne": Kind(1, 1, WALL, "royal"),
    "chest": Kind(1, 1, LEAN, "normal"),
    "anvil": Kind(1, 1, FREE, "normal"),
    "cauldron": Kind(1, 1, FREE, "normal"),
    "chair": Kind(1, 1, FREE, "normal"),
    "crates": Kind(1, 1, FREE, "junk"),
    "barrels": Kind(1, 1, FREE, "junk"),
    "sacks": Kind(1, 1, FREE, "junk"),
    "urns": Kind(1, 1, FREE, "junk"),
    "rubble": Kind(1, 1, FREE, "junk"),
    "bones": Kind(1, 1, FREE, "junk"),
    "crystals": Kind(1, 1, FREE, "junk"),
}

UNIFORM_KINDS = {"pillar", "bed", "bedroll"}  # matching sets within a room
STACKABLE = {"bookshelf", "weaponRack", "shelves", "table", "cage", "wardrobe"}  # form rows and corners
ONE_PER_ROOM = {"banquetTable", "grandFountain", "throneDais", "fountain", "tomb", "well", "throne",
                "fireplace", "anvil", "cauldron", "altar"}

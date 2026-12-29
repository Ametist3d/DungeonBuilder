"""Furnishes rooms with blocking props.

Every room gets a theme picked from its size and shape, then layouts.py arranges
that theme's props (catalog.py lists them) under the rules in placement.py:
doorways keep their approach clear, all remaining floor stays connected, every
piece keeps a side open onto it, groups keep a cell apart and nothing sticks through a wall. A theme is only kept if its
defining piece fits, so a room's theme never promises furniture it lacks.

Uses its own RNG streams, so adding or tuning props never changes the rooms,
corridors or doors a seed produces.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Optional

from .catalog import UNIFORM_KINDS
from .entities import Corridor, Opening, RoomNode
from .layouts import KITS, arrange
from .placement import Cell, Spot, doorways, floor_cells, unit
from .rng import make_rng

VARIANTS = 3  # drawings the clients have for every kind


@dataclass(frozen=True)
class Prop:
    id: str
    room_id: int
    kind: str
    x: int  # top-left of the blocked cells
    y: int
    w: int
    h: int
    cells: tuple[Cell, ...]  # what blocks movement
    cx: float  # centre of the drawing, in grid units
    cy: float
    facing: float  # where the drawing's back points: 0 east, 90 south, 180 west, 270 north
    placement: str  # "center" | "wall"
    wall: Optional[str] = None  # nearest compass side of the wall it backs onto, if any
    group: str = ""  # props of one group may touch
    variant: int = 0  # which drawing of the kind, 0..VARIANTS-1
    flip_x: bool = False  # mirror the drawing left to right before turning it


# name -> (minimum floor cells, allowed shapes)
ANY = ("rect", "circle", "octagon")
THEMES = {
    "greatHall": (24, ANY),
    "shrine": (16, ANY),
    "fountainCourt": (21, ANY),
    "library": (20, ANY),
    "armory": (12, ANY),
    "storeroom": (9, ANY),
    "barracks": (20, ANY),
    "crypt": (16, ANY),
    "throneRoom": (24, ANY),
    "forge": (16, ANY),
    "laboratory": (16, ANY),
    "prison": (16, ("rect", "octagon")),
    "cavern": (12, ("circle", "octagon")),
    "ruin": (12, ANY),
    "wellRoom": (16, ANY),
    "camp": (16, ANY),
}
SMALL_ROOM_THEME = "cell"
DEFINING_PROPS = {name: set(KITS[name].required) for name in THEMES}


def furnish(
    rooms: list[RoomNode], corridors: list[Corridor], openings: Iterable[Opening], seed: str,
) -> tuple[dict[int, str], list[Prop]]:
    """Returns each room's theme and all props."""
    doors = doorways(rooms, corridors, openings)
    themes: dict[int, str] = {}
    props: list[Prop] = []
    used: dict[str, int] = {name: 0 for name in THEMES}

    for room in rooms:
        rng = make_rng(f"{seed}#props#{room.id}")
        floor = floor_cells(room)
        eligible = [name for name, (minimum, shapes) in THEMES.items()
                    if len(floor) >= minimum and room.shape in shapes]
        # least used first, so one dungeon does not become five libraries
        rng.shuffle(eligible)
        eligible.sort(key=used.__getitem__)

        themes[room.id] = SMALL_ROOM_THEME
        for theme in [*eligible, SMALL_ROOM_THEME]:
            result = arrange(room, doors[room.id], theme, rng)
            if result is None:
                continue
            if theme in used:
                used[theme] += 1
            themes[room.id] = theme
            props.extend(_finish(*result, make_rng(f"{seed}#variants#{room.id}")))
            break

    return themes, props


def _finish(board, mirrored: bool, rng) -> list[Prop]:
    """Turns the board into props and picks each one's drawing.

    Pillars and beds match within a room, mirrored sets match and reflect each
    other, and other neighbours of a kind look different.
    """
    room = board.room
    uniform: dict[str, tuple[int, bool]] = {}
    sets: dict[tuple[int, str], tuple[int, bool]] = {}
    done: list[Prop] = []

    for spot, group, placed_set in board.spots:
        cells = tuple(sorted(spot.cells()))
        left, top = min(x for x, _ in cells), min(y for _, y in cells)
        walled = board.backs_wall(spot)
        first = sets.get((placed_set, spot.kind))

        if spot.kind in UNIFORM_KINDS:
            variant = uniform[spot.kind][0] if spot.kind in uniform else rng.randrange(VARIANTS)
        elif first is not None and mirrored:
            variant = first[0]
        else:
            variant = _fresh_variant(done, spot, rng)

        flip = spot.kind != "pillar" and rng.random() < 0.5
        if mirrored and first is not None and spot.kind != "pillar":
            flip = not first[1]  # a reflection of the first piece of its set
        if spot.kind in UNIFORM_KINDS:
            # one drawing per room, so no mirroring one piece and not the next
            flip = uniform.setdefault(spot.kind, (variant, flip))[1]
        sets.setdefault((placed_set, spot.kind), (variant, flip))

        done.append(Prop(
            id=f"{room.id}-{len(done)}", room_id=room.id, kind=spot.kind,
            x=left, y=top, w=max(x for x, _ in cells) - left + 1, h=max(y for _, y in cells) - top + 1,
            cells=cells, cx=round(spot.cx, 3), cy=round(spot.cy, 3), facing=round(spot.facing, 1) % 360,
            placement="wall" if walled else "center", wall=_compass(spot) if walled else None,
            group=f"{room.id}-s{group}", variant=variant, flip_x=flip,
        ))
    return done


def _fresh_variant(done: list[Prop], spot: Spot, rng) -> int:
    alike = [p for p in done if p.kind == spot.kind]

    def freshness(option: int) -> tuple[float, int]:
        used = [p for p in alike if p.variant == option]
        nearest = min((math.hypot(p.cx - spot.cx, p.cy - spot.cy) for p in used), default=math.inf)
        return nearest, -len(used)

    options = list(range(VARIANTS))
    rng.shuffle(options)
    return max(options, key=freshness)


def _compass(spot: Spot) -> str:
    x, y = unit(spot.facing)
    if abs(x) >= abs(y):
        return "E" if x > 0 else "W"
    return "S" if y > 0 else "N"


def describe(theme: str, props: Iterable[Prop]) -> str:
    """Compact "theme: kind xN where" summary for the narrative prompt."""
    counts: dict[tuple[str, str], int] = {}
    for prop in props:
        key = (prop.kind, prop.placement)
        counts[key] = counts.get(key, 0) + 1
    items = ", ".join(f"{kind}{f' x{n}' if n > 1 else ''} {where}" for (kind, where), n in counts.items())
    return f"{theme}: {items}" if items else theme

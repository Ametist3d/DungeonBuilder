"""Furnishes rooms with blocking props.

Every room gets a theme picked from its size and shape, then that theme's
props are offered one by one. A prop is only accepted if the room stays
passable: MIN_GAP free cells to every other prop, doorways keep their approach
clear and all remaining floor stays connected. A theme is only kept if its
defining piece fits, so a room's theme never promises furniture it lacks.

Uses its own RNG streams, so adding or tuning props never changes the rooms,
corridors or doors a seed produces.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Optional

from .entities import Corridor, Opening, RoomNode
from .rng import make_rng

Cell = tuple[int, int]

MAX_BLOCKED_SHARE = 0.25  # of a room's floor cells
MIN_GAP = 2  # free cells between two props, diagonals included
STEPS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}


@dataclass(frozen=True)
class Prop:
    id: str
    room_id: int
    kind: str
    x: int  # top-left grid cell
    y: int
    w: int
    h: int
    placement: str  # "center" | "wall" | "corner"
    wall: Optional[str] = None  # wall the prop backs onto, if any

    @property
    def cells(self) -> list[Cell]:
        return [(x, y) for y in range(self.y, self.y + self.h) for x in range(self.x, self.x + self.w)]


# --- room geometry (mirrors insideRoom() in the web client) ----------------

def _inside(room: RoomNode, x: float, y: float) -> bool:
    if not (room.x <= x < room.x + room.w and room.y <= y < room.y + room.h):
        return False
    if room.shape == "rect":
        return True

    r = min(room.w, room.h) / 2 - 0.05
    dx = abs(x - (room.x + room.w / 2))
    dy = abs(y - (room.y + room.h / 2))
    if room.shape == "circle":
        return math.hypot(dx, dy) <= r
    return dx <= r and dy <= r and dx + dy <= r + r * (math.sqrt(2) - 1)


def floor_cells(room: RoomNode) -> set[Cell]:
    return {
        (x, y)
        for y in range(room.y, room.y + room.h)
        for x in range(room.x, room.x + room.w)
        if _inside(room, x + 0.5, y + 0.5)
    }


def solid_cells(room: RoomNode) -> set[Cell]:
    """Floor cells whole enough to hold a prop without it poking through a wall.

    A slanted or curved outline cuts some floor cells nearly in half; those stay
    walkable but get no furniture.
    """
    return {
        (x, y)
        for x, y in floor_cells(room)
        if all(_inside(room, x + dx, y + dy) for dx in (0.25, 0.75) for dy in (0.25, 0.75))
    }


def _sign(value: float) -> int:
    return (value > 0) - (value < 0)


def _corridor_door(wall: tuple[float, float], away: tuple[float, float]) -> tuple[Cell, Cell]:
    """The room cell behind a corridor mouth, and the inward step from it."""
    sx, sy = _sign(away[0] - wall[0]), _sign(away[1] - wall[1])
    cell = (math.floor(wall[0] - sx * 0.5), math.floor(wall[1] - sy * 0.5))
    return cell, (-sx, -sy)


def _opening_door(room: RoomNode, direction: str) -> tuple[Cell, Cell]:
    """The cell inside the dungeon entrance or exit, and the inward step from it."""
    mid_x, mid_y = room.x + room.w // 2, room.y + room.h // 2
    cell = {
        "N": (mid_x, room.y),
        "S": (mid_x, room.y + room.h - 1),
        "E": (room.x + room.w - 1, mid_y),
        "W": (room.x, mid_y),
    }[direction]
    dx, dy = STEPS[direction]
    return cell, (-dx, -dy)


def doorways(
    rooms: list[RoomNode], corridors: list[Corridor], openings: Iterable[Opening],
) -> dict[int, list[tuple[Cell, Cell]]]:
    result: dict[int, list[tuple[Cell, Cell]]] = {room.id: [] for room in rooms}
    by_id = {room.id: room for room in rooms}

    for corridor in corridors:
        if not corridor.branches_from_corridor:  # a branch starts on a corridor, not in a room
            result[corridor.parent_id].append(_corridor_door(corridor.points[0], corridor.points[1]))
        result[corridor.child_id].append(_corridor_door(corridor.points[-1], corridor.points[-2]))

    for opening in openings:
        result[opening.room_id].append(_opening_door(by_id[opening.room_id], opening.direction))

    return result


def _connected(cells: set[Cell]) -> bool:
    if not cells:
        return False
    start = next(iter(cells))
    seen, stack = {start}, [start]
    while stack:
        x, y = stack.pop()
        for dx, dy in STEPS.values():
            nxt = (x + dx, y + dy)
            if nxt in cells and nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return len(seen) == len(cells)


# --- one room ---------------------------------------------------------------

class _Furnisher:
    def __init__(self, room: RoomNode, doors: list[tuple[Cell, Cell]], rng) -> None:
        self.room = room
        self.rng = rng
        self.floor = floor_cells(room)
        self.solid = solid_cells(room)
        self.keep_clear = {cell for cell, _ in doors}
        self.keep_clear |= {(cell[0] + step[0], cell[1] + step[1]) for cell, step in doors}
        self.blocked: set[Cell] = set()
        self.props: list[Prop] = []
        self.budget = max(1, int(len(self.floor) * MAX_BLOCKED_SHARE))

    def add(self, kind: str, x: int, y: int, w: int = 1, h: int = 1,
            placement: str = "center", wall: Optional[str] = None) -> bool:
        prop = Prop(f"{self.room.id}-{len(self.props)}", self.room.id, kind, x, y, w, h, placement, wall)
        cells = set(prop.cells)
        if (len(self.blocked) + len(cells) > self.budget
                or not cells <= self.solid
                or cells & (self.blocked | self.keep_clear)
                or self._crowds(cells)
                or not _connected(self.floor - self.blocked - cells)):
            return False
        self.blocked |= cells
        self.props.append(prop)
        return True

    def _crowds(self, cells: set[Cell]) -> bool:
        return any(max(abs(x - bx), abs(y - by)) <= MIN_GAP
                   for x, y in cells for bx, by in self.blocked)

    def _walls_of(self, cell: Cell) -> list[str]:
        x, y = cell
        return [side for side, (dx, dy) in STEPS.items() if (x + dx, y + dy) not in self.solid]

    def corners(self, kinds: list[str], count: int) -> None:
        """Cells hemmed in on two perpendicular sides."""
        spots = [c for c in sorted(self.solid)
                 if (walls := self._walls_of(c)) and ({"N", "S"} & set(walls)) and ({"E", "W"} & set(walls))]
        self.rng.shuffle(spots)
        for cell in spots:
            if count <= 0:
                return
            if self.add(self.rng.choice(kinds), *cell, placement="corner", wall=self._walls_of(cell)[0]):
                count -= 1

    def along_walls(self, kinds: list[str], count: int, length: int = 1) -> None:
        """`length` cells deep out from the wall (beds) is 2; flat against it is 1."""
        spots = [(c, side) for c in sorted(self.solid) for side in self._walls_of(c)]
        self.rng.shuffle(spots)
        for (x, y), side in spots:
            if count <= 0:
                return
            dx, dy = STEPS[side]
            w, h = (length, 1) if dx else (1, length)
            left = x - (length - 1) if dx > 0 else x
            top = y - (length - 1) if dy > 0 else y
            if self.add(self.rng.choice(kinds), left, top, w, h, placement="wall", wall=side):
                count -= 1

    def center(self, kind: str, w: int = 1, h: int = 1) -> bool:
        return self.add(kind, self.room.x + (self.room.w - w) // 2, self.room.y + (self.room.h - h) // 2, w, h)

    def quarters(self, kind: str) -> None:
        """One prop centred in each quarter of the room, mirrored both ways."""
        room = self.room

        def pair(origin: int, size: int) -> tuple[int, ...]:
            inset = max(1, size // 4)
            low, high = origin + inset, origin + size - 1 - inset
            # too narrow for two with a gap between them: one down the middle
            return (low, high) if high - low > MIN_GAP else (origin + (size - 1) // 2,)

        for x in pair(room.x, room.w):
            for y in pair(room.y, room.h):
                self.add(kind, x, y)

    def rows(self, kind: str) -> None:
        """Parallel rows across the longer axis, with aisles between and around them."""
        room = self.room
        along_x = room.w >= room.h
        span, depth = (room.w, room.h) if along_x else (room.h, room.w)
        length = max(1, depth - 2)
        for offset in range(1, span - 1, MIN_GAP + 1):
            x, y = (room.x + offset, room.y + 1) if along_x else (room.x + 1, room.y + offset)
            w, h = (1, length) if along_x else (length, 1)
            # shorten a row that would overrun the budget or a doorway
            while not self.add(kind, x, y, w, h) and max(w, h) > 1:
                w, h = max(1, w - 1) if w > 1 else 1, max(1, h - 1) if h > 1 else 1


# --- themes -----------------------------------------------------------------

def _great_hall(f: _Furnisher) -> None:
    f.quarters("pillar")
    f.along_walls(["fireplace"], 1)
    f.along_walls(["brazier", "statue"], 2)


def _shrine(f: _Furnisher) -> None:
    f.center("altar") or f.along_walls(["altar"], 1)
    f.corners(["brazier"], 2)
    f.along_walls(["statue"], 1)
    f.along_walls(["urns"], 2)


def _fountain_court(f: _Furnisher) -> None:
    size = 2 if len(f.floor) >= 36 and f.room.w % 2 == 0 and f.room.h % 2 == 0 else 1
    f.center("fountain", size, size)
    f.quarters("statue")


def _library(f: _Furnisher) -> None:
    f.rows("bookshelf")
    f.along_walls(["bookshelf"], 3)
    f.corners(["table"], 1)


def _armory(f: _Furnisher) -> None:
    f.along_walls(["weaponRack"], 4)
    if len(f.floor) >= 30:
        f.center("weaponRack", 2, 1)
    f.corners(["crates", "barrels"], 2)
    f.along_walls(["chest"], 1)


def _storeroom(f: _Furnisher) -> None:
    kinds = ["crates", "barrels", "sacks"]
    f.along_walls(["chest", "urns"], 1)
    f.corners(kinds, 3)
    f.along_walls(kinds, max(1, len(f.floor) // 8))


def _barracks(f: _Furnisher) -> None:
    f.along_walls(["bed"], 4, length=2)
    f.center("table", 2, 1)
    f.along_walls(["chest"], 2)
    f.along_walls(["fireplace"], 1)
    f.corners(["crates", "barrels"], 1)


def _crypt(f: _Furnisher) -> None:
    room = f.room
    for x in (room.x + 1, room.x + room.w - 2):
        f.add("sarcophagus", x, room.y + (room.h - 2) // 2, 1, 2)
    f.center("statue")
    f.corners(["brazier"], 2)
    f.along_walls(["urns", "bones"], 2)


def _throne_room(f: _Furnisher) -> None:
    f.along_walls(["throne"], 1)
    f.quarters("pillar")
    f.corners(["brazier"], 2)
    f.along_walls(["chest", "statue"], 2)


def _forge(f: _Furnisher) -> None:
    f.center("anvil")
    f.along_walls(["fireplace"], 1)
    f.along_walls(["table", "weaponRack"], 2)
    f.corners(["crates", "barrels"], 2)


def _laboratory(f: _Furnisher) -> None:
    f.center("cauldron")
    f.along_walls(["bookshelf", "table"], 3)
    f.corners(["urns"], 2)


def _prison(f: _Furnisher) -> None:
    f.along_walls(["cage"], 4)
    f.corners(["bones"], 2)


def _cavern(f: _Furnisher) -> None:
    f.corners(["crystals"], 2)
    f.along_walls(["crystals", "rubble"], 3)


def _ruin(f: _Furnisher) -> None:
    f.along_walls(["rubble"], 3)
    f.corners(["bones", "urns"], 2)


def _well_room(f: _Furnisher) -> None:
    f.center("well")
    f.along_walls(["barrels", "sacks", "urns"], 2)


def _camp(f: _Furnisher) -> None:
    f.center("brazier")
    f.along_walls(["bedroll"], 3, length=2)
    f.corners(["sacks", "crates", "chest"], 2)


def _cell(f: _Furnisher) -> None:
    f.corners(["barrels", "sacks", "crates", "urns", "bones", "rubble"], 1)


# name -> (builder, minimum floor cells, allowed shapes)
THEMES = {
    "greatHall": (_great_hall, 24, ("rect", "circle", "octagon")),
    "shrine": (_shrine, 16, ("rect", "circle", "octagon")),
    "fountainCourt": (_fountain_court, 21, ("circle", "octagon", "rect")),
    "library": (_library, 20, ("rect",)),
    "armory": (_armory, 12, ("rect", "octagon")),
    "storeroom": (_storeroom, 9, ("rect", "circle", "octagon")),
    "barracks": (_barracks, 20, ("rect",)),
    "crypt": (_crypt, 20, ("rect", "octagon")),
    "throneRoom": (_throne_room, 24, ("rect", "octagon")),
    "forge": (_forge, 16, ("rect", "octagon")),
    "laboratory": (_laboratory, 16, ("rect", "circle", "octagon")),
    "prison": (_prison, 16, ("rect",)),
    "cavern": (_cavern, 12, ("circle", "octagon")),
    "ruin": (_ruin, 12, ("rect", "circle", "octagon")),
    "wellRoom": (_well_room, 9, ("rect", "circle", "octagon")),
    "camp": (_camp, 16, ("rect", "circle", "octagon")),
}
SMALL_ROOM_THEME = "cell"

# the piece(s) a theme needs for its name to be true
DEFINING_PROPS = {
    "greatHall": {"pillar"},
    "shrine": {"altar"},
    "fountainCourt": {"fountain"},
    "library": {"bookshelf"},
    "armory": {"weaponRack"},
    "storeroom": {"crates", "barrels", "sacks"},
    "barracks": {"bed"},
    "crypt": {"sarcophagus"},
    "throneRoom": {"throne"},
    "forge": {"anvil"},
    "laboratory": {"cauldron"},
    "prison": {"cage"},
    "cavern": {"crystals"},
    "ruin": {"rubble"},
    "wellRoom": {"well"},
    "camp": {"bedroll"},
}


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
        eligible = [name for name, (_, minimum, shapes) in THEMES.items()
                    if len(floor) >= minimum and room.shape in shapes]
        # least used first, so one dungeon does not become five libraries
        rng.shuffle(eligible)
        eligible.sort(key=used.__getitem__)

        for theme in eligible:
            furnisher = _Furnisher(room, doors[room.id], rng)
            THEMES[theme][0](furnisher)
            if any(p.kind in DEFINING_PROPS[theme] for p in furnisher.props):
                used[theme] += 1
                break
        else:
            theme = SMALL_ROOM_THEME
            furnisher = _Furnisher(room, doors[room.id], rng)
            _cell(furnisher)

        themes[room.id] = theme
        props.extend(furnisher.props)

    return themes, props


def describe(theme: str, props: Iterable[Prop]) -> str:
    """Compact "theme: kind xN where" summary for the narrative prompt."""
    counts: dict[tuple[str, str], int] = {}
    for prop in props:
        key = (prop.kind, prop.placement)
        counts[key] = counts.get(key, 0) + 1
    items = ", ".join(f"{kind}{f' x{n}' if n > 1 else ''} {where}" for (kind, where), n in counts.items())
    return f"{theme}: {items}" if items else theme

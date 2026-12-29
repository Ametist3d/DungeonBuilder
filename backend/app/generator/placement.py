"""Room geometry and the rules every prop placement has to satisfy.

A prop is a `length` x `depth` rectangle centred anywhere in the room and turned
so that its back points along `facing` (degrees in grid axes: 0 east, 90 south,
180 west, 270 north). The cells it covers are the ones that block movement.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Optional

from .catalog import CATALOG, WALL
from .entities import Corridor, Opening, RoomNode

Cell = tuple[int, int]

MIN_GAP = 1  # free cells between two groups, diagonals included
INSET = 0.2  # how far inside its rectangle a drawing really reaches its corners
STEPS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}


# --- room geometry (mirrors insideRoom() in the web client) ----------------

def radius(room: RoomNode) -> float:
    return min(room.w, room.h) / 2 - 0.05


def centre(room: RoomNode) -> tuple[float, float]:
    return room.x + room.w / 2, room.y + room.h / 2


def inside(room: RoomNode, x: float, y: float) -> bool:
    if not (room.x <= x <= room.x + room.w and room.y <= y <= room.y + room.h):
        return False
    if room.shape == "rect":
        return True

    r = radius(room)
    cx, cy = centre(room)
    dx, dy = abs(x - cx), abs(y - cy)
    if room.shape == "circle":
        return math.hypot(dx, dy) <= r
    return dx <= r and dy <= r and dx + dy <= r + r * (math.sqrt(2) - 1)


def floor_cells(room: RoomNode) -> set[Cell]:
    return {
        (x, y)
        for y in range(room.y, room.y + room.h)
        for x in range(room.x, room.x + room.w)
        if inside(room, x + 0.5, y + 0.5)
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


def connected(cells: set[Cell]) -> bool:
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


def open_side(piece: Iterable[Cell], free: set[Cell]) -> bool:
    """Whether someone on the free floor can stand next to the piece."""
    return any((x + dx, y + dy) in free for x, y in piece for dx, dy in STEPS.values())


# --- rectangles --------------------------------------------------------------

def unit(degrees: float) -> tuple[float, float]:
    a = math.radians(degrees)
    return round(math.cos(a), 9), round(math.sin(a), 9)


@dataclass(frozen=True)
class Spot:
    """Where one prop would stand."""

    kind: str
    cx: float
    cy: float
    facing: float

    def corners(self, inset: float = 0.0) -> list[tuple[float, float]]:
        kind = CATALOG[self.kind]
        bx, by = unit(self.facing)
        half_l, half_d = kind.length / 2 - inset, kind.depth / 2 - inset
        return [(self.cx - by * sl * half_l + bx * sd * half_d, self.cy + bx * sl * half_l + by * sd * half_d)
                for sl in (-1, 1) for sd in (-1, 1)]

    def cells(self) -> frozenset[Cell]:
        kind = CATALOG[self.kind]
        bx, by = unit(self.facing)
        half_l, half_d = kind.length / 2 + 0.15, kind.depth / 2 + 0.15
        reach = int(math.ceil(math.hypot(half_l, half_d))) + 1
        found = set()
        for x in range(int(self.cx) - reach, int(self.cx) + reach + 1):
            for y in range(int(self.cy) - reach, int(self.cy) + reach + 1):
                dx, dy = x + 0.5 - self.cx, y + 0.5 - self.cy
                if abs(dy * bx - dx * by) <= half_l and abs(dx * bx + dy * by) <= half_d:
                    found.add((x, y))
        return frozenset(found or {(int(math.floor(self.cx)), int(math.floor(self.cy)))})


def wall_spot(room: RoomNode, kind: str, angle: float) -> Optional[Spot]:
    """The prop backed against whatever wall lies in `angle` from the room's middle."""
    spec = CATALOG[kind]
    half_l, half_d = spec.length / 2, spec.depth / 2
    cx, cy = centre(room)
    ux, uy = unit(angle)

    if room.shape == "circle":
        r = radius(room)
        if half_l >= r:
            return None
        # both back corners touch the curve
        out = math.sqrt(r * r - half_l * half_l) - half_d - 0.02
        return Spot(kind, cx + ux * out, cy + uy * out, angle % 360) if out >= 0 else None

    if room.shape == "rect":
        walls = [(0, room.w / 2, room.h / 2), (90, room.h / 2, room.w / 2),
                 (180, room.w / 2, room.h / 2), (270, room.h / 2, room.w / 2)]
    else:
        r = radius(room)
        walls = [(k * 45, r, r * math.tan(math.radians(22.5))) for k in range(8)]

    hit = None
    for facing, distance, half_side in walls:
        nx, ny = unit(facing)
        towards = ux * nx + uy * ny
        if towards > 1e-6 and (hit is None or distance / towards < hit[0]):
            hit = distance / towards, facing, distance, half_side
    _, facing, distance, half_side = hit
    if half_side < half_l - 0.3 or distance < spec.depth:
        return None

    nx, ny = unit(facing)
    tx, ty = -ny, nx
    along = (ux * tx + uy * ty) * hit[0]
    limit = max(0.0, half_side - half_l)
    along = max(-limit, min(limit, along))
    if room.shape == "rect":  # line up with the cells along the wall
        along = max(-limit, min(limit, math.floor(along + half_side - half_l + 0.5) - half_side + half_l))
    out = distance - half_d
    return Spot(kind, cx + nx * out + tx * along, cy + ny * out + ty * along, float(facing))


# --- the room being furnished -------------------------------------------------

class Board:
    """Accepts props one group at a time, keeping the room walkable."""

    def __init__(self, room: RoomNode, doors: list[tuple[Cell, Cell]], share: float) -> None:
        self.room = room
        self.floor = floor_cells(room)
        self.keep_clear = {cell for cell, _ in doors}
        self.keep_clear |= {(cell[0] + step[0], cell[1] + step[1]) for cell, step in doors}
        if len(self.floor) >= 20:  # two steps of open floor from every opening, sideways too
            self.keep_clear |= {(x + dx, y + dy) for (x, y), _ in doors for dx, dy in STEPS.values()}
        self.doors = doors
        self.budget = max(1, int(len(self.floor) * share))
        self.spots: list[tuple[Spot, int, int]] = []  # spot, group, set
        self.blocked: set[Cell] = set()
        self.groups: dict[int, set[Cell]] = {}
        self.next_group = 0
        self.next_set = 0

    def count(self, kind: str) -> int:
        return sum(s.kind == kind for s, _, _ in self.spots)

    def has(self, kinds: Iterable[str]) -> bool:
        wanted = set(kinds)
        return any(s.kind in wanted for s, _, _ in self.spots)

    def open_cells(self) -> set[Cell]:
        """Cells a new group may use."""
        gap = range(-MIN_GAP, MIN_GAP + 1)
        crowded = {(x + dx, y + dy) for x, y in self.blocked for dx in gap for dy in gap}
        return self.floor - self.keep_clear - crowded

    def fits(self, spot: Spot, cells: frozenset[Cell], taken: set[Cell], others: set[Cell]) -> bool:
        if len(taken) + len(cells) > self.budget or not cells <= self.floor:
            return False
        if cells & (taken | self.keep_clear):
            return False
        if not all(inside(self.room, x, y) for x, y in spot.corners(INSET)):
            return False
        if CATALOG[spot.kind].stands == WALL and not self.backs_wall(spot):
            return False
        return not any(max(abs(x - a), abs(y - b)) <= MIN_GAP for x, y in cells for a, b in others)

    def backs_wall(self, spot: Spot) -> bool:
        bx, by = unit(spot.facing)
        kind = CATALOG[spot.kind]
        reach = kind.depth / 2 + 0.75
        return not inside(self.room, spot.cx + bx * reach, spot.cy + by * reach)

    def place(self, spots: list[Spot], group: Optional[int] = None) -> Optional[list[int]]:
        """Adds all of the spots or none of them.

        Without `group` each spot starts a group of its own (they must keep apart);
        with it they join that group and may touch it. Returns the groups used.
        """
        if not spots:
            return None
        taken = set(self.blocked)
        added: list[tuple[Spot, frozenset[Cell], int]] = []
        number = self.next_group
        for spot in spots:
            cells = spot.cells()
            target = number if group is None else group
            others = taken - self.groups.get(target, set())
            if group is not None:
                others -= {c for _, more, _ in added for c in more}
            if not self.fits(spot, cells, taken, others):
                return None
            taken |= cells
            added.append((spot, cells, target))
            number += group is None
        free = self.floor - taken
        if not connected(free):
            return None
        # loot can be kept in any piece, so none may be walled in by the others
        pieces = [s.cells() for s, _, _ in self.spots] + [cells for _, cells, _ in added]
        if not all(open_side(piece, free) for piece in pieces):
            return None

        for spot, cells, target in added:
            self.spots.append((spot, target, self.next_set))
            self.groups.setdefault(target, set()).update(cells)
        self.blocked = taken
        self.next_group = max(self.next_group, number)
        self.next_set += 1
        return [target for _, _, target in added]

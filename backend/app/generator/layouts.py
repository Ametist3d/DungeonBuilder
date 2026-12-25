"""Arranges a room's props, either as a mirrored template or freely.

Symmetric rooms use a template for their shape (hall, court, ring or gallery):
royal pieces and furniture placed in mirrored sets along the axis that leads to
the room's head wall.

Free rooms are covered with placement blocks; the largest props are placed
first, then ever smaller ones, alone or in groups (rows and corners of
furniture, heaps of junk).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .catalog import CATALOG, FREE, LEAN, ONE_PER_ROOM, STACKABLE, WALL
from .placement import Board, Spot, centre, radius, unit, wall_spot


@dataclass(frozen=True)
class Kit:
    """What a theme furnishes with, each role in order of preference."""

    required: tuple[str, ...]        # one of these must be there for the theme to hold
    centre: tuple[str, ...] = ()
    head: tuple[str, ...] = ()       # at the far end of the room
    flank: tuple[str, ...] = ()      # beside the head
    pillar: bool = False
    wall: tuple[str, ...] = ()
    corner: tuple[str, ...] = ()
    junk: tuple[str, ...] = ()
    symmetric: float = 0.0           # chance of a mirrored template


KITS: dict[str, Kit] = {
    "greatHall": Kit(("pillar",), ("banquetTable", "table"), ("fireplace", "colossus"),
                     ("statue", "brazier"), True, ("bench", "shelves", "bigChest"), ("brazier",),
                     ("barrels", "urns"), 0.85),
    "shrine": Kit(("altar",), ("altar",), ("colossus", "statue"), ("brazier", "statue"), True,
                  ("bench", "statue"), ("brazier",), ("urns",), 0.85),
    "fountainCourt": Kit(("grandFountain", "fountain"), ("grandFountain", "fountain"), ("colossus", "statue"),
                         ("statue",), True, ("bench", "statue"), ("statue", "brazier"), ("urns",), 0.85),
    "throneRoom": Kit(("throneDais", "throne"), (), ("throneDais", "throne"), ("colossus", "statue", "brazier"),
                      True, ("bigChest", "bench", "statue"), ("brazier",), ("urns",), 0.85),
    "crypt": Kit(("tomb", "sarcophagus"), ("tomb", "sarcophagus"), ("altar", "colossus"), ("brazier",), True,
                 ("statue",), ("brazier",), ("urns", "bones", "rubble"), 0.85),
    "library": Kit(("bookshelf",), ("banquetTable", "table"), ("fireplace",), (), False,
                   ("bookshelf", "shelves"), ("chair",), (), 0.5),
    "armory": Kit(("weaponRack",), ("table",), (), (), False,
                  ("weaponRack", "workbench", "bigChest"), ("chest",), ("crates", "barrels"), 0.5),
    "barracks": Kit(("bed",), ("table", "bench"), ("fireplace",), (), False,
                    ("bed", "wardrobe", "bigChest"), ("chest",), ("crates", "sacks"), 0.5),
    "forge": Kit(("anvil",), ("anvil",), ("fireplace",), (), False,
                 ("workbench", "weaponRack", "woodpile"), (), ("crates", "barrels", "rubble"), 0.3),
    "laboratory": Kit(("cauldron",), ("cauldron",), ("fireplace",), (), False,
                      ("shelves", "workbench", "bookshelf"), ("chair",), ("urns", "crates"), 0.4),
    "prison": Kit(("cage",), (), (), (), False, ("cage",), (), ("bones", "rubble"), 0.4),
    "storeroom": Kit(("crates", "barrels", "sacks", "urns"), (), (), (), False,
                     ("shelves", "woodpile", "bigChest"), (), ("crates", "barrels", "sacks", "urns")),
    "cavern": Kit(("crystals",), ("rubblePile",), (), (), False, (), (), ("crystals", "rubble")),
    "ruin": Kit(("rubble", "rubblePile"), ("rubblePile",), (), (), True, (), (), ("rubble", "bones", "urns")),
    "wellRoom": Kit(("well",), ("well",), (), (), False, ("bench", "woodpile"), (), ("barrels", "sacks")),
    "camp": Kit(("bedroll",), ("brazier",), (), (), False, ("bedroll",), ("chest",), ("sacks", "crates")),
    "cell": Kit((), (), (), (), False, (), (), ("crates", "barrels", "sacks", "urns", "bones", "rubble")),
}

SHARE_SMALL = 0.3  # of a small room's floor that props may block
SHARE_BIG = 0.45
ENOUGH = 0.3       # a free room keeps filling up to here
ATTEMPTS = 6


# --- symmetric templates -----------------------------------------------------

def _mirror(room, spot: Spot, axis: float) -> Spot:
    """Reflection across the line through the room's middle that runs along `axis`."""
    cx, cy = centre(room)
    ux, uy = unit(axis)
    dx, dy = spot.cx - cx, spot.cy - cy
    along = dx * ux + dy * uy
    return Spot(spot.kind, round(cx + 2 * along * ux - dx, 6), round(cy + 2 * along * uy - dy, 6),
                (2 * axis - spot.facing) % 360)


def _orbit(room, spot: Spot, axis: float, fold: str) -> list[Spot]:
    spots = [spot]
    if fold in ("two", "four"):
        spots += [_mirror(room, s, axis) for s in spots]
    if fold == "four":
        spots += [_mirror(room, s, axis + 90) for s in spots]
    unique: dict[tuple[float, float], Spot] = {}
    for s in spots:
        unique.setdefault((round(s.cx, 3), round(s.cy, 3)), s)
    return list(unique.values())


def _extent(room, axis: float) -> tuple[float, float]:
    """Half the room's size along the axis and across it."""
    if room.shape != "rect":
        return radius(room), radius(room)
    return (room.w / 2, room.h / 2) if round(axis) % 180 == 0 else (room.h / 2, room.w / 2)


def _at(room, kind: str, axis: float, along: float, across: float, facing: float) -> Spot:
    """A spot given relative to the middle, snapped to the cells unless it lies on an axis."""
    cx, cy = centre(room)
    ux, uy = unit(axis)
    spot = Spot(kind, cx + ux * along - uy * across, cy + uy * along + ux * across, facing % 360)
    xs, ys = [x for x, _ in spot.corners()], [y for _, y in spot.corners()]
    x, y = spot.cx, spot.cy
    if abs(x - cx) > 0.3:
        x += round(min(xs)) - min(xs)
    if abs(y - cy) > 0.3:
        y += round(min(ys)) - min(ys)
    return Spot(kind, x, y, spot.facing)


class _Template:
    def __init__(self, board: Board, rng, axis: float) -> None:
        self.board, self.rng, self.axis = board, rng, axis
        self.room = board.room
        self.long, self.wide = _extent(board.room, axis)

    def mirrored(self, spot, fold: str) -> bool:
        return spot is not None and bool(self.board.place(_orbit(self.room, spot, self.axis, fold)))

    def against(self, kinds, offset: float, fold: str = "two") -> bool:
        """The first of `kinds` that fits the wall `offset` degrees from the axis, with its images."""
        for kind in kinds:
            spot = wall_spot(self.room, kind, self.axis + offset)
            if spot is None:
                continue
            if kind in ONE_PER_ROOM and (self.board.count(kind)
                                         or len(_orbit(self.room, spot, self.axis, fold)) > 1):
                continue
            if self.mirrored(spot, fold):
                return True
        return False

    def middle(self, kinds, facing: float) -> None:
        for kind in kinds:
            if self.board.place([_at(self.room, kind, self.axis, 0, 0, facing)]):
                return

    def free(self, kind: str, along: float, across: float, fold: str) -> bool:
        """`along` and `across` are fractions of the room's half size."""
        return self.mirrored(_at(self.room, kind, self.axis, along * self.long, across * self.wide, self.axis), fold)

    def companions(self) -> None:
        """Statues, or loose goods, beside the pillars."""
        if self.rng.random() >= 0.5:
            return
        pillars = [(s, g) for s, g, _ in self.board.spots if s.kind == "pillar"]
        statues = self.rng.random() < 0.5
        goods = self.rng.choice(("urns", "crates", "sacks"))
        cx, _ = centre(self.room)
        for spot, group in pillars:
            if statues:
                outward = math.copysign(1, spot.cx - cx)
                self.board.place([Spot("statue", spot.cx + outward, spot.cy, self.axis)], group)
            elif self.rng.random() < 0.6:
                dx, dy = self.rng.choice(((1, 0), (-1, 0), (0, 1), (0, -1)))
                self.board.place([Spot(goods, spot.cx + dx, spot.cy + dy, self.rng.randrange(4) * 90)], group)


def _hall(t: _Template, kit: Kit) -> None:
    """Head at the far wall, two files of pillars leading to it, furniture along the sides."""
    t.against(kit.head, 0)
    for offset in (35, 45):
        if t.against(kit.flank, offset):
            break
    if kit.centre and not kit.head:
        t.middle(kit.centre, t.axis)
    if kit.pillar:
        across = t.rng.choice((0.45, 0.6))
        for along in (0.45, -0.3):
            t.free("pillar", along, across, "two")
        t.companions()
    if kit.head and kit.centre:
        t.middle(kit.centre, t.axis + 90)
    for offset in (90, 130, 60):
        t.against(kit.wall, offset)


def _court(t: _Template, kit: Kit) -> None:
    """A centrepiece with four of everything around it."""
    t.middle(kit.centre or kit.head, t.axis)
    if kit.pillar:
        at = t.rng.choice((0.5, 0.65))
        t.free("pillar", at, at, "four")
        t.companions()
    for offset in (45, 40):
        if t.against(kit.corner, offset, "four"):
            break
    if kit.head and kit.centre:
        t.against(kit.head, 0)
    t.against(kit.wall, 0, "four")
    t.against(kit.wall, 90, "two")


def _ring(t: _Template, kit: Kit) -> None:
    """Pieces circling the middle, furniture turned to the wall behind each."""
    t.middle(kit.centre or kit.head, t.axis)
    count = t.rng.choice((4, 6, 8))
    reach = radius(t.room) * 0.55
    if kit.pillar:
        for k in range(count // 2):
            angle = math.radians((k + 0.5) * 360 / count)
            t.mirrored(_at(t.room, "pillar", t.axis, reach * math.cos(angle), reach * math.sin(angle), t.axis), "two")
    if kit.head and kit.centre:
        t.against(kit.head, 0)
    for k in range(1, count // 2 + 1):
        t.against(kit.wall, k * 360 / count)
    for offset in (45, 135):
        t.against(kit.corner, offset)


def _gallery(t: _Template, kit: Kit) -> None:
    """Facing rows of furniture down both sides with the middle kept for the work table."""
    t.against(kit.head, 0)
    for offset in (90, 55, 125, 150, 30):
        t.against(kit.wall, offset)
    t.middle(kit.centre, t.axis)
    for offset in (45, 135):
        t.against(kit.corner, offset)


TEMPLATES = {
    "rect": (_hall, _court, _gallery),
    "circle": (_ring, _hall, _court),
    "octagon": (_ring, _hall, _court, _gallery),
}


def _head_angle(board: Board, rng) -> float:
    """Towards the wall opposite a door, so the room faces whoever walks in."""
    if not board.doors:
        return rng.randrange(4) * 90.0
    _, step = rng.choice(board.doors)
    return math.degrees(math.atan2(step[1], step[0])) % 360


def _symmetric(board: Board, kit: Kit, rng) -> None:
    template = _Template(board, rng, _head_angle(board, rng))
    rng.choice(TEMPLATES[board.room.shape])(template, kit)


# --- free arrangement ---------------------------------------------------------

def _blocks(board: Board, rng) -> list[tuple[int, int, int, int]]:
    """Covers the open floor with rectangles of up to eight cells, an aisle apart, largest first."""
    open_cells = board.open_cells()
    blocks = []
    while open_cells:
        best, best_score = None, None
        for x, y in sorted(open_cells):
            for w in range(1, 5):
                for h in range(1, 5):
                    if w * h > 8:
                        continue
                    if not all((x + i, y + j) in open_cells for i in range(w) for j in range(h)):
                        continue
                    score = (w * h, rng.random())
                    if best_score is None or score > best_score:
                        best, best_score = (x, y, w, h), score
        x, y, w, h = best
        blocks.append(best)
        open_cells -= {(x + i, y + j) for i in range(-1, w + 1) for j in range(-1, h + 1)}
    return blocks


def _sizes(kind: str, facing: int) -> tuple[int, int]:
    """Cells along x and y when turned by a quarter."""
    spec = CATALOG[kind]
    return (spec.depth, spec.length) if facing in (0, 180) else (spec.length, spec.depth)


def _in_block(board: Board, kind: str, block, rng) -> list[Spot]:
    """Every way the prop can stand inside the block, wall sides first."""
    spec = CATALOG[kind]
    x, y, w, h = block
    spots = []
    for facing in (0, 90, 180, 270):
        width, height = _sizes(kind, facing)
        for i in range(w - width + 1):
            for j in range(h - height + 1):
                spot = Spot(kind, x + i + width / 2, y + j + height / 2, float(facing))
                walled = board.backs_wall(spot)
                if spec.stands == WALL and not walled:
                    continue
                if spec.stands == LEAN and not walled and rng.random() > 0.2:
                    continue
                spots.append((walled or spec.stands == FREE, rng.random(), spot))
    spots.sort(key=lambda item: item[:2], reverse=True)
    return [spot for _, _, spot in spots]


def _extend(board: Board, kind: str, group: int, rng) -> None:
    """Grows a row or a corner of the same furniture next to the first piece."""
    stands = CATALOG[kind].stands
    for _ in range(rng.choice((0, 1, 1, 2))):
        near = {(x + dx, y + dy) for x, y in board.groups[group] for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        spots = set()
        for x, y in near - board.blocked:
            for facing in (0, 90, 180, 270):
                width, height = _sizes(kind, facing)
                for i in range(width):
                    for j in range(height):
                        spot = Spot(kind, x - i + width / 2, y - j + height / 2, float(facing))
                        if stands == FREE or board.backs_wall(spot):
                            spots.add(spot)
        ordered = sorted(spots, key=lambda s: (s.cx, s.cy, s.facing))
        rng.shuffle(ordered)
        if not any(board.place([s], group) for s in ordered):
            return


def _wanted(board: Board, kind: str) -> bool:
    if kind in ONE_PER_ROOM:
        return not board.count(kind)
    limit = {"statue": 2, "brazier": 2, "colossus": 1, "chair": 2, "pillar": 4}.get(kind, 6)
    return board.count(kind) < limit


def _pool(kit: Kit) -> list[str]:
    pool = [*kit.centre, *kit.head, *kit.wall, *kit.corner, *kit.flank]
    if kit.pillar:
        pool.append("pillar")
    return list(dict.fromkeys(pool))


def _stand_alone(board: Board, kind: str, blocks, rng) -> bool:
    """One prop (with its row or corner) wherever it fits: a wall or a block."""
    spec = CATALOG[kind]
    spots: list[Spot] = []
    if spec.stands != FREE:  # works against curved and slanted walls too
        angles = list(range(0, 360, 15))
        rng.shuffle(angles)
        spots = [s for s in (wall_spot(board.room, kind, a) for a in angles) if s is not None]
    if spec.stands != WALL:
        free = [s for block in blocks for s in _in_block(board, kind, block, rng)]
        spots = free + spots if spec.stands == FREE else spots + free
    for spot in spots:
        groups = board.place([spot])
        if groups:
            if kind in STACKABLE:
                _extend(board, kind, groups[0], rng)
            return True
    return False


def _heap(board: Board, kit: Kit, rng) -> bool:
    """An irregular pile of junk, started in open floor and grown cell by cell."""
    seeds = sorted(board.open_cells())
    rng.shuffle(seeds)
    kind = rng.choice(kit.junk)

    def piece(cell, name):
        tilt = rng.randrange(-15, 16)
        return Spot(name, cell[0] + 0.5, cell[1] + 0.5, (rng.randrange(4) * 90 + tilt) % 360)

    for seed in seeds:
        groups = board.place([piece(seed, kind)])
        if not groups:
            continue
        for _ in range(rng.randint(1, 4)):
            own = board.groups[groups[0]]
            edge = sorted({(x + dx, y + dy) for x, y in own for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
                          - board.blocked)
            rng.shuffle(edge)
            name = rng.choice(kit.junk)
            if not any(board.place([piece(c, name)], groups[0]) for c in edge):
                break
        return True
    return False


def _free(board: Board, kit: Kit, rng) -> None:
    # what the theme needs comes first, then everything else from the largest down
    order = sorted(_pool(kit), key=lambda k: (k not in kit.required, -CATALOG[k].cells, rng.random()))
    limit = len(board.floor) * ENOUGH

    placed = True
    while placed and len(board.blocked) < limit:
        placed = False
        blocks = _blocks(board, rng)
        for kind in order:
            if len(board.blocked) >= limit:
                break
            if not _wanted(board, kind) or (board.count(kind) and rng.random() < 0.5):
                continue
            if _stand_alone(board, kind, blocks, rng):
                placed = True
                blocks = _blocks(board, rng)
        if kit.junk and len(board.blocked) < limit and _heap(board, kit, rng):
            placed = True


# --- one room -----------------------------------------------------------------

def arrange(room, doors, theme: str, rng) -> tuple[Board, bool] | None:
    """The best of a few arrangements of the theme, or None if it cannot hold here.

    Returns the board and whether it came from a mirrored template.
    """
    kit = KITS[theme]
    symmetric = rng.random() < kit.symmetric
    share = SHARE_BIG if room.w * room.h >= 20 else SHARE_SMALL
    # if no template can show the theme here, arrange it freely instead
    for mirrored in ([True, False] if symmetric else [False]):
        best = None
        for _ in range(ATTEMPTS):
            board = Board(room, doors, share)
            (_symmetric if mirrored else _free)(board, kit, rng)
            if not board.spots or (kit.required and not board.has(kit.required)):
                continue
            size = max(CATALOG[s.kind].cells for s, _, _ in board.spots)
            fill = min(len(board.blocked) / len(board.floor), ENOUGH)
            score = (fill >= 0.18, size, fill, rng.random())
            if best is None or score > best[0]:
                best = score, board
        if best is not None:
            return best[1], mirrored
    return None

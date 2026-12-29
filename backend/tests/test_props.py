"""Run from backend/:  python -m unittest discover -s tests -v"""

import functools
import unittest

from app.generator.catalog import CATALOG, STACKABLE, UNIFORM_KINDS, WALL
from app.generator.layouts import KITS, SHARE_BIG, arrange
from app.generator.pipeline import SIZE_TARGETS, generate_dungeon
from app.generator.placement import (
    INSET, MIN_GAP, Spot, centre, connected, doorways, floor_cells, inside, unit,
)
from app.generator.props import DEFINING_PROPS, THEMES, VARIANTS, furnish
from app.generator.rng import make_rng

SHAPE_MIXES = ((60, 20, 20), (100, 0, 0), (0, 100, 0), (0, 0, 100))


def dungeons(count: int = 12):
    for size, (low, high) in SIZE_TARGETS.items():
        for mix in SHAPE_MIXES:
            for index in range(count):
                seed = f"{size}-{index}"
                target = make_rng(seed + "#count").randint(low, high)
                rooms, corridors, entrance, exit_ = generate_dungeon(seed, target, 30, shape_weights=mix)
                yield seed, rooms, corridors, (entrance, exit_)


@functools.lru_cache(maxsize=None)
def furnished():
    """Every test dungeon with its furniture; generated once, furnishing is deterministic."""
    return [(seed, rooms, corridors, openings, *furnish(rooms, corridors, openings, seed))
            for seed, rooms, corridors, openings in dungeons()]


def rooms_with_props():
    for seed, rooms, corridors, openings, themes, props in furnished():
        doors = doorways(rooms, corridors, openings)
        for room in rooms:
            yield seed, room, doors[room.id], themes[room.id], [p for p in props if p.room_id == room.id]


def reachable(start, free):
    seen, stack = {start}, [start]
    while stack:
        x, y = stack.pop()
        for nxt in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if nxt in free and nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


class FurnishTests(unittest.TestCase):
    def test_props_never_break_a_room(self):
        placed = 0
        for seed, room, doors, _, props in rooms_with_props():
            floor = floor_cells(room)
            cells = [c for p in props for c in p.cells]
            blocked = set(cells)
            placed += len(props)
            with self.subTest(seed=seed, room=room.id):
                self.assertEqual(len(cells), len(blocked), "props overlap")
                self.assertLessEqual(blocked, floor, "prop off the floor")
                self.assertLessEqual(len(blocked), max(1, int(len(floor) * SHARE_BIG)))
                self.assertTrue(connected(floor - blocked), "room split in two")
                for cell, step in doors:
                    self.assertNotIn(cell, blocked, "doorway blocked")
                    self.assertNotIn((cell[0] + step[0], cell[1] + step[1]), blocked, "doorway approach blocked")
                if doors:
                    self.assertLessEqual({c for c, _ in doors}, reachable(doors[0][0], floor - blocked))
        self.assertGreater(placed, 0)

    def test_every_prop_keeps_an_open_side(self):
        for seed, room, _, _, props in rooms_with_props():
            free = floor_cells(room) - {c for p in props for c in p.cells}
            for p in props:
                with self.subTest(seed=seed, room=room.id, prop=p.id, kind=p.kind):
                    self.assertTrue(any(n in free for x, y in p.cells
                                        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))),
                                    "walled in, nothing in it can be reached")

    def test_drawings_stay_inside_the_walls(self):
        for seed, room, _, _, props in rooms_with_props():
            for p in props:
                with self.subTest(seed=seed, prop=p.id, kind=p.kind, shape=room.shape):
                    corners = Spot(p.kind, p.cx, p.cy, p.facing).corners(INSET)
                    self.assertTrue(all(inside(room, x, y) for x, y in corners))

    def test_wall_pieces_back_onto_a_wall(self):
        turned = 0
        for seed, room, _, _, props in rooms_with_props():
            for p in props:
                if CATALOG[p.kind].stands != WALL:
                    continue
                bx, by = unit(p.facing)
                reach = CATALOG[p.kind].depth / 2 + 0.75
                turned += p.facing % 90 != 0
                with self.subTest(seed=seed, prop=p.id, kind=p.kind, shape=room.shape):
                    self.assertFalse(inside(room, p.cx + bx * reach, p.cy + by * reach))
                    self.assertEqual(p.placement, "wall")
        self.assertGreater(turned, 0, "no wall piece follows a curved or slanted wall")

    def test_groups_keep_apart(self):
        for seed, room, _, _, props in rooms_with_props():
            for index, first in enumerate(props):
                for second in props[index + 1:]:
                    if first.group == second.group:
                        continue
                    closest = min(max(abs(ax - bx), abs(ay - by))
                                  for ax, ay in first.cells for bx, by in second.cells)
                    with self.subTest(seed=seed, room=room.id):
                        self.assertGreater(closest, MIN_GAP, f"{first.kind} crowds {second.kind}")

    def test_every_size_class_is_used_and_rooms_are_not_bare(self):
        sizes, shares = set(), []
        for _, room, _, _, props in rooms_with_props():
            sizes |= {CATALOG[p.kind].size for p in props}
            floor = floor_cells(room)
            if len(floor) >= 20:
                shares.append(sum(len(p.cells) for p in props) / len(floor))
        self.assertEqual(sizes, {"XS", "S", "M", "L", "XL"})
        self.assertGreater(sum(shares) / len(shares), 0.22)

    def test_symmetric_arrangements_are_mirrored(self):
        checked = 0
        for seed, rooms, corridors, openings in dungeons(count=3):
            doors = doorways(rooms, corridors, openings)
            for room in rooms:
                for theme in ("throneRoom", "fountainCourt", "shrine"):
                    result = arrange(room, doors[room.id], theme, make_rng(f"{seed}{room.id}{theme}"))
                    if result is None or not result[1]:
                        continue
                    cx, cy = centre(room)
                    spots = [s for s, _, _ in result[0].spots if s.kind not in ("urns", "crates", "sacks", "statue")]
                    here = {(s.kind, round(s.cx - cx, 2), round(s.cy - cy, 2)) for s in spots}
                    flipped_x = {(k, -x + 0.0, y) for k, x, y in here}
                    flipped_y = {(k, x, -y + 0.0) for k, x, y in here}
                    checked += 1
                    with self.subTest(seed=seed, room=room.id, theme=theme):
                        self.assertTrue(here == flipped_x or here == flipped_y)
        self.assertGreater(checked, 20)

    def test_furniture_forms_rows_and_corners(self):
        rows = corners = 0
        for _, _, _, _, props in rooms_with_props():
            groups = {}
            for p in props:
                if p.kind in STACKABLE:
                    groups.setdefault(p.group, []).append(p)
            for members in groups.values():
                if len(members) > 1:
                    turns = {p.facing % 180 for p in members}
                    rows += len(turns) == 1
                    corners += len(turns) > 1
        self.assertGreater(rows, 0)
        self.assertGreater(corners, 0)

    def test_drawings_match_or_differ(self):
        for seed, room, _, _, props in rooms_with_props():
            with self.subTest(seed=seed, room=room.id):
                for kind in UNIFORM_KINDS:
                    self.assertLessEqual(len({(p.variant, p.flip_x) for p in props if p.kind == kind}), 1)
                for p in props:
                    self.assertIn(p.variant, range(VARIANTS))

    def test_prop_ids_are_unique(self):
        for seed, *_, props in furnished():
            with self.subTest(seed=seed):
                self.assertEqual(len({p.id for p in props}), len(props))

    def test_theme_matches_the_furniture(self):
        for seed, room, _, theme, props in rooms_with_props():
            if theme in DEFINING_PROPS:
                with self.subTest(seed=seed, room=room.id, theme=theme):
                    self.assertTrue({p.kind for p in props} & DEFINING_PROPS[theme])

    def test_same_seed_gives_same_furniture(self):
        for seed, rooms, corridors, openings in dungeons(count=1):
            self.assertEqual(furnish(rooms, corridors, openings, seed),
                             furnish(rooms, corridors, openings, seed))

    def test_every_theme_and_kind_gets_used(self):
        themes, kinds = set(), set()
        for *_, found, props in furnished():
            themes |= set(found.values())
            kinds |= {p.kind for p in props}
        self.assertLessEqual(set(THEMES), themes)
        self.assertEqual(set(CATALOG) - kinds, set())

    def test_kits_name_only_known_props(self):
        for theme, kit in KITS.items():
            with self.subTest(theme=theme):
                named = {*kit.required, *kit.centre, *kit.head, *kit.flank, *kit.wall, *kit.corner, *kit.junk}
                self.assertLessEqual(named, set(CATALOG))


if __name__ == "__main__":
    unittest.main()

"""Run from backend/:  python -m unittest discover -s tests -v"""

import unittest

from app.generator.pipeline import SIZE_TARGETS, generate_dungeon
from app.generator.props import (
    DEFINING_PROPS, MAX_BLOCKED_SHARE, MIN_GAP, THEMES, _connected, doorways, floor_cells, furnish, solid_cells,
)
from app.generator.rng import make_rng

SHAPE_MIXES = ((60, 20, 20), (100, 0, 0), (0, 100, 0), (0, 0, 100))


def dungeons(count: int = 40):
    for size, (low, high) in SIZE_TARGETS.items():
        for mix in SHAPE_MIXES:
            for index in range(count):
                seed = f"{size}-{index}"
                target = make_rng(seed + "#count").randint(low, high)
                rooms, corridors, entrance, exit_ = generate_dungeon(seed, target, 30, shape_weights=mix)
                yield seed, rooms, corridors, (entrance, exit_)


class FurnishTests(unittest.TestCase):
    def test_props_never_break_a_room(self):
        placed = 0
        for seed, rooms, corridors, openings in dungeons():
            _, props = furnish(rooms, corridors, openings, seed)
            doors = doorways(rooms, corridors, openings)
            placed += len(props)

            for room in rooms:
                floor = floor_cells(room)
                cells = [c for p in props if p.room_id == room.id for c in p.cells]
                blocked = set(cells)
                with self.subTest(seed=seed, room=room.id):
                    self.assertEqual(len(cells), len(blocked), "props overlap")
                    self.assertLessEqual(blocked, solid_cells(room), "prop off the floor or through a wall")
                    self.assertLessEqual(len(blocked), max(1, int(len(floor) * MAX_BLOCKED_SHARE)))
                    for cell, step in doors[room.id]:
                        ahead = (cell[0] + step[0], cell[1] + step[1])
                        self.assertIn(cell, floor, "doorway outside the room")
                        self.assertNotIn(cell, blocked, "doorway blocked")
                        self.assertNotIn(ahead, blocked, "doorway approach blocked")
                    self.assertTrue(_connected(floor - blocked), "room split in two")

        self.assertGreater(placed, 0)

    def test_props_keep_their_distance(self):
        for seed, rooms, corridors, openings in dungeons():
            _, props = furnish(rooms, corridors, openings, seed)
            for index, first in enumerate(props):
                for second in props[index + 1:]:
                    if first.room_id != second.room_id:
                        continue
                    closest = min(max(abs(ax - bx), abs(ay - by))
                                  for ax, ay in first.cells for bx, by in second.cells)
                    with self.subTest(seed=seed, room=first.room_id):
                        self.assertGreater(closest, MIN_GAP, f"{first.kind} crowds {second.kind}")

    def test_theme_matches_the_furniture(self):
        for seed, rooms, corridors, openings in dungeons():
            themes, props = furnish(rooms, corridors, openings, seed)
            for room_id, theme in themes.items():
                if theme in DEFINING_PROPS:
                    kinds = {p.kind for p in props if p.room_id == room_id}
                    with self.subTest(seed=seed, room=room_id, theme=theme):
                        self.assertTrue(kinds & DEFINING_PROPS[theme])

    def test_same_seed_gives_same_furniture(self):
        for seed, rooms, corridors, openings in dungeons(count=3):
            self.assertEqual(furnish(rooms, corridors, openings, seed),
                             furnish(rooms, corridors, openings, seed))

    def test_every_theme_and_kind_gets_used(self):
        themes, kinds = set(), set()
        for seed, rooms, corridors, openings in dungeons():
            found, props = furnish(rooms, corridors, openings, seed)
            themes |= set(found.values())
            kinds |= {p.kind for p in props}
        self.assertLessEqual(set(THEMES), themes)
        self.assertLessEqual(set().union(*DEFINING_PROPS.values()) | {"chest", "fireplace", "urns", "bones"}, kinds)

    def test_every_room_gets_a_theme(self):
        for seed, rooms, corridors, openings in dungeons(count=3):
            themes, _ = furnish(rooms, corridors, openings, seed)
            self.assertEqual(set(themes), {room.id for room in rooms})


if __name__ == "__main__":
    unittest.main()

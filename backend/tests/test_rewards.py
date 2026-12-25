import unittest

from app.generator.props import Prop
from app.narrative.llm import DungeonNarrative, NarrativeContent, NarrativeLootItem, RoomNarrative
from app.narrative.rewards import CONTAINERS, apply_rewards


def prop(kind, room_id=1, index=0):
    return Prop(id=f"{room_id}-{index}", room_id=room_id, kind=kind, x=0, y=0, w=1, h=1,
                cells=((0, 0),), cx=index + 0.5, cy=1.5, facing=0, placement="center")


def narrate(content, props, seed="s"):
    narrative = DungeonNarrative(title="t", premise="p", rooms=[
        RoomNarrative(id=1, label="l", description="d", content=content)])
    return apply_rewards(narrative, props, seed).rooms[0].content


def loot_of(content):
    return [c for c in content if c.type == "loot"]


def item(kind):
    return NarrativeContent(type="loot", loot=[NarrativeLootItem(name="x", type=kind)])


class RewardTests(unittest.TestCase):
    def test_every_threat_gets_a_reward(self):
        for threat in ("enemy", "trap", "hazard"):
            self.assertEqual(len(loot_of(narrate([NarrativeContent(type=threat)], []))), 1)

    def test_quiet_room_without_stores_gets_nothing(self):
        self.assertEqual(loot_of(narrate([NarrativeContent(type="npc")], [prop("pillar")])), [])

    def test_stores_are_never_empty(self):
        for kind in ("chest", "bigChest", "weaponRack", "shelves"):
            [loot] = loot_of(narrate([], [prop(kind)]))
            self.assertEqual((loot.prop_id, loot.prop_kind, loot.at), ("1-0", kind, [0.5, 1.5]))
            self.assertIn(loot.loot[0].type, CONTAINERS[kind])

    def test_loot_goes_to_the_container_that_suits_it(self):
        props = [prop("shelves", index=0), prop("weaponRack", index=1), prop("pillar", index=2)]
        content = narrate([item("weapon"), item("hpPotion")], props)
        self.assertEqual([c.prop_kind for c in content], ["weaponRack", "shelves"])

    def test_the_container_named_in_the_text_wins(self):
        loot = item("armor")
        loot.description = "A shield lies within the shattered chest."
        [placed] = narrate([loot], [prop("weaponRack", index=0), prop("chest", index=1)])
        self.assertEqual(placed.prop_kind, "chest")

    def test_loot_without_a_free_container_is_kept(self):
        content = narrate([item("weapon"), item("weapon")], [prop("weaponRack")])
        self.assertEqual([c.prop_id for c in content], ["1-0", None])

    def test_other_rooms_furniture_is_not_used(self):
        [loot] = loot_of(narrate([NarrativeContent(type="enemy")], [prop("chest", room_id=2)]))
        self.assertIsNone(loot.prop_id)

    def test_same_seed_same_reward(self):
        first, second = (narrate([], [prop("chest")], "abc") for _ in range(2))
        self.assertEqual(first[0].model_dump(), second[0].model_dump())


if __name__ == "__main__":
    unittest.main()

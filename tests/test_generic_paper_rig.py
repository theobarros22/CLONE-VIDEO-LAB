import unittest
import json
from pathlib import Path

import numpy as np

from scripts.generic_paper_rig import (
    active_joint_angle,
    active_viseme,
    composite_part,
    prepare_mouths,
    render_blinks,
    render_joints,
    render_mouths,
    validate_joint_cues,
    validate_rig,
)


class GenericPaperRigTest(unittest.TestCase):
    def test_arbitrary_number_of_named_characters(self):
        rig = {"width": 100, "height": 200, "characters": [
            {"id": f"member_{i}", "mouth": [10 + i, 20, 3, 4]} for i in range(6)
        ]}
        self.assertEqual(len(validate_rig(rig)["characters"]), 6)

    def test_duplicate_ids_and_out_of_bounds_mouths_are_rejected(self):
        rig = {"width": 100, "height": 200, "characters": [
            {"id": "one", "mouth": [5, 5, 3, 4]},
            {"id": "one", "mouth": [10, 10, 3, 4]},
        ]}
        with self.assertRaises(ValueError):
            validate_rig(rig)
        rig["characters"][1] = {"id": "two", "mouth": [99, 199, 3, 4]}
        with self.assertRaises(ValueError):
            validate_rig(rig)

    def test_each_character_can_declare_independent_rigid_joints(self):
        rig = {
            "width": 100,
            "height": 200,
            "characters": [{
                "id": f"member_{index}",
                "mouth": [10 + index, 20, 3, 4],
                "joints": [
                    {"id": "forearm_right", "pivot": [20 + index, 40], "range": [-4, 4]},
                    {"id": "heel_left", "pivot": [30 + index, 160], "range": [-4, 0]},
                ],
            } for index in range(6)],
        }
        self.assertEqual(len(validate_rig(rig)["characters"][5]["joints"]), 2)

    def test_joint_validation_rejects_duplicate_and_outside_pivots(self):
        rig = {"width": 100, "height": 200, "characters": [{
            "id": "member", "mouth": [5, 5, 3, 4],
            "joints": [
                {"id": "forearm", "pivot": [20, 40], "range": [-4, 4]},
                {"id": "forearm", "pivot": [30, 40], "range": [-4, 4]},
            ],
        }]}
        with self.assertRaises(ValueError):
            validate_rig(rig)
        rig["characters"][0]["joints"][1] = {"id": "heel", "pivot": [101, 40], "range": [-4, 4]}
        with self.assertRaises(ValueError):
            validate_rig(rig)

    def test_joint_cues_are_scoped_to_character_and_declared_joint_range(self):
        rig = validate_rig({"width": 100, "height": 200, "characters": [{
            "id": "a", "mouth": [5, 5, 3, 4],
            "joints": [{"id": "forearm", "pivot": [20, 40], "range": [-4, 4]}],
        }, {
            "id": "b", "mouth": [10, 5, 3, 4],
            "joints": [{"id": "forearm", "pivot": [60, 40], "range": [-4, 4]}],
        }]})
        cues = validate_joint_cues(rig, [
            {"id": "a", "joint": "forearm", "start": 0, "end": 1, "angle": -4},
            {"id": "b", "joint": "forearm", "start": 0, "end": 1, "angle": 4},
        ])
        self.assertEqual(active_joint_angle(cues, "a", "forearm", .5), -4.0)
        self.assertEqual(active_joint_angle(cues, "b", "forearm", .5), 4.0)
        self.assertEqual(active_joint_angle(cues, "a", "forearm", 1), 0.0)
        with self.assertRaises(ValueError):
            validate_joint_cues(rig, [{"id": "a", "joint": "unknown", "start": 0, "end": 1, "angle": 0}])
        with self.assertRaises(ValueError):
            validate_joint_cues(rig, [{"id": "a", "joint": "forearm", "start": 0, "end": 1, "angle": 5}])

    def test_adjacent_12_fps_joint_cues_are_not_float_overlaps(self):
        rig = validate_rig({"width": 100, "height": 200, "characters": [{
            "id": "a", "mouth": [5, 5, 3, 4],
            "joints": [{"id": "forearm", "pivot": [20, 40], "range": [-4, 4]}],
        }]})
        cues = [{"id": "a", "joint": "forearm", "start": frame / 12,
                 "end": frame / 12 + 1 / 12, "angle": 0} for frame in range(60)]
        self.assertEqual(len(validate_joint_cues(rig, cues)), 60)

    def test_six_member_joint_layout_declares_arms_and_heels_for_each_member(self):
        root = Path(__file__).resolve().parents[1]
        rig = json.loads((root / "docs" / "examples" / "enhypen" / "rig-joints-v1.json").read_text(encoding="utf8"))
        validate_rig(rig)
        self.assertEqual(len(rig["characters"]), 6)
        for character in rig["characters"]:
            self.assertEqual(
                {joint["id"] for joint in character["joints"]},
                {"forearm_left", "forearm_right", "heel_left", "heel_right"},
            )

    def test_joint_renderer_uses_the_timeline_angle_for_only_the_target_joint(self):
        rig = validate_rig({"width": 30, "height": 30, "characters": [{
            "id": "a", "mouth": [1, 1, 2, 2],
            "joints": [{"id": "forearm", "pivot": [10, 10], "range": [-90, 90]}],
        }, {
            "id": "b", "mouth": [20, 1, 2, 2],
            "joints": [{"id": "forearm", "pivot": [20, 10], "range": [-90, 90]}],
        }]})
        a_part = np.zeros((30, 30, 4), dtype=np.uint8)
        a_part[10, 15] = (0, 0, 255, 255)
        b_part = np.zeros((30, 30, 4), dtype=np.uint8)
        b_part[10, 25] = (0, 255, 0, 255)
        cues = validate_joint_cues(rig, [{"id": "a", "joint": "forearm", "start": 0, "end": 1, "angle": 90}])
        frame = render_joints(np.zeros((30, 30, 3), dtype=np.uint8), rig, {
            ("a", "forearm"): {"part": a_part},
            ("b", "forearm"): {"part": b_part},
        }, cues, .5)
        self.assertGreater(int(frame[5, 10, 2]), 200)
        self.assertGreater(int(frame[10, 25, 1]), 200)
        self.assertEqual(int(frame[10, 15, 2]), 0)

    def test_character_cues_are_independent(self):
        cues = [{"id": "a", "start": 0.0, "end": 1.0, "shape": "C"},
                {"id": "b", "start": 0.0, "end": 1.0, "shape": "F"}]
        self.assertEqual(active_viseme(cues, "a", .5), "C")
        self.assertEqual(active_viseme(cues, "b", .5), "F")
        self.assertEqual(active_viseme(cues, "a", 1.0), "X")

    def test_render_changes_only_the_target_mouth(self):
        image = np.full((80, 100, 3), (150, 190, 230), dtype=np.uint8)
        rig = validate_rig({"width": 100, "height": 80, "characters": [
            {"id": "a", "mouth": [10, 20, 12, 14]},
            {"id": "b", "mouth": [60, 20, 12, 14]},
        ]})
        neutral = prepare_mouths(image, rig)
        silent = render_mouths(neutral, rig, [], 0.5)
        singing = render_mouths(neutral, rig, [{"id": "b", "start": 0, "end": 1, "shape": "D"}], .5)
        self.assertTrue(np.array_equal(silent[:, :50], singing[:, :50]))
        self.assertFalse(np.array_equal(silent[:, 50:], singing[:, 50:]))

    def test_rigid_part_rotates_around_configured_pivot(self):
        background = np.zeros((30, 30, 3), dtype=np.uint8)
        part = np.zeros((30, 30, 4), dtype=np.uint8)
        part[10, 15] = (0, 0, 255, 255)
        rotated = composite_part(background, part, (10, 10), 90)
        self.assertGreater(int(rotated[5, 10, 2]), 200)
        self.assertEqual(int(rotated[10, 15, 2]), 0)

    def test_transparent_part_does_not_change_background(self):
        background = np.full((10, 10, 3), 120, dtype=np.uint8)
        part = np.zeros((10, 10, 4), dtype=np.uint8)
        self.assertTrue(np.array_equal(background, composite_part(background, part, (5, 5), 20)))

    def test_fixed_joint_cover_stays_in_front_of_rotated_piece(self):
        background = np.zeros((30, 30, 3), dtype=np.uint8)
        part = np.zeros((30, 30, 4), dtype=np.uint8)
        part[8:13, 8:20] = (10, 20, 200, 255)
        cover = np.zeros_like(part)
        cover[10, 10] = (50, 180, 40, 255)
        frame = composite_part(background, part, (10, 10), 30, cover=cover)
        self.assertEqual(frame[10, 10].tolist(), [50, 180, 40])

    def test_blink_only_changes_the_selected_character(self):
        image = np.full((80, 120, 3), (150, 190, 230), dtype=np.uint8)
        for x in (20, 35, 75, 90):
            image[20:32, x:x+5] = 0
        eyes = {'a': [[20, 20, 5, 12], [35, 20, 5, 12]],
                'b': [[75, 20, 5, 12], [90, 20, 5, 12]]}
        blink = render_blinks(image, eyes, ['a'])
        self.assertFalse(np.array_equal(image[:, :60], blink[:, :60]))
        self.assertTrue(np.array_equal(image[:, 60:], blink[:, 60:]))


if __name__ == "__main__":
    unittest.main()

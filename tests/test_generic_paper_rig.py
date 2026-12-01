import unittest

import numpy as np

from scripts.generic_paper_rig import validate_rig, active_viseme, prepare_mouths, render_mouths, composite_part, render_blinks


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

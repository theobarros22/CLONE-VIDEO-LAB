import unittest
import numpy as np

from scripts.rig_mask_qc import inspect_alpha


class RigMaskQCTest(unittest.TestCase):
    def test_finds_detached_fragment(self):
        alpha = np.zeros((40, 40), dtype=np.uint8)
        alpha[3:15, 3:15] = 255
        alpha[25:28, 25:28] = 255
        result = inspect_alpha(alpha)
        self.assertEqual(result['components'], 2)
        self.assertEqual(result['detached_pixels'], 9)
        self.assertEqual(result['largest_bbox'], [3, 3, 12, 12])

    def test_empty_mask_rejected(self):
        with self.assertRaises(ValueError):
            inspect_alpha(np.zeros((10, 10), dtype=np.uint8))

    def test_connected_antialiased_edge_is_part_of_cutout(self):
        alpha = np.zeros((20, 20), dtype=np.uint8)
        alpha[5:10, 5:10] = 255
        alpha[10, 7] = 20
        result = inspect_alpha(alpha)
        self.assertEqual(result['components'], 1)
        self.assertEqual(result['detached_pixels'], 0)

    def test_reports_mask_touching_the_crop_edge(self):
        alpha = np.zeros((20, 20), dtype=np.uint8)
        alpha[5:10, 0:5] = 255
        result = inspect_alpha(alpha)
        self.assertEqual(result['edge_pixels'], 5)
        self.assertTrue(result['touches_edge'])


if __name__ == '__main__':
    unittest.main()

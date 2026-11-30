import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_server as studio


class VerticalDispatchTest(unittest.TestCase):
    def test_two_stage_uses_vertical_approved_rig_and_rejects_other_images(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            master = root / 'docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg'
            master.parent.mkdir(parents=True)
            master.touch()
            with patch.object(studio, 'WS_ROOT', root), patch.object(studio, 'render_marionette_video_9x16') as render:
                studio.render_banda_vertical(None, root / 'audio.wav', root / 'out.mp4', 2, {'fps': 24})
                self.assertEqual(render.call_args.kwargs['master_9x16'], master)
                self.assertEqual(render.call_args.kwargs['timeline'], {'fps': 24})
                self.assertFalse(render.call_args.kwargs['show_banners'])
                with self.assertRaisesRegex(ValueError, 'frame mestre vertical'):
                    studio.render_banda_vertical(root / 'other.jpg', root / 'audio.wav', root / 'out.mp4', 2, None)


if __name__ == '__main__':
    unittest.main()

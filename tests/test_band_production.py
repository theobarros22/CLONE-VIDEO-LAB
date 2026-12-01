import tempfile
import unittest
from pathlib import Path

from scripts.band_media import allowed_license, local_track, trusted_url
from scripts.band_production import ProductionStore


class BandProductionTests(unittest.TestCase):
    def test_only_licenses_compatible_with_adaptation_are_accepted(self):
        self.assertTrue(allowed_license("https://creativecommons.org/licenses/by/4.0/"))
        self.assertTrue(allowed_license("http://creativecommons.org/publicdomain/zero/1.0/"))
        for url in ("https://creativecommons.org/licenses/by-nd/4.0/",
                    "https://creativecommons.org/licenses/by-nc/4.0/",
                    "https://creativecommons.org.evil.example/licenses/by/4.0/"):
            self.assertFalse(allowed_license(url))

    def test_remote_media_requires_exact_provider_host(self):
        self.assertTrue(trusted_url("https://upload.wikimedia.org/wikipedia/commons/a/a0/f.jpg", "photo"))
        for url in ("https://upload.wikimedia.org.evil.example/f.jpg",
                    "https://upload.wikimedia.org@localhost/f.jpg",
                    "http://upload.wikimedia.org/f.jpg"):
            self.assertFalse(trusted_url(url, "photo"))

    def test_local_library_requires_track_authorization_for_same_artist(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "inbox").mkdir()
            (root / "inbox/test.mp3").write_bytes(b"music")
            catalog = root / "inbox/band-library.json"
            catalog.write_text('{"tracks":[{"artist":"The Beatles","title":"Song","file":"test.mp3"}]}')
            self.assertIsNone(local_track(root, "The Beatles"))
            catalog.write_text('{"tracks":[{"artist":"The Beatles","title":"Song","file":"test.mp3","authorization":"teste privado autorizado"}]}')
            self.assertEqual(local_track(root, "Beatles")["title"], "Song")
            self.assertIsNone(local_track(root, "Outra Banda"))

    def test_approval_requires_exact_frame_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            store = ProductionStore(Path(temp))
            project = store.create("The Beatles")
            directory = store.directory(project["id"])
            with self.assertRaises(ValueError):
                store.approve(project["id"], "unreviewed")
            for name in ("frame.png", "scene.png", "rig.json", "audio.media"):
                (directory / name).write_bytes(name.encode())
            reviewed = store.review(project["id"], {"title": "Song"})
            with self.assertRaises(ValueError):
                store.approve(project["id"], "wrong")
            self.assertTrue(store.approve(project["id"], reviewed["revision"])[1])
            self.assertFalse(store.approve(project["id"], reviewed["revision"])[1])

    def test_changed_assets_invalidate_approval(self):
        with tempfile.TemporaryDirectory() as temp:
            store = ProductionStore(Path(temp))
            project = store.create("The Beatles")
            directory = store.directory(project["id"])
            for name in ("frame.png", "scene.png", "rig.json", "audio.media"):
                (directory / name).write_bytes(name.encode())
            reviewed = store.review(project["id"], {})
            (directory / "audio.media").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "mudaram"):
                store.approve(project["id"], reviewed["revision"])

    def test_adding_an_intro_invalidates_the_previous_review(self):
        with tempfile.TemporaryDirectory() as temp:
            store = ProductionStore(Path(temp))
            project = store.create("The Beatles")
            directory = store.directory(project["id"])
            for name in ("frame.png", "scene.png", "rig.json", "audio.media"):
                (directory / name).write_bytes(name.encode())
            reviewed = store.review(project["id"], {})
            (directory / "intro.png").write_bytes(b"new scene")
            with self.assertRaisesRegex(ValueError, "mudaram"):
                store.approve(project["id"], reviewed["revision"])


if __name__ == "__main__":
    unittest.main()

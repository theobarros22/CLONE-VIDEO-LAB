import unittest
from io import BytesIO

from PIL import Image

from scripts.scene_research import research_scene, scene_png


BEATLES = "b10bbbfc-cf9e-42e0-be17-e2c3e1d2600d"
OTHER = "8d3431db-bc83-4dc2-93b8-0e46e31d09f7"


def catalog(url, params):
    if "musicbrainz" in url:
        return {"artists": [
            {"id": OTHER, "name": "The Beatles", "begin-area": {"name": "Philadelphia"}},
            {"id": BEATLES, "name": "The Beatles", "begin-area": {"name": "Liverpool"}},
        ]}
    return [
        {"id": 1, "artistName": "Outro artista", "trackName": "Don't Let Me Down", "plainLyrics": "war fire"},
        {"id": 2, "artistName": "The Beatles", "trackName": "Don’t Let Me Down", "plainLyrics": "We love with open hearts and stay together."},
    ]


class SceneResearchTests(unittest.TestCase):
    def test_beatles_blends_documented_origin_and_song_with_lyric_theme(self):
        result = research_scene({"artist": "Beatles", "track": "Don't Let Me Down"}, fetch=catalog)
        self.assertEqual(result["origin"], "Liverpool")
        self.assertEqual(result["theme"], "Afeto")
        self.assertIn("Savile Row", result["prompt"])
        self.assertNotIn("We love with open hearts", str(result))
        self.assertEqual(Image.open(BytesIO(scene_png(result))).size, (1080, 1920))

    def test_artist_only_uses_exact_artist_id_for_recording_choices(self):
        artist_id = "d49f5bc2-7c1f-4a22-be75-a58db8592b15"

        def fetch(url, params):
            if url.endswith("/artist"):
                return {"artists": [{"id": artist_id, "name": "Banda Exemplo"}]}
            self.assertEqual(params["artist"], artist_id)
            return {"recordings": [{"title": "Céu Azul"}, {"title": "Céu Azul"}, {"title": "Maré"}]}

        result = research_scene({"artist": "Banda Exemplo"}, fetch=fetch)
        self.assertEqual(result["status"], "choose_track")
        self.assertEqual(result["tracks"], ["Céu Azul", "Maré"])

    def test_homonyms_require_a_choice_and_lyrics_stay_local(self):
        def fetch(url, params):
            self.assertNotIn("Caminho de volta", str(params))
            self.assertIn("musicbrainz", url)
            return {"artists": [
                {"id": BEATLES, "name": "Aurora", "begin-area": {"name": "Lisboa"}},
                {"id": OTHER, "name": "Aurora", "begin-area": {"name": "Curitiba"}},
            ]}

        result = research_scene({"artist": "Aurora", "track": "Faixa", "lyrics": "Caminho de volta"}, fetch=fetch)
        self.assertEqual(result["status"], "choose_artist")
        self.assertEqual({item["origin"] for item in result["artists"]}, {"Lisboa", "Curitiba"})

    def test_network_failure_still_creates_preview_from_local_lyrics(self):
        result = research_scene(
            {"artist": "Banda de teste", "track": "Faixa", "lyrics": "Pela estrada eu viajei em busca de liberdade."},
            fetch=lambda *_: None,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["origin"], "")
        self.assertEqual(result["theme"], "Viagem e liberdade")
        self.assertIn("letra informada", result["basis"])

    def test_beatles_sample_is_available_during_catalog_outage(self):
        result = research_scene({"artist": "The Beatles"}, fetch=lambda *_: None)
        self.assertEqual(result["status"], "choose_track")
        self.assertIn("Don't Let Me Down", result["tracks"])

    def test_unknown_lyrics_do_not_infer_theme_from_title(self):
        result = research_scene({"artist": "Banda de teste", "track": "Amor"}, fetch=lambda *_: None)
        self.assertEqual(result["theme"], "Tema em aberto")
        self.assertIn("provisório", result["basis"])

    def test_rejects_invalid_payload_before_network(self):
        for request in ([], {"artist": ["Beatles"]}, {"artist": "Banda\nOutra"}, {"artist": "Banda", "track": 2}):
            with self.subTest(request=request), self.assertRaises(ValueError):
                research_scene(request, fetch=lambda *_: self.fail("invalid input reached the network"))


if __name__ == "__main__":
    unittest.main()

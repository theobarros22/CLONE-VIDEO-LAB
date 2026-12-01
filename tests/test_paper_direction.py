import unittest
import studio_server as studio


class PaperDirectionTest(unittest.TestCase):
    def test_photo_overlay_engine_is_not_offered_or_rendered(self):
        self.assertNotIn('foto_real_papercraft', {engine['id'] for engine in studio.discover_vollare_engines()})
        with self.assertRaisesRegex(ValueError, 'Frame Mestre.*papel'):
            studio.validate_paper_engine('foto_real_papercraft')
        studio.validate_paper_engine('banda_de_papel_2_etapas')

    def test_targeted_motion_is_not_silently_dropped_by_other_motors(self):
        timeline = {'trilhas': [{'id': 'performance', 'itens': [
            {'tipo': 'impacto', 'param': {'instrumento': 'cordas', 'personagem': 'john'}},
        ]}]}
        studio.validate_targeted_motion('banda_de_papel_2_etapas', timeline)
        with self.assertRaisesRegex(ValueError, 'movimento por personagem'):
            studio.validate_targeted_motion('papercraft_cdp', timeline)


if __name__ == '__main__':
    unittest.main()

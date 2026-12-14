import unittest
from compacto import check, segments


class Controls(unittest.TestCase):
    def test_exact_reference(self):
        text = 'De acuerdo. ¿Hoy? De acuerdo.'
        self.assertEqual(check(text, segments(text), 'X:2', 'stop'), ('INCIERTO', 2))

    def test_closed_output(self):
        for value in ('B:99', 'F:-1', 'G:0', 'A:0 APROBADO', 'A:0\nB:0', 'A:00', 'B:0 $300'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                check('Hola.', ['Hola.'], value, 'stop')

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            check('Hola.', ['Hola.'], 'A:0', 'length')

    def test_changed_source(self):
        with self.assertRaises(ValueError):
            check('No.', ['Sí.'], 'A:0', 'stop')

import unittest

import till


class Total(unittest.TestCase):
    def test_few(self):
        self.assertEqual(till.total(2, 3), 6)

    def test_many(self):
        self.assertEqual(till.total(2, 10), 15)

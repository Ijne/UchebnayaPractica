import copy
import json
from pathlib import Path
import unittest
import main

class EdgeTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name('example_input.json').read_text(encoding='utf-8'))

    def test_empty(self):
        self.data['measurements'] = []
        self.assertEqual(main.process(self.data)['protocol']['status'], 'недостаточно данных')

    def test_nan_measurement(self):
        self.data['measurements'][0]['value'] = float('nan')
        for operation in (main.validate_measurements, main.assess_batch_conflicts):
            with self.assertRaises(ValueError):
                operation(self.data['batch'], self.data['measurements'], self.data['specifications'])

    def test_nan_limit(self):
        self.data['specifications'][1]['limits'][0]['minimum'] = float('nan')
        with self.assertRaises(ValueError):
            main.process(self.data)

    def test_duplicate(self):
        self.data['measurements'].append(copy.deepcopy(self.data['measurements'][0]))
        for operation in (main.validate_measurements, main.assess_batch_conflicts):
            with self.assertRaises(ValueError):
                operation(self.data['batch'], self.data['measurements'], self.data['specifications'])

if __name__ == '__main__':
    unittest.main()

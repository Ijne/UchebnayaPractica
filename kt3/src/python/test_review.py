"""Регрессионные проверки взаимного ревью."""
import unittest

from main import assess_batch_conflicts, form_batch_protocol, validate_measurements


class ReviewTest(unittest.TestCase):
    def test_foreign_measurement_is_rejected_by_each_operation(self):
        batch = {"id": "B-1", "specification_id": "SP-1"}
        measurements = [{"id": "M-FOREIGN", "batch_id": "B-OTHER",
                         "parameter_id": "p", "value": 2}]
        for operation in (validate_measurements, assess_batch_conflicts):
            with self.subTest(operation=operation.__name__):
                with self.assertRaisesRegex(ValueError, "batch_id"):
                    operation(batch, measurements, [])
        with self.assertRaisesRegex(ValueError, "batch_id"):
            form_batch_protocol(batch, measurements, [], [])


if __name__ == "__main__":
    unittest.main()

"""Регрессионные проверки взаимного ревью."""
import unittest

from main import assess_batch_conflicts, form_batch_protocol, validate_measurements


class ReviewTest(unittest.TestCase):
    def test_duplicate_limit_parameters_are_rejected(self):
        batch = {"id": "B-1", "specification_id": "SP-1"}
        specifications = [{"id": "SP-1", "limits": [
            {"id": "L-DUP", "parameter_id": "moisture", "minimum": 0, "maximum": 4},
            {"id": "L-1", "parameter_id": "moisture", "minimum": 5, "maximum": 8}]}]
        measurements = [{"id": "M-1", "batch_id": "B-1",
                         "parameter_id": "moisture", "value": 7.8}]
        for operation in (validate_measurements, assess_batch_conflicts):
            for items in (measurements, []):
                with self.subTest(operation=operation.__name__, empty=not items):
                    with self.assertRaisesRegex(ValueError, "parameter_id"):
                        operation(batch, items, specifications)

    def test_protocol_status_accounts_for_conflicts(self):
        batch = {"id": "B-1"}
        self.assertEqual(form_batch_protocol(batch, [], [], [{"limit_id": "L-DUP"}])[
            "status"], "требует решения технолога")
        # КТ4: отсутствие измерений не подтверждает качество партии.
        self.assertEqual(form_batch_protocol(batch, [], [], [])["status"], "недостаточно данных")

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

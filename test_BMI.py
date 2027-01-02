import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import BMI


class BmiTests(unittest.TestCase):
    def test_calculate_bmi(self) -> None:
        self.assertAlmostEqual(BMI.calculate_bmi(85, 175), 27.755, places=3)

    def test_category_boundaries(self) -> None:
        cases = {
            15.9: "starvation", 16: "severe underweight", 18.49: "underweight",
            18.5: "normal weight", 24.99: "normal weight", 25: "overweight",
            30: "obesity class I", 39.99: "obesity class II", 40: "extreme obesity",
        }
        for bmi, name in cases.items():
            with self.subTest(bmi=bmi):
                self.assertEqual(BMI.classify_bmi(bmi).name, name)

    def test_recommendation_always_matches_category(self) -> None:
        for tenth in range(120, 500):
            bmi = tenth / 10
            height = 173.0
            weight = bmi * (height / 100) ** 2
            with self.subTest(bmi=bmi):
                category = BMI.classify_bmi(bmi).name
                first_line = BMI.recommendations("X", weight, height, bmi)[0]
                is_normal = category == "normal weight"
                self.assertEqual(first_line.startswith("Congratulations"), is_normal)
                if "underweight" in category or category == "starvation":
                    self.assertIn("underweight", first_line)

    def test_target_weight_for_overweight(self) -> None:
        lines = BMI.recommendations("Jan", 85, 175, BMI.calculate_bmi(85, 175))
        self.assertIn("76.56 kg", lines[2])
        self.assertIn("lose ~8.44 kg", lines[3])

    def test_read_float_rejects_implausible_values_and_hints_meters(self) -> None:
        answers = iter(["abc", "1.8", "180"])
        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda _: next(answers)), \
                contextlib.redirect_stdout(output):
            value = BMI.read_float("h: ", BMI.MIN_HEIGHT_CM, BMI.MAX_HEIGHT_CM, "cm")
        self.assertEqual(value, 180)
        self.assertIn("did you mean 180 cm", output.getvalue())

    def test_read_float_accepts_decimal_comma(self) -> None:
        with patch("builtins.input", return_value="72,5"):
            self.assertEqual(BMI.read_float("w: ", 2, 650, "kg"), 72.5)

    def test_export_writes_result_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = BMI.export_result("Jan", 75, 175, 24.49, "normal weight", "ok", Path(directory))
            self.assertIsNotNone(path)
            text = path.read_text(encoding="utf-8")
        self.assertTrue(path.name.startswith("bmi_result_"))
        self.assertIn("Category: normal weight", text)
        self.assertNotIn("Gender", text)


if __name__ == "__main__":
    unittest.main()

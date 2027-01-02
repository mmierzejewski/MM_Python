import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import matplotlib

matplotlib.use("Agg")

import triangle_3d as tri  # noqa: E402


class TriangleTests(unittest.TestCase):
    def test_measurements(self) -> None:
        t = tri.make_triangle([0, 0, 0], [3, 0, 0], [0, 4, 0])
        self.assertEqual((t.ab, t.ac, t.bc, t.area), (3.0, 4.0, 5.0, 6.0))

    def test_rejects_identical_and_collinear_points(self) -> None:
        with self.assertRaisesRegex(ValueError, "identical"):
            tri.make_triangle([1, 1, 1], [1, 1, 1], [0, 0, 0])
        with self.assertRaisesRegex(ValueError, "collinear"):
            tri.make_triangle([0, 0, 0], [1, 1, 1], [2, 2, 2])
        with self.assertRaisesRegex(ValueError, "finite"):
            tri.make_triangle([0, 0, float("nan")], [1, 0, 0], [0, 1, 0])

    def test_collinearity_is_scale_independent(self) -> None:
        # A real triangle at micrometre scale used to be rejected by the absolute tolerance.
        t = tri.make_triangle([0, 0, 0], [1e-6, 0, 0], [0, 1e-6, 0])
        self.assertAlmostEqual(t.area, 5e-13)
        # Collinear points with rounding error at a large scale used to be accepted.
        with self.assertRaisesRegex(ValueError, "collinear"):
            tri.make_triangle(
                [333333.3333333333, 285714.28571428574, 272727.2727272727],
                [366666.6666666666, 300000.0, 280419.5804195804],
                [433333.3333333333, 328571.4285714286, 295804.19580419577],
            )

    def test_plot_is_saved(self) -> None:
        t = tri.make_triangle([0, 0, 0], [3, 0, 0], [0, 4, 5])
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = tri.plot_triangle(t, Path(directory) / "t.png", show=False)
            self.assertGreater(path.stat().st_size, 0)

    def test_main_handles_eof(self) -> None:
        with patch("builtins.input", side_effect=EOFError), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tri.main(), 0)

    def test_main_reports_invalid_triangle(self) -> None:
        answers = iter(["0", "0", "0", "1", "1", "1", "2", "2", "2"])
        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda _: next(answers)), contextlib.redirect_stdout(output):
            self.assertEqual(tri.main(), 1)
        self.assertIn("collinear", output.getvalue())


if __name__ == "__main__":
    unittest.main()

"""Run from the simulator root with the same environment as run.sh."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from run import Hourly, METHODS, PersistencePredictor, jobs, peak_score, read, select


class ProtocolTests(unittest.TestCase):
    def test_validation_alignment(self):
        y = list(range(621))
        self.assertEqual(peak_score(PersistencePredictor(5), y), 5)
        self.assertAlmostEqual(peak_score(Hourly(), y), 60)
        with self.assertRaises(AssertionError):
            peak_score(Hourly(), y + [999999])

    def test_only_development_prefix_and_deterministic_ties(self):
        class Reader:
            def __enter__(self):
                yield_error = AssertionError("read past validation")
                def lines():
                    yield "time_unit,requests\n"
                    for t in range(1, 622):
                        yield f"{t},123\n"
                    raise yield_error
                return lines()
            def __exit__(self, *args):
                return False

        with TemporaryDirectory() as temp:
            out = Path(temp) / "selection"
            op = Path.open
            def opened(path, *args, **kwargs):
                return Reader() if path.name.startswith("MS_") else op(path, *args, **kwargs)
            with patch.object(Path, "open", opened), patch("run.predictor", return_value=Hourly()):
                select(None, out)
            choices = read(out / "selection.csv")
            self.assertEqual(len(choices), 24)
            self.assertEqual({r["selected"] for r in choices}, {METHODS[0]})

    def test_factorial_coverage(self):
        conditions = [mode for seed in ("baseline", "42", "43", "44") for warm in (60, 0)
                      for method, mode in jobs(seed, warm)]
        self.assertEqual([conditions.count(m)*4 for m in ("local", "vicinity", "open")],
                         [72, 72, 16])


if __name__ == "__main__":
    unittest.main()

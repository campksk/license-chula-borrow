import tempfile
import unittest
from datetime import date
from pathlib import Path

from license_chula_borrow.state import StateFileError, load_state, save_state


class StatePersistenceTests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "renew_state.json"
            expected = {"101": date(2027, 1, 7), "102": date(2027, 1, 15)}
            save_state(state_file, expected)
            self.assertEqual(load_state(state_file), expected)

    def test_missing_file_is_empty_state(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_state(Path(directory) / "missing.json"), {})

    def test_corrupt_file_is_backed_up_and_raises(self):
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "renew_state.json"
            state_file.write_text("{broken", encoding="utf-8")
            with self.assertRaises(StateFileError):
                load_state(state_file)

            backups = list(Path(directory).glob("renew_state.json.corrupt-*"))
            self.assertEqual(len(backups), 1)
            self.assertTrue(backups[0].is_file())


if __name__ == "__main__":
    unittest.main()

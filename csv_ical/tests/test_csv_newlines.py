"""Check multiline CSV fields retain their data during read/write."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from csv_ical import convert


class CSVNewlineTest(unittest.TestCase):
    def test_multiline_fields_round_trip(self) -> None:
        rows = [
            ["Appointment", "2026-12-31", "Line 1\r\nLine 2", "Room A"],
            ["Meeting", "2027-01-01", "Line 1\rLine 2", "Room B"],
            ["Lunch", "2027-01-02", "Line 1\nLine 2", "Cafe"],
            ["Ordinary", "2027-01-03", 'Comma, quote " and Unicode 茶', ""],
        ]
        with TemporaryDirectory() as folder:
            for delimiter in (",", ";"):
                for line_ending in ("\r\n", "\n"):
                    with self.subTest(delimiter=delimiter, line_ending=line_ending):
                        source = Path(folder) / "in.csv"
                        destination = Path(folder) / "out.csv"
                        with source.open("w", encoding="utf-8", newline="") as f:
                            # Quote all fields so a literal bare CR is preserved
                            # even when the record terminator is LF.
                            writer = csv.writer(
                                f,
                                delimiter=delimiter,
                                lineterminator=line_ending,
                                quoting=csv.QUOTE_ALL,
                            )
                            writer.writerows(rows)
                        converter = convert.Convert()
                        config = convert.DEFAULT_CONFIG.copy()
                        config['CSV_DELIMITER'] = delimiter
                        actual = converter.read_csv(source, config)
                        self.assertEqual(actual, rows)
                        converter.save_csv(str(destination), delimiter)
                        with destination.open(encoding="utf-8", newline="") as f:
                            self.assertEqual(
                                list(csv.reader(f, delimiter=delimiter)), rows,
                            )

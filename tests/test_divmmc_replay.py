"""Replay uses only the archived image, symbols and ordered observations."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import divmmc_replay as replay


class Replay(unittest.TestCase):
    def image(self, folder, wait=False):
        image = folder / "imagen"
        image.mkdir()
        ram = bytearray(49152)
        # Select DATA, receive one byte, transmit it, then poll STATUS until idle.
        code = bytes.fromhex(
            "3e c7 01 3b fc ed 79 04 ed 78 e6 c0 fe 80 20 f8 "
            "3e c6 05 ed 79 04 ed 78 ed 79 05 3e c7 ed 79 04 ed 78 e6 40 20 fa"
        )
        if wait:
            code = bytes.fromhex("21 10 27 2b 7c b5 20 fb") + code
        ram[0x4000 : 0x4000 + len(code)] = code
        ram[0xB100:0xB201] = bytes([0xF2]) * 257
        ram[0xB2F2:0xB2F4] = bytes.fromhex("fb c9")
        (image / "DIAG.SNA").write_bytes(bytes(27) + ram)
        symbols = dict(
            duplex_begin=0x8000,
            pressure_begin=0x8000,
            timed_end=0x8000 + len(code),
            divmmc_duplex_send=0x8000,
            **{"shared.divmmc_duplex_send": 0x8000 + len(code)},
            last_text=0x8000 + len(code) + 10,
            phase=0xF000,
            rx_limit=0xF001,
            overlap=0xF002,
            ticks=0xF004,
            since=0xF006,
            epoch=0xF008,
            limit=0xF00A,
        )
        (image / "diag.sym").write_text(
            "\n".join(f"{name}: EQU 0x{value:08X}" for name, value in symbols.items())
        )
        return symbols

    def test_deadline_initialized_for_direct_measured_entry(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            symbols = self.image(folder)
            machine = replay._Run(
                (folder / "imagen/DIAG.SNA").read_bytes()[27:],
                symbols,
                dict(id=1, variant="A"),
                {d: [(304, 304)] for d in ("rx", "tx")},
                0,
                (0, 0),
            ).m
            for name, expected in (("ticks", 0), ("since", 0), ("epoch", 0), ("limit", 500)):
                address = symbols[name]
                self.assertEqual(
                    int.from_bytes(machine.memory[address : address + 2], "little"), expected
                )

    def test_exact_image_original_and_calibrated(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            symbols = self.image(folder)
            windows = [dict(id=1, variant="A", time_t=400, frames=1, overlap=0)]
            samples = [
                dict(direction=d, lo_t=100, hi_t=120, irq=False, censored=False)
                for d in ("rx", "tx")
            ]
            actual = replay.replay(folder, windows, samples)
        self.assertEqual(actual["status"], "ok")
        self.assertEqual(actual["routine_bytes"], {"A": symbols["timed_end"] - 0x8000, "B": 10})
        cases = actual["windows"][0]["scenarios"]
        self.assertEqual(len(cases), 4)
        baseline = cases["original"]
        self.assertEqual(baseline["counters"]["tx_bytes"], 1)
        self.assertEqual(baseline["counters"]["rx_bytes"], 1)
        self.assertLess(cases["tx_calibrated"]["elapsed_t"], baseline["elapsed_t"])
        self.assertEqual(baseline["error_t"], baseline["elapsed_t"] - 400)
        self.assertEqual(len(cases["both_calibrated"]["experiments"]), 8)

    def test_real_im2_interrupts_counted(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            self.image(folder, wait=True)
            actual = replay.replay(folder, [dict(id=1, variant="A")], [])
        counters = actual["windows"][0]["scenarios"]["original"]["counters"]
        self.assertGreater(counters["irq"], 0)
        self.assertGreaterEqual(counters["irq_ack_t"], 19)
        self.assertEqual(counters["rx_bytes"], 1)

    def test_order_and_censored_irq_exclusion(self):
        rows = [
            dict(direction="rx", lo_t=lo, hi_t=hi, irq=irq, censored=censored)
            for lo, hi, irq, censored in (
                (10, 20, False, False),
                (50, None, False, True),
                (3, 5, True, False),
                (30, 40, False, False),
            )
        ]
        schedules, summary = replay._samples(rows)
        self.assertEqual(schedules["rx"], [(10, 20), (30, 40)])
        self.assertEqual(summary["rx"]["censored"], 1)
        self.assertEqual(summary["rx"]["irq"], 1)

    def test_common_integer_delay_excludes_last_failed_poll(self):
        rows = [dict(direction="tx", lo_t=lo, hi_t=hi) for lo, hi in ((307, 350), (269, 312))]
        _, summary = replay._samples(rows)
        self.assertEqual(summary["tx"]["fixed_service_t"], [308, 312])
        self.assertEqual(summary["tx"]["exclude_baseline"], 1)
        self.assertIsNone(summary["rx"]["fixed_service_t"])
        rows.append(dict(direction="tx", lo_t=300, hi_t=307))
        self.assertIsNone(replay._samples(rows)[1]["tx"]["fixed_service_t"])

    def test_missing_image_is_explicit(self):
        with tempfile.TemporaryDirectory() as temporary:
            actual = replay.replay(Path(temporary), [], [])
        self.assertEqual(actual["status"], "unavailable")
        self.assertIn("error", actual)

    def test_no_samples_preserves_baseline(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            self.image(folder)
            actual = replay.replay(folder, [dict(id=1, variant="A")], [])
        self.assertEqual(actual["status"], "partial")
        self.assertEqual(actual["windows"][0]["scenarios"]["original"]["status"], "ok")
        self.assertIn("no eligible", actual["windows"][0]["scenarios"]["rx_calibrated"]["error"])


if __name__ == "__main__":
    unittest.main()

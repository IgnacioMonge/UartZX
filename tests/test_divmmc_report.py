"""Synthetic offline report checks: decisions, uncertainty and incomplete evidence."""

import copy
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import divmmc_report as report


def capture():
    windows = []
    for i, variant in enumerate(report.ORDER):
        windows.append(
            dict(
                id=i,
                variant=variant,
                rx=0 if i == 11 else 4096 if i in (9, 10) else 8192,
                tx=0 if i == 0 else 4096 if i in (9, 10) else 8192,
                frames=50 if variant != "B" else 40,
                residual=20,
                time_t=3500000 if variant != "B" else 2800000,
                error_t=100,
                overlap=0 if i in (0, 11) else 4000,
                retries=0,
                partial_reads=0,
                stack=32,
                valid=True,
            )
        )
    pressure = []
    for i in (9, 10):
        for n in range(32):
            group, slot = divmod(n, 8)
            b, c = report.PRESSURE_B[slot], report.PRESSURE_C[(slot + 2 * group) % 8]
            pressure.append(
                dict(
                    id=i,
                    group=group + 1,
                    call=n + 1,
                    b=b,
                    c=c,
                    tx=b,
                    rx=c,
                    cf=False,
                    tx_failed=False,
                    zero_capacity_ok=True,
                    valid=True,
                )
            )
    return dict(
        valid=True,
        complete=True,
        error=None,
        source="hardware",
        clock=dict(valid=True, period_t=70000),
        duration_s=20,
        windows=windows,
        samples=[],
        pressure=pressure,
    )


class ReportTest(unittest.TestCase):
    def test_four_pairs_passing_decision_and_distinct_metrics(self):
        result = report.analyze(capture())
        self.assertEqual(result["integrity"], "ÍNTEGRO")
        self.assertEqual(result["decision"]["recommendation"], "B")
        self.assertTrue(result["decision"]["without_threshold"])
        self.assertEqual([p["order"] for p in result["pairs"]], ["AB", "BA", "BA", "AB"])
        pair = result["pairs"][0]
        self.assertAlmostEqual(pair["time_saved_percent"], 20)
        self.assertAlmostEqual(pair["throughput_gain_percent"], 25)
        self.assertAlmostEqual(pair["gain_kB_s"], 2.048)
        self.assertAlmostEqual(
            pair["gain_lower_kB_s"],
            8.192 / (0.8 + 100 / 3500000) - 8.192 / (1 - 100 / 3500000),
        )
        self.assertEqual(result["windows"][0]["timed_bytes"], 7680)
        self.assertEqual(result["windows"][9]["timed_bytes"], 4096)
        self.assertEqual(result["pressure_summary"][0]["pending_before_drain"], 456)
        self.assertIsNone(result["protocol_duration_s"])
        self.assertIsNotNone(result["outside_timed_duration_s"])

    def test_small_positive_improvement_keeps_a(self):
        data = capture()
        for w in data["windows"]:
            if w["variant"] == "B":
                w["time_t"] = 3400000
        result = report.analyze(data)
        self.assertTrue(result["decision"]["without_threshold"])
        self.assertEqual(result["decision"]["recommendation"], "A")

    def test_uncertainty_or_inverted_order_blocks_b(self):
        for changed in ({"time_t": 3500000}, {"error_t": 1000000}):
            with self.subTest(changed=changed):
                data = capture()
                data["windows"][3].update(changed)
                self.assertEqual(report.analyze(data)["decision"]["recommendation"], "A")

    def test_partial_or_fault_never_publishes_global_gain(self):
        for updates in (
            {"complete": False},
            {"valid": False},
            {"error": "corte ID 08 offset 123"},
        ):
            data = capture()
            data.update(updates)
            result = report.analyze(data)
            self.assertEqual(result["decision"]["recommendation"], "A")
            self.assertIsNone(result["decision"]["median_lower_kB_s"])
        data = capture()
        data["windows"].pop()
        self.assertNotEqual(report.analyze(data)["integrity"], "ÍNTEGRO")

    def test_invalid_fine_clock_and_explicit_frame_fallback(self):
        data = capture()
        data["clock"]["valid"] = False
        result = report.analyze(data)
        self.assertIsNone(result["windows"][1]["seconds"])
        self.assertFalse(result["pairs"][0]["clean"])
        data["clock"]["frames_valid"] = True
        result = report.analyze(data)
        self.assertEqual(result["windows"][1]["timing_mode"], "cuadros ±1")
        self.assertEqual(result["windows"][1]["bounded_error_t"], 70000)

    def test_pressure_failure_or_duplicate_blocks_b(self):
        for change in (
            {"rx": 1},
            {"zero_capacity_ok": False},
            {"tx_failed": True},
            {"call": 2},
        ):
            data = capture()
            data["pressure"][0].update(change)
            result = report.analyze(data)
            self.assertFalse(result["pressure_ok"])
            self.assertEqual(result["decision"]["recommendation"], "A")

    def test_recovered_window_excluded(self):
        data = capture()
        data["windows"][2]["retries"] = 1
        result = report.analyze(data)
        self.assertFalse(result["pairs"][0]["clean"])
        self.assertEqual(result["decision"]["recommendation"], "A")

    def test_emulation_cannot_recommend_hardware_replacement(self):
        data = capture()
        data["source"] = "emulation"
        self.assertEqual(report.analyze(data)["decision"]["recommendation"], "A")

    def test_interval_statistics_no_midpoints_or_tail_extrapolation(self):
        data = capture()
        data["samples"] = [
            dict(direction="rx", lo_t=n, hi_t=n + 10, irq=False, censored=False) for n in range(100)
        ]
        data["samples"] += [
            dict(direction="rx", lo_t=1000, hi_t=None, irq=True, censored=True),
            dict(direction="rx", lo_t=500, hi_t=1000, irq=True, censored=False),
        ]
        result = report.analyze(data)
        clean, irq, empty_censored, censored = result["sample_statistics"][:4]
        self.assertEqual(clean["n"], 100)
        self.assertEqual(clean["lower_t"]["median"], 49.5)
        self.assertEqual(clean["upper_t"]["median"], 59.5)
        self.assertEqual(clean["lower_t"]["p95"], 94)
        self.assertEqual(clean["lower_t"]["p99"], 98)
        self.assertNotIn("p95", irq["lower_t"])
        self.assertEqual(censored["open_upper"], 1)
        self.assertEqual(censored["upper_t"], {"n": 0})

    def test_wait_chart_covers_both_ends_of_the_capture(self):
        samples = [
            dict(direction=d, lo_t=300, hi_t=320)
            for d, n in (("rx", 511), ("tx", 512))
            for _ in range(n)
        ]
        chart = report.wait_chart(samples)
        self.assertIn("RX · 511", chart)
        self.assertIn("TX · 512", chart)
        self.assertEqual(chart.count("<title>"), 1023)

    def test_standalone_render_csv_json_and_html_escape(self):
        data = capture()
        data["error"] = '<script>alert("bad")</script>'
        data["samples"] = [
            dict(
                direction="rx",
                index=0,
                lo_t=20,
                hi_t=None,
                irq=True,
                censored=True,
                first=64,
                last=128,
                polls=256,
            )
        ]
        data["replay"] = {
            "status": "partial",
            "routine_bytes": {"A": 63, "B": 157},
            "windows": [
                {
                    "id": 1,
                    "variant": "A",
                    "scenarios": {
                        "original": {
                            "elapsed_t": 3500000,
                            "elapsed_t_bounds": [3490000, 3510000],
                            "limitations": ["estimación"],
                        }
                    },
                }
            ],
        }
        original = copy.deepcopy(data)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            report.render(folder, data)
            self.assertEqual(data, original)
            page = (folder / "informe.html").read_text(encoding="utf-8")
            self.assertIn('<html lang="es">', page)
            self.assertIn("<svg ", page)
            self.assertIn("<details>", page)
            self.assertNotIn("<script>", page)
            self.assertNotIn("https://", page)
            self.assertIn("&lt;script&gt;", page)
            self.assertIn("original", page)
            self.assertIn("A ocupa 63 B y B ocupa 157 B.", page)
            payload = json.loads((folder / "resultado.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["analysis"]["decision"]["recommendation"], "A")
            with (folder / "ventanas.csv").open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 12)
            self.assertEqual(rows[0]["timed_bytes"], "7680")
            for filename in ("esperas.csv", "presion.csv"):
                self.assertTrue((folder / filename).is_file())

    def test_empty_incomplete_report_is_renderable(self):
        with tempfile.TemporaryDirectory() as temp:
            result = report.render(
                Path(temp),
                {"valid": False, "complete": False, "error": "EOF antes del saludo"},
            )
            self.assertEqual(result["analysis"]["integrity"], "INCOMPLETO")
            self.assertEqual(result["analysis"]["decision"]["recommendation"], "A")


if __name__ == "__main__":
    unittest.main()

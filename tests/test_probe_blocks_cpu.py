"""Execute the built A/B NEX and observe which UART leaf handles each leg."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from test_probe_cpu import BatchDriver, BatchEsp
from test_probe_host import probe


class BlocksEsp(BatchEsp):
    def __init__(self, faults=None):
        super().__init__()
        self.body = probe.block_pattern()
        self.faults = faults or {}
        self.case_id = 0
        self.leaves = {}
        self.poisoned_cases = []

    def report_ready(self, payload):
        if payload[4] == 12:
            self.case_id = int.from_bytes(payload[16:18], "little")
            self.leaves[self.case_id] = set()
        super().report_ready(payload)

    def ready_rx(self, payload):
        if bytes(self.driver.m.memory[0xC000:]) == bytes(b ^ 255 for b in self.body):
            self.poisoned_cases.append(self.case_id)
        body = bytearray(self.body)
        fault = self.faults.get(self.case_id)
        if fault == "swap":
            body[255], body[256] = body[256], body[255]
        if fault == "drop":
            del body[-1]
        # Include single-byte fragments, partial rooms, full 256-byte reads
        # and a final write to address 0xffff.
        start = 0
        wire = bytearray()
        for size in (1, 255, 256, 257, 1460, 2048, 4096, 4096, 4096):
            chunk = body[start:start + size]
            if chunk:
                wire.extend(f"+IPD,0,{len(chunk)}:".encode() + chunk)
                start += len(chunk)
        if fault == "extra":
            wire.extend(b"+IPD,0,1:X")
        self.feed(wire, spacing=self.byte)

    def out(self, port, value):
        super().out(port, value)
        if (port == 0x133B and self.faults.get(self.case_id) == "tx_busy"
                and self.length == 2048 and self.payload is not None and len(self.payload) == 73):
            self.tx_stuck = True

    def inp(self, port):
        if self.case_id and port in (0x133B, 0x143B):
            pc = self.driver.m.pc
            leaf = self.leaf_io.get((port, pc))
            if leaf:
                self.leaves[self.case_id].add(leaf)
        return super().inp(port)


class BlocksCpu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            directory = probe.build(Path(tmp), blocks=True)
            cls.image = (directory / "UXPROBE.NEX").read_bytes()
            cls.manifest = json.loads((directory / "run.json").read_text())
            cls.symbols = {name: int(value, 16) for name, value in re.findall(
                r"^(\S+): EQU 0x([0-9A-Fa-f]+)$", (directory / "probe.sym").read_text(), re.M)}

    def run_image(self, faults=None, cases=None, first_case=1):
        self.assertEqual(self.image[:8], b"NextV1.2")
        self.assertEqual((self.image[9], self.image[20], len(self.image)), (1, 1, 512 + 16384))
        self.assertEqual(int.from_bytes(self.image[14:16], "little"), self.symbols["probe_entry"])
        esp = BlocksEsp(faults)
        driver = BatchDriver((), esp, linked=({0x8000: self.image[512:]}, self.symbols))
        driver.stack = int.from_bytes(self.image[12:14], "little")
        esp.driver = driver
        esp.leaf_io = {}
        for prefix, version in (("ab_old_", "old"), ("", "new")):
            for symbol, port, direction in (("uart_read_block_byte", 0x143B, "rx"),
                                            ("uart_write_block_fast_byte", 0x133B, "tx")):
                address = self.symbols[prefix + symbol]
                for pc in range(address, address + 4):
                    esp.leaf_io[port, pc] = (version, direction)
        driver.LIMIT = 2_000_000_000
        if cases is not None:
            start = self.symbols["probe_batch_plan"]
            offset = 16 * (first_case - 1)
            end = start + 16 * cases
            driver.m.memory[start:end] = bytes(driver.m.memory[start + offset:end + offset])
            driver.m.memory[end:end + 2] = bytes(2)
        driver.call("probe_run")
        records = [probe.parse_record(frame, self.manifest["token"]) for frame in esp.reports]
        return driver, esp, records

    def test_shipped_matrix_runs_selected_leaves_and_preserves_every_byte(self):
        driver, esp, records = self.run_image()
        self.assertFalse(driver.carry)
        self.assertEqual(records[-1]["event"], "done")
        results = [r for r in records if r["event"] in ("result_rx", "result_tx")]
        self.assertEqual(len(results), len(self.manifest["cases"]))
        for case, record in zip(self.manifest["cases"], results):
            direction = "rx" if case["kind"] == 7 else "tx"
            version = "new" if case["flags"] else "old"
            with self.subTest(case=case["id"]):
                self.assertEqual(esp.leaves[case["id"]], {(version, direction)})
                self.assertEqual((record["event"], record["rate_index"], record["flow"], record["step"]),
                                 ("result_" + direction, case["rate"], 1, case["id"]))
                self.assertEqual((record["count"], record["sum16"], record["bad16"], record["rx_error"],
                                  record["result"]), (len(esp.body), sum(esp.body) & 65535, 0, 0, 0))
                self.assertGreater(record["elapsed_frames"], 0)
        self.assertEqual(esp.poisoned_cases, [row["id"] for row in self.manifest["cases"] if row["kind"] == 7])
        tx_legs = sum(row["kind"] == 8 for row in self.manifest["cases"])
        self.assertEqual(b"".join(esp.tx_payloads), esp.body * tx_legs)
        self.assertTrue(all(len(chunk) == 2048 for chunk in esp.tx_payloads))
        self.assertEqual(esp.errors, [])
        self.assertEqual(esp.regs, {5: 0xA1, 7: 2})

    def test_both_versions_reject_corruption_even_when_sum_matches(self):
        _, esp, records = self.run_image({1: "swap", 2: "swap"}, cases=2)
        rows = [r for r in records if r["event"] == "result_rx"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual((row["count"], row["sum16"], row["bad16"]),
                             (len(esp.body), sum(esp.body) & 65535, 2))
            self.assertNotEqual(row["result"], 0)

    def test_incomplete_tx_never_sends_a_report_inside_the_payload(self):
        for case in (9, 10):  # Old and new TX
            with self.subTest(case=case):
                driver, esp, records = self.run_image({case: "tx_busy"}, cases=1, first_case=case)
                self.assertTrue(driver.carry)
                self.assertEqual(records[-1]["event"], "ready_tx")
                self.assertEqual(esp.payload, esp.body[:73])
                self.assertEqual(esp.regs, {5: 0xA1, 7: 2})

    def test_short_and_extra_input_never_pass(self):
        for fault in ("drop", "extra"):
            with self.subTest(fault=fault):
                _, esp, records = self.run_image({1: fault}, cases=1)
                result = next(r for r in records if r["event"] == "result_rx")
                self.assertNotEqual(result["result"], 0)
                self.assertEqual(result["count"], len(esp.body) - (fault == "drop"))


if __name__ == "__main__":
    unittest.main()

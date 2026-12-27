"""Boot a diagnostic image and exercise its full PC exchange on a local socket."""

import json
import re
import socket
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from harness import Driver, ROOT
from test_divmmc import ZxUnoUart
from test_divmmc_ab import TransparentEsp

sys.path.insert(0, str(ROOT / "tools"))
import divmmc_diag as diag


class PacedCapture(diag.Capture):
    """Hold the emulated clock while the PC syncs its files.

    The Z80 waits 250 frames for the answer: 5 s on a real machine, but a
    fraction of a second here, less than a slow disk may take.
    """

    clock = threading.Lock()

    def sync(self, i):
        with self.clock:
            super().sync(i)


def boot(folder, capture, device=TransparentEsp):
    image = (folder / "imagen" / "DIAG.SNA").read_bytes()
    manifest = json.loads((folder / "manifest.json").read_text())
    assert diag.digest(image) == manifest["image_sha256"]
    ram = image[27:]
    sp = int.from_bytes(image[23:25], "little")
    pc = int.from_bytes(ram[sp - 0x4000 : sp - 0x4000 + 2], "little")
    peer, esp = socket.socketpair()
    with peer, esp, ThreadPoolExecutor(max_workers=1) as pool:
        channel = PacedCapture(peer, capture, "emulation")
        host = pool.submit(diag.collect, peer, capture, manifest, "emulation", channel)
        esp.settimeout(8)
        uart = device(esp)
        cpu = Driver((), uart, linked=({0x4000: ram}, {}))
        cpu.m.pc, cpu.m.sp = pc, sp + 2
        read = uart.inp

        def paced(port):
            with channel.clock:
                return read(port)

        uart.inp = paced
        # The next frame may already have pushed a new IRQ return address.
        output = uart.out

        def trace(port, value):
            if port & 255 == 0xFE:
                cpu.final_sp = cpu.m.sp
            output(port, value)

        uart.out = trace
        try:
            while uart.border is None and cpu.took < 6800 * cpu.FRAME:
                cpu.m.ticks_to_stop = cpu.FRAME - cpu.took % cpu.FRAME
                cpu._slice(cpu.m.run)
                if cpu.m.ticks_to_stop == 0 and cpu.m.iff1:
                    cpu._slice(cpu.m.on_handle_active_int)
                if host.done() and (host.exception() or host.result()["error"]):
                    break
        finally:
            esp.close()
        result = host.result(timeout=15)
        result["border"] = uart.border
        result["errors"] = uart.errors
        result["commands"] = [c.decode("ascii", "replace") for c in uart.commands]
        result["elapsed_frames"] = cpu.took / cpu.FRAME
        return cpu, result


def validate(folder, capture):
    capture.mkdir()
    cpu, data = boot(folder, capture)
    assert data["border"] == 4 and data["valid"] and not data["errors"], data["error"]
    assert data["clock"]["valid"] and data["commands"][-2:] == [
        "AT+CIPMODE=0",
        "AT+CIPCLOSE",
    ]
    assert abs(data["clock"]["period_t"] - cpu.FRAME) < 2, data["clock"]["period_t"]
    assert sum(w["rx"] for w in data["windows"]) == sum(w["tx"] for w in data["windows"]) == 81920
    assert len(data["samples"]) == 1023 and len(data["pressure"]) == 64
    for s in data["samples"]:
        if not s["irq"]:
            assert s["lo_t"] < 304 <= s["hi_t"], s
    assert all(w["overlap"] == 8192 for w in data["windows"][1:9])
    assert [w["frames"] for w in data["windows"][1:9]] == [
        49,
        42,
        42,
        49,
        42,
        49,
        49,
        42,
    ]
    assert cpu.final_sp == 0xFEE0 and cpu.m.memory[0xFC00] == 0xA5, (
        hex(cpu.final_sp),
        hex(cpu.m.sp),
        hex(cpu.m.pc),
        cpu.m.memory[0xFC00],
    )
    assert bytes(cpu.m.memory[0xF100:0xF201]) == b"\xf2" * 257
    path = capture / "decode"
    path.mkdir()
    offline = diag.decode(folder, path, capture)
    assert offline["valid"] and offline["windows"] == data["windows"]
    assert offline["samples"] == data["samples"] and offline["pressure"] == data["pressure"]
    meta = json.loads((folder / "manifest.json").read_text())
    faults = capture / "faults"
    faults.mkdir()
    tape = diag.Archive(capture, faults)
    original = tape.rx
    first = original.index(diag.stamp("R", meta["token"], 0))
    for fault in (
        original[:first],
        original[:-1],
        original + b"\0",
        original[: first + 46] + b"Z" + original[first + 47 :],
        original[:first] + original[first + 1 :],
    ):
        tape.rx, tape.inpos, tape.outpos = fault, 0, 0
        broken = diag.empty("emulation")
        try:
            diag.exchange(tape, meta, broken)
        except (ValueError, EOFError):
            pass
        assert not broken["valid"] and not broken["complete"]
    print("SNA validated", meta["image_sha256"], "emulated frames", data["elapsed_frames"])
    return data


class Diagnostic(unittest.TestCase):
    def test_exact_capture_and_faults(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            diag.prepare(base / "run", "127.0.0.1", "127.0.0.1")
            validate(base / "run", base / "capture")

    def test_capture_is_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "pc_rx.bin").write_bytes(b"keep")
            with self.assertRaises(OSError):
                diag.Capture(None, folder, "emulation")
            self.assertEqual((folder / "pc_rx.bin").read_bytes(), b"keep")

    def test_writer_failure_blocks_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            channel = diag.Capture(None, Path(tmp), "emulation")
            with patch.object(diag.os, "fsync", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    channel.sync(1)
            channel.writer.join(1)
            self.assertFalse(channel.writer.is_alive())
            with self.assertRaises(OSError):
                channel.send(1, "Y", b"unconfirmed")
            self.assertEqual((Path(tmp) / "pc_tx.bin").stat().st_size, 0)

    def test_fragmented_header_and_partial_eof(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            peer, esp = socket.socketpair()
            with peer, esp:
                channel = diag.Capture(peer, folder, "emulation")
                try:
                    channel.budget(2)
                    esp.sendall(b"abc")
                    esp.shutdown(socket.SHUT_WR)
                    self.assertEqual(channel.receive(1, "header", 1), b"a")
                    with self.assertRaisesRegex(EOFError, "01 payload 2/8"):
                        channel.receive(1, "payload", 8)
                finally:
                    channel.close()
            archive = diag.Archive(folder, folder)
            self.assertEqual(archive.rx, b"abc")
            self.assertFalse(archive.durable)

    def test_timer_wrap_and_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "run"
            diag.prepare(base, "127.0.0.1", "127.0.0.1")
            img = base / "imagen"
            symbols = {
                k: int(v, 16)
                for k, v in re.findall(
                    r"^(\S+): EQU 0x([0-9A-Fa-f]+)$",
                    (img / "diag.sym").read_text(),
                    re.M,
                )
            }
            dev = ZxUnoUart()
            cpu = Driver(
                (),
                dev,
                linked=({0x4000: (img / "DIAG.SNA").read_bytes()[27:]}, symbols),
            )
            cpu.m.i = 0xF1
            cpu.m._Z80State__int_mode[0] = 2
            cpu.m.iff1 = cpu.m.iff2 = True
            cpu.m.set_memory_block(symbols["ticks"], b"\xff\xff")
            cpu.call("residual_count")
            self.assertEqual(cpu.word("ticks"), 0)
            self.assertTrue(1300 < cpu.m.bc < 1500)
            cpu.m.set_memory_block(0xC000, b"XY")
            cpu.call("resume", hl=0xC001, de=0xD000, bc=256, ix=symbols["divmmc_duplex_send"])
            self.assertEqual((dev.sent, cpu.m.hl, cpu.m.b, cpu.carry), (b"Y", 0xC002, 0, False))
            cpu.call("resume", hl=0xC001, de=0xD000, bc=256)
            self.assertEqual((dev.sent, cpu.carry), (b"Y", True))


if __name__ == "__main__":
    if len(sys.argv) == 3:
        validate(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        unittest.main()

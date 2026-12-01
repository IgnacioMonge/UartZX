"""Boot the actual 48K image against the Classic UART model and the real host protocol."""

import json
import socket
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness import Driver, ROOT
from test_divmmc import ZxUnoUart

sys.path.insert(0, str(ROOT / "tools"))
import divmmc_ab as ab


class TransparentEsp(ZxUnoUart):
    def __init__(self, stream):
        super().__init__()
        self.stream = stream
        self.command = bytearray()
        self.raw = False
        self.wire = bytearray()
        self.commands = []
        self.border = None

    def inp(self, port):
        if self.raw and not self.queue and self.waiting is None:
            try:
                self.feed(self.stream.recv(16384))
            except BlockingIOError:
                pass
        return super().inp(port)

    def out(self, port, value):
        if port & 255 == 0xFE:
            self.border = value
            return
        super().out(port, value)
        if port != 0xFD3B or self.reg != 0xC6:
            return
        if self.raw:
            self.wire.append(value)
            if self.wire == b"+++":
                self.wire.clear()
                self.raw = False
            elif self.wire != b"+" and self.wire != b"++":
                self.stream.sendall(self.wire)
                self.wire.clear()
            return
        self.command.append(value)
        if not self.command.endswith(b"\r\n"):
            return
        command = bytes(self.command[:-2])
        self.commands.append(command)
        self.command.clear()
        if command == b"AT+CIPSEND":
            self.feed(b"\r\nOK\r\n> ")
            self.raw = True
        elif command == b"AT+CIPCLOSE" and b"AT+CIPSEND" in self.commands:
            self.stream.shutdown(socket.SHUT_WR)
            self.feed(b"CLOSED\r\nOK\r\n")
        else:
            self.feed(command + b"\r\nOK\r\n")


class ClassicAB(unittest.TestCase):
    def test_one_snapshot_one_complete_exchange(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "run"
            ab.prepare(folder, "127.0.0.1", "127.0.0.1", 6146)
            image = (folder / "UARTAB.SNA").read_bytes()
            token = json.loads((folder / "run.json").read_text())["token"]
        ram = image[27:]
        sp = int.from_bytes(image[23:25], "little")
        pc = int.from_bytes(ram[sp - 0x4000 : sp - 0x4000 + 2], "little")
        self.assertEqual(pc, 0x8000)
        peer, esp = socket.socketpair()
        with peer, esp, ThreadPoolExecutor(max_workers=1) as pool:
            result = {"phases": []}
            host = pool.submit(ab.exchange, peer, token, result)
            esp.setblocking(False)
            uart = TransparentEsp(esp)
            cpu = Driver((), uart, linked=({0x4000: ram}, {}))
            cpu.m.pc, cpu.m.sp = pc, sp + 2
            try:
                while uart.border is None and cpu.took < 800 * cpu.FRAME:
                    cpu.m.ticks_to_stop = cpu.FRAME - cpu.took % cpu.FRAME
                    cpu._slice(cpu.m.run)
                    if cpu.m.ticks_to_stop == 0 and cpu.m.iff1:
                        cpu._slice(cpu.m.on_handle_active_int)
                self.assertEqual(uart.border, 4, (hex(cpu.m.pc), uart.commands, result))
                host.result(timeout=3)
            finally:
                esp.close()
            self.assertEqual([r["phase"] for r in result["phases"]], ["A", "B"])
            self.assertEqual(result["phases"][0]["rx_during_tx"], 0)
            self.assertGreater(result["phases"][1]["rx_during_tx"], 0)
            self.assertEqual(uart.commands[-2:], [b"AT+CIPMODE=0", b"AT+CIPCLOSE"])
            self.assertEqual(uart.errors, [])

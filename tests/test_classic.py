"""Execute real Classic/compatible instructions, including linked UART objects.

The external failure body matches SpecTalkZX 2140e6b. UART ports and frame
waits are modelled; no consumer checkout or hardware is changed.
"""

import re
import tempfile
import unittest
from pathlib import Path

from harness import ORG, ROOT, STACK, Driver, assemble, sjasmplus, source, z80asm
from test_divmmc import FRAME, ZxUnoUart
from test_modularity import COMPLETE, CORE

EXAMPLE = ROOT / "examples/classic_uart.inc"
EFFECTS = """
_uart_tx_fail:
    xor a
    ld (_connection_state), a
    ld (_sntp_init_sent), a
    ld (_sntp_waiting), a
    ld a, 1
    ld (_uart_tx_failed), a
    ld (_status_bar_dirty), a
    scf
    ret
_frame_wait:                    ; destroys what a C function may
    ld hl, frames
    inc (hl)
    ld bc, 0
    ret
; Consumer string loop and SNTP's two-digit sequence (clock_classic.c).
_uart_send_string:
    ld a, (hl)
    or a
    ret z
    push hl
    ld l, a
    call _ay_uart_send
    pop hl
    ret c
    inc hl
    jr _uart_send_string
classic_timezone:
    sub 10
    ld e, a
    ld l, '1'
    call _ay_uart_send
    ld a, e
    add a, '0'
    ld l, a
    jp _ay_uart_send
"""
STORAGE = """
_uart_tx_failed: defb 0
_connection_state: defb 0
_sntp_init_sent: defb 0
_sntp_waiting: defb 0
_status_bar_dirty: defb 0
frames: defb 0
"""


def symbols(text, linked=False):
    pattern = r"^(\w+)\s+= \$([0-9A-F]+) ;" if linked else r"^(\S+): EQU 0x([0-9A-Fa-f]+)$"
    return {name: int(value, 16) for name, value in re.findall(pattern, text, re.M)}


def classic_link(tmp, compatible):
    """Keep caller, selected UART, external effects and shared state separate."""
    exports = "_ay_uart_init, _ay_uart_send, uartRead"
    if compatible:
        exports += ", uart_write"
    (tmp / "caller.asm").write_text(
        f"SECTION code_user\nORG {ORG}\nEXTERN {exports}\n"
        "call _ay_uart_init\ncall uartRead\ncall _ay_uart_send\nret\n"
        "SECTION effects\nORG 0x9000\nSECTION bss_user\nORG 0xC000\n"
    )
    (tmp / "effects.asm").write_text(
        "SECTION effects\nPUBLIC _uart_tx_fail, _frame_wait\nEXTERN _ay_uart_send\n" + EFFECTS
        + "SECTION bss_user\nPUBLIC _uart_tx_failed\n" + STORAGE
    )
    lines = ["SECTION code_user", f"PUBLIC {exports}",
             "EXTERN _uart_tx_fail, _uart_tx_failed, _frame_wait",
             f'INCLUDE "{EXAMPLE.as_posix()}"']
    if compatible:
        lines.append(f'INCLUDE "{source("divmmc_write.inc")}"')
    assemble(tmp, "linked", lines, "z88dk-z80asm", f"-I{ROOT / 'src'}",
             "-b", "-m", "-split-bin", "-o=linked.bin",
             "caller.asm", "linked.asm", "effects.asm")
    blocks = {ORG: (tmp / "linked_code_user.bin").read_bytes(),
              0x9000: (tmp / "linked_effects.bin").read_bytes(),
              0xC000: (tmp / "linked_bss_user.bin").read_bytes()}
    return blocks, symbols((tmp / "linked.map").read_text(), linked=True)


class ClassicUart(ZxUnoUart):
    def __init__(self, busy=0, absent=False, block_at=None, rx_delays=(), tx_ticks=FRAME):
        super().__init__()
        self.busy_samples, self.absent, self.block_at = busy, absent, block_at
        self.status_reads = self.data_reads = 0
        self.stacks = []
        self.rx_delays = iter(rx_delays)
        self.tx_ticks = tx_ticks

    def inp(self, port):
        assert port == 0xFD3B
        self.stacks.append(self.stack())
        if self.reg == 0xC7:
            self.status_reads += 1
            value = super().inp(port)
            if self.status_reads <= self.busy_samples or (
                self.block_at is not None and len(self.sent) >= self.block_at
            ):
                value |= 0x40
        else:
            assert self.reg == 0xC6
            self.data_reads += 1
            value = 0xFF if self.absent else super().inp(port)
            self.next_at += next(self.rx_delays, 0)
        return 0xFF if self.absent else value

    def out(self, port, value):
        self.stacks.append(self.stack())
        if port == 0xFD3B:
            assert not self.absent
            assert self.block_at is None or len(self.sent) < self.block_at
        super().out(port, value)
        if port == 0xFD3B:
            self.busy_until = self.clock() + self.tx_ticks


class Classic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {}
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            for compatible in (False, True):
                lines = [f'    include "{EXAMPLE.as_posix()}"']
                if compatible:
                    lines.append(f'    include "{source("divmmc_write.inc")}"')
                lines += ["specimen_end:", EFFECTS, STORAGE]
                path = tmp / "specimen.inc"
                path.write_text("\n".join(lines))
                includes = [path.as_posix()]
                image = sjasmplus(tmp, "sj", includes)
                assert image == z80asm(tmp, "z80", includes)
                table = symbols((tmp / "sj.sym").read_text())
                assert table["specimen_end"] - ORG == 88 + 12 * compatible
                linked = classic_link(tmp, compatible)
                assert len(linked[0][ORG]) == 10 + 88 + 12 * compatible
                assert len(linked[0][0xC000]) == 6  # all external, not new driver state
                cls.images[compatible] = linked

            # Exercise the optional entry and example with Classic's external failure handler.
            cls.duplex_images = {}
            for name, size in (("divmmc_duplex", 63), ("divmmc_duplex_shared", 157)):
                parts = [EXAMPLE, "divmmc_try_write_fast.inc", ROOT / "examples" / (name + ".inc")]
                lines = [f'    include "{source(part)}"' for part in parts]
                path = tmp / "duplex.inc"
                path.write_text("\n".join([*lines, EFFECTS, STORAGE]))
                image = sjasmplus(tmp, "duplex_sj", [path.as_posix()])
                assert image == z80asm(tmp, "duplex_z80", [path.as_posix()])
                table = symbols((tmp / "duplex_sj.sym").read_text())
                assert table["_uart_tx_fail"] - table["divmmc_duplex_send"] == size
                cls.duplex_images[name] = ({ORG: image}, table)

    def driver(self, compatible=False, *, duplex=None, **device_options):
        uart = ClassicUart(**device_options)
        d = Driver((), uart, linked=self.duplex_images[duplex] if duplex else self.images[compatible])
        uart.stack = lambda: d.m.sp
        d.state_reads = d.failures = 0

        def read(address):
            if address == d.symbols["_uart_tx_failed"]:
                d.state_reads += 1
            if address == d.symbols["_uart_tx_fail"]:
                d.failures += 1
            return d.m.memory[address]

        d.m.set_read_callback(read)
        for name in ("_uart_tx_failed", "_uart_tx_fail"):
            d.m.mark_addr(d.symbols[name], d.m.READ_MARK)
        return d, uart

    def invoke(self, d, entry, *, byte=0x5A, compatible=False, iff=False, flags=0xFF):
        d.m.iff1 = d.m.iff2 = iff
        d.m.memory[STACK - 32:STACK] = b"\xA5" * 32
        registers = dict(a=byte, bc=0x1111, de=0x22E7, hl=0x34A6 if compatible else 0x3400 | byte,
                         ix=0x5678, iy=0x9ABC, f=flags,
                         alt_af=0x1234, alt_bc=0x2345, alt_de=0x3456, alt_hl=0x4567)
        took = d.call(entry, **registers)
        m = d.m
        self.assertEqual((m.ix, m.iy, m.sp, m.iff1, m.iff2), (0x5678, 0x9ABC, STACK + 2, iff, iff))
        self.assertEqual((m.alt_af, m.alt_bc, m.alt_de, m.alt_hl), (0x1234, 0x2345, 0x3456, 0x4567))
        self.assertEqual(m.hl, registers["hl"])
        self.assertEqual(m.e, 0xE7)
        if compatible:
            self.assertEqual((m.a, m.bc, m.de), (byte, 0x1111, 0x22E7))
        else:
            self.assertEqual(bytes(m.memory[STACK - 32:STACK]), b"\xA5" * 32)
        return took

    def test_ready_byte_register_flags_stack_and_single_gate(self):
        for compatible in (False, True):
            entry = "uart_write" if compatible else "_ay_uart_send"
            for byte in (0, 0x5A, 0x80, 0xFF):
                for iff in (False, True):
                    for flags in (0, 0xFF):
                        with self.subTest(compatible=compatible, byte=byte, iff=iff, flags=flags):
                            d, uart = self.driver(compatible)
                            uart.feed(b"RX")
                            took = self.invoke(d, entry, byte=byte, compatible=compatible, iff=iff, flags=flags)
                            self.assertEqual(took, 228 if compatible else 143)
                            self.assertFalse(d.carry)
                            self.assertEqual((uart.sent, uart.status_reads, uart.data_reads), (bytes([byte]), 1, 0))
                            self.assertEqual((d.state_reads, d.failures), (1, 0))
                            self.assertEqual(min(uart.stacks), STACK - (6 if compatible else 0))
                            self.assertEqual((uart.waiting, bytes(uart.queue)), (ord("R"), b"X"))
                            self.assertEqual(uart.errors, [])

    def test_busy_timeout_absence_and_one_shot_effects(self):
        for compatible in (False, True):
            entry = "uart_write" if compatible else "_ay_uart_send"
            for busy, absent in ((1, False), (255, False), (256, False), (0, True)):
                with self.subTest(compatible=compatible, busy=busy, absent=absent):
                    d, uart = self.driver(compatible, busy=busy, absent=absent)
                    uart.feed(b"RX")
                    for name in ("_connection_state", "_sntp_init_sent", "_sntp_waiting"):
                        d.m.memory[d.symbols[name]] = 1
                    took = self.invoke(d, entry, compatible=compatible)
                    failed = busy == 256 or absent
                    self.assertLess(took, 12000)
                    self.assertEqual(d.carry, failed)
                    self.assertEqual(uart.status_reads, 256 if failed else busy + 1)
                    self.assertEqual((d.state_reads, d.failures), (1, int(failed)))
                    self.assertEqual(d.byte("_uart_tx_failed"), int(failed))
                    for name in ("_connection_state", "_sntp_init_sent", "_sntp_waiting"):
                        self.assertEqual(d.byte(name), int(not failed))
                    self.assertEqual(d.byte("_status_bar_dirty"), int(failed))
                    self.assertEqual((uart.sent, uart.data_reads), (b"" if failed else b"Z", 0))
                    if failed:
                        for state in (1, 2):
                            d.m.memory[d.symbols["_uart_tx_failed"]] = state
                            d.m.memory[d.symbols["_status_bar_dirty"]] = 0
                            io, reads = d.io, d.state_reads
                            self.invoke(d, entry, compatible=compatible)
                            self.assertEqual((d.carry, d.io, d.failures), (True, io, 1))
                            self.assertEqual(d.state_reads - reads, 1)
                            self.assertEqual((d.byte("_uart_tx_failed"), d.byte("_status_bar_dirty")), (state, 0))
                    self.assertEqual(uart.errors, [])

    def test_try_write_fast_samples_once_and_preserves_pending_rx(self):
        for iff in (False, True):
            with self.subTest(iff=iff):
                d, uart = self.driver(duplex="divmmc_duplex", busy=1)
                uart.feed(b"Q")
                for busy, cycles in ((True, 97), (False, 136)):
                    previous_io, previous_status = d.io, uart.status_reads
                    took = self.invoke(d, "uart_try_write_fast", byte=0x80, iff=iff)
                    self.assertEqual((took, d.carry, d.m.de), (cycles, busy, 0x22E7))
                    if busy:
                        self.assertEqual((d.m.f & 0xC0, d.m.bc), (0x80, 0xFD3B))
                    self.assertEqual(uart.status_reads - previous_status, 1)
                    self.assertEqual(d.io - previous_io, 2 if busy else 4)
                    self.assertEqual((uart.sent, uart.data_reads), (b"" if busy else bytes([0x80]), 0))
                    self.assertEqual(d.byte("_uart_tx_failed"), 0)
                self.assertEqual((uart.status_reads, d.state_reads, d.failures), (2, 2, 0))
                d.call("uart_read")
                self.assertEqual((d.carry, d.m.a, uart.errors), (True, ord("Q"), []))

    def test_try_write_fast_busy_hint_then_read_without_repoll(self):
        d, uart = self.driver(duplex="divmmc_duplex", block_at=0)
        d.call("uart_try_write_fast", l=0x5A)
        self.assertEqual((d.carry, d.m.f & 0xC0, d.m.bc), (True, 0, 0xFD3B))
        uart.feed(b"\x00\xa5")
        for expected, carry in ((0x00, 0), (0xA5, 1)):
            for _ in range(2):  # Leave the held byte alone until a slot is available.
                d.call("uart_try_write_fast")
                self.assertEqual(
                    (d.carry, d.m.f & 0xC0, uart.waiting), (True, 0x80, expected)
                )
            samples = uart.status_reads
            d.call("uart_read_sampled", f=carry, de=0x1234, hl=0x345A)
            self.assertEqual((d.m.a, d.m.de, d.m.hl), (expected, 0x1234, 0x345A))
            self.assertEqual((uart.status_reads, d.carry), (samples, carry))
            d.elapsed += FRAME  # one serial frame before the next byte
        self.assertEqual((uart.sent, uart.data_reads, uart.errors), (b"", 2, []))
        uart.block_at = None
        d.call("uart_try_write_fast")
        self.assertEqual((d.carry, uart.sent, uart.data_reads), (False, b"Z", 2))

    def test_try_write_fast_rejects_latched_states_without_io(self):
        for state in (1, 2, 0x80, 0xFF):
            d, uart = self.driver(duplex="divmmc_duplex")
            d.m.memory[d.symbols["_uart_tx_failed"]] = state
            took = self.invoke(d, "uart_try_write_fast", byte=0, flags=0)
            self.assertEqual((took, d.carry, d.m.de, d.io), (47, True, 0x22E7, 0))
            self.assertTrue(d.m.f & 0x40)  # Z identifies a latched failure.
            self.assertEqual((d.byte("_uart_tx_failed"), d.state_reads, d.failures), (state, 1, 0))

    def test_read_block_one_byte_needs_no_stack_or_extra_poll(self):
        for value in (0, 0x80, 0xFF):
            uart = ClassicUart()
            d = Driver(("divmmc_core.inc", "divmmc_read_block.inc", "divmmc_vars.inc"), uart)
            uart.stack = lambda: d.m.sp
            uart.feed([value, 0xA5])
            uart.busy_until = FRAME  # TX busy does not veto RX
            took = d.call("uart_read_block", hl=0xC0FF, b=1, f=1)
            self.assertEqual((took, d.carry, d.m.hl, d.m.d, d.m.memory[0xC0FF]),
                             (134, True, 0xC100, 0, value))
            self.assertEqual((uart.status_reads, uart.data_reads, min(uart.stacks), uart.reg),
                             (1, 1, STACK, 0xC7))
            self.assertEqual((list(uart.queue), uart.errors), ([0xA5], []))
            took = d.call("uart_read_block", hl=d.m.hl, b=1, f=1)
            self.assertEqual((took, d.carry, d.m.hl, d.m.d), (61, False, 0xC100, 1))

    def test_read_block_last_poll_accepts_or_defers_one_byte(self):
        # The 32nd poll reuses the initial sample code. A later byte belongs to the next call.
        for gap, room in ((871, 0), (872, 1)):
            with self.subTest(gap=gap):
                uart = ClassicUart(rx_delays=[gap - FRAME])
                d = Driver(("divmmc_core.inc", "divmmc_read_block.inc", "divmmc_vars.inc"), uart)
                uart.stack = lambda: d.m.sp
                uart.feed(b"AB")
                uart.busy_until = 2000
                d.call("uart_read_block", hl=0xC0FF, b=2)
                self.assertEqual((uart.status_reads, d.carry, d.m.d), (33, room == 0, room))
                if not d.carry:
                    d.call("uart_read_block", hl=d.m.hl, b=d.m.d)
                self.assertEqual((d.carry, d.m.hl, uart.data_reads, uart.errors),
                                 (True, 0xC101, 2, []))
                self.assertEqual(bytes(d.m.memory[0xC0FF:0xC101]), b"AB")

    def test_read_block_releases_cts_at_nominal_and_divtiesus_rates(self):
        uart = ClassicUart()
        d = Driver(("divmmc_core.inc", "divmmc_read_block.inc", "divmmc_vars.inc"), uart)
        uart.stack = lambda: d.m.sp
        data = bytes(range(256))
        buf = 0xC0FF
        for ticks in range(FRAME, 313):
            with self.subTest(ticks=ticks):
                d.elapsed += ticks
                uart.stacks.clear()
                uart.rx_delays = iter([ticks - FRAME] * 256)
                uart.feed(data)
                d.m.memory[buf - 1] = d.m.memory[buf + 256] = 0xA5
                took = d.call("uart_read_block", hl=buf, b=0)
                self.assertEqual((took, d.carry, d.m.hl, d.m.d), (90681, True, buf + 256, 0))
                self.assertEqual(bytes(d.m.memory[buf - 1:buf + 257]), b"\xA5" + data + b"\xA5")
                self.assertEqual((min(uart.stacks), d.m.sp, uart.reg, uart.errors),
                                 (STACK - 2, STACK + 2, 0xC7, []))

        # An isolated byte with room for more runs all 32 idle polls.
        d.elapsed += 312
        uart.status_reads = 0
        uart.feed(b"Z")
        self.assertEqual(d.call("uart_read_block", hl=buf, b=2), 974)
        self.assertEqual((uart.status_reads, d.m.memory[buf], d.m.hl), (33, ord("Z"), buf + 1))
        self.assertEqual((d.carry, d.m.d, d.m.sp, uart.errors), (False, 1, STACK + 2, []))

    def test_duplex_full_length_streams(self):
        # The old loop missed TX readiness at 308 T despite passing at nominal 304 T.
        for example in self.duplex_images:
            for rx, tx in ((FRAME, FRAME), (308, 308), (308, 312), (312, 308), (312, 312)):
                with self.subTest(example=example, rx=rx, tx=tx):
                    self.check_full_length_streams(example, rx, tx)

    def test_shared_duplex_with_long_uart_delays(self):
        # Stretch peripheral delays only. The Classic CPU clock stays fixed.
        for scale in (2, 4, 8):
            for rx, tx in ((308, 308), (308, 312), (312, 308), (312, 312)):
                with self.subTest(scale=scale, rx=rx, tx=tx):
                    self.check_full_length_streams("divmmc_duplex_shared", rx * scale, tx * scale)

    def check_full_length_streams(self, example, rx_ticks, tx_ticks):
        d, uart = self.driver(duplex=example, rx_delays=[rx_ticks - FRAME] * 255, tx_ticks=tx_ticks)
        tx, rx = 0xC100, 0xC300
        outgoing = bytes((7 * i) & 255 for i in range(255))
        incoming = bytes((3 * i + 1) & 255 for i in range(255))
        d.m.set_memory_block(tx, outgoing)
        d.m.memory[rx - 1] = d.m.memory[rx + 255] = 0xA5
        uart.feed(incoming)
        d.m.iff1 = d.m.iff2 = True
        took = d.call("divmmc_duplex_send", hl=tx, b=255, de=rx, c=255)
        if tx_ticks <= 312:  # nominal and calibrated Classic intervals
            cycles = 361 if example == "divmmc_duplex_shared" else 420
            self.assertEqual((round(took / 255), d.io), (cycles, 2040))
            self.assertLessEqual(uart.status_reads, 512)
        else:
            self.assertLessEqual(uart.status_reads, 16 * 255)
        self.assertGreaterEqual(min(uart.stacks), STACK - 6)
        self.assertEqual((d.carry, d.m.hl, d.m.b, uart.sent), (False, tx + 255, 0, outgoing))
        self.assertEqual((d.m.de, d.m.c, bytes(d.m.memory[rx:rx + 255])), (rx + 255, 0, incoming))
        self.assertEqual((d.m.memory[rx - 1], d.m.memory[rx + 255]), (0xA5, 0xA5))
        self.assertEqual((d.m.sp, d.m.iff1, d.m.iff2, uart.errors), (STACK + 2, True, True, []))

    def test_duplex_stall_preserves_unsent_suffix_and_rx_capacity(self):
        for example in self.duplex_images:
            with self.subTest(example=example):
                self.check_stall_preserves_unsent_suffix_and_rx_capacity(example)

    def check_stall_preserves_unsent_suffix_and_rx_capacity(self, example):
        d, uart = self.driver(duplex=example, block_at=2)
        tx, rx = 0xC100, 0xC200
        data = bytes([0, 0x80, 0xFF, 0x42])
        d.m.set_memory_block(tx, data)
        d.m.set_memory_block(rx - 1, b"<...>")
        uart.feed(b"WXYZ")
        d.call("divmmc_duplex_send", hl=tx, b=len(data), de=rx, c=3)
        self.assertEqual((d.carry, uart.sent, d.m.hl, d.m.b), (True, data[:2], tx + 2, 2))
        self.assertEqual((d.m.de, d.m.c, bytes(d.m.memory[rx-1:rx+4])), (rx + 3, 0, b"<WXY>"))
        self.assertEqual((d.byte("_uart_tx_failed"), d.failures, d.m.sp), (0, 0, STACK + 2))

        uart.block_at = None
        d.call("divmmc_duplex_send")  # reuse the returned pointers/counts, with RX full
        self.assertEqual((d.carry, uart.sent, d.m.hl, d.m.b), (False, data, tx + len(data), 0))
        self.assertEqual((d.m.de, d.m.c, uart.data_reads, d.m.memory[rx+3]), (rx + 3, 0, 3, ord(">")))
        d.call("uart_read")
        self.assertEqual((d.carry, d.m.a, uart.errors), (True, ord("Z"), []))

    def test_duplex_budget_empty_tx_and_latched_failure(self):
        for example in self.duplex_images:
            with self.subTest(example=example):
                self.check_budget_empty_tx_and_latched_failure(example)

    def check_budget_empty_tx_and_latched_failure(self, example):
        d, uart = self.driver(duplex=example, block_at=0)
        tx, rx = 0xC100, 0xC200
        uart.feed(b"X")
        for count, state, carry in ((0, 0, False), (1, 2, True)):
            d.m.memory[d.symbols["_uart_tx_failed"]] = state
            d.call("divmmc_duplex_send", hl=tx, b=count, de=rx, c=1)
            self.assertEqual((d.carry, d.m.hl, d.m.b, d.m.de, d.m.c), (carry, tx, count, rx, 1))
            self.assertEqual((d.io, d.byte("_uart_tx_failed")), (0, state))
        d.m.memory[d.symbols["_uart_tx_failed"]] = 0
        d.call("divmmc_duplex_send", hl=tx, b=1, de=rx, c=0)
        self.assertEqual((d.carry, d.m.hl, d.m.b, d.m.de, d.m.c), (True, tx, 1, rx, 0))
        self.assertEqual((uart.status_reads, uart.data_reads, uart.sent), (16, 0, b""))
        self.assertEqual((d.byte("_uart_tx_failed"), d.failures, uart.errors), (0, 0, []))

    def test_shared_duplex_late_rx_and_poll_budget(self):
        for busy, arrival, samples, received in (
            (0, 0, 2, 1), (0, 180, 3, 1), (0, 200, 4, 1), (0, 230, 3, 0),
            (14, 3000, 15, 0), (15, 3000, 16, 0), (16, 3000, 16, 0),
            (14, 2320, 15, 1), (15, 2440, 16, 1), (16, 2440, 16, 1),
        ):
            with self.subTest(busy=busy, arrival=arrival):
                d, uart = self.driver(duplex="divmmc_duplex_shared", busy=busy)
                uart.next_at = arrival
                uart.feed(b"\xFF")
                d.m.memory[0xC100] = ord("Z")
                d.call("divmmc_duplex_send", hl=0xC100, b=1, de=0xC200, c=1)
                self.assertEqual((uart.status_reads, uart.data_reads), (samples, received))
                self.assertEqual((d.m.de, d.m.c), (0xC200 + received, 1 - received))
                self.assertEqual(d.m.memory[0xC200], 0xFF if received else 0)
                self.assertEqual((d.carry, uart.sent, uart.errors),
                                 (busy == 16, b"" if busy == 16 else b"Z", []))

    def test_shared_duplex_irregular_rx(self):
        self.check_delayed_rx(180, (i * 17 % 65 for i in range(255)), tail=0)
        self.check_delayed_rx(303, (), tail=1)  # first RX arrives after the first TX

    def check_delayed_rx(self, arrival, delays, tail):
        d, uart = self.driver(duplex="divmmc_duplex_shared", rx_delays=delays)
        tx, rx = 0xC100, 0xC300
        outgoing = bytes(range(255))
        incoming = outgoing[::-1]
        d.m.set_memory_block(tx, outgoing)
        uart.next_at = arrival
        uart.feed(incoming)
        took = d.call("divmmc_duplex_send", hl=tx, b=255, de=rx, c=255)
        self.assertEqual((d.carry, uart.sent, d.m.c, uart.errors), (False, outgoing, tail, []))
        self.assertEqual(bytes(d.m.memory[rx:d.m.de]), incoming[:255 - tail])
        self.assertLess(took, 420 * 255)
        if tail:
            d.elapsed = uart.busy_until
            d.call("uart_read")
            self.assertEqual((d.carry, d.m.a, uart.errors), (True, incoming[-1], []))

    def test_shared_duplex_retries_while_tx_busy_up_to_2496_t(self):
        # Inject long TX stalls near the final status sample (2497 T).
        for ticks in (2431, 308 * 8, 312 * 8):
            for room, arrival, received in (
                (0, 0, 0), (1, 0, 1), (1, 180, 1), (1, 200, 1), (2, 2000, 1), (1, 3000, 0),
            ):
                with self.subTest(ticks=ticks, room=room, arrival=arrival):
                    d, uart = self.driver(duplex="divmmc_duplex_shared")
                    uart.busy_until = ticks
                    uart.next_at = arrival
                    uart.feed(b"Z")
                    d.m.memory[0xC100] = 0xA5
                    d.call("divmmc_duplex_send", hl=0xC100, b=1, de=0xC200, c=room)
                    self.assertLessEqual(uart.status_reads, 16)
                    self.assertEqual((uart.data_reads, d.m.c, d.m.de), (received, room - received, 0xC200 + received))
                    self.assertEqual((uart.sent, d.carry, uart.errors), (b"\xA5", False, []))

    def test_preexisting_states_reject_without_io_or_effects(self):
        for compatible in (False, True):
            for state in (1, 2, 0x41, 0xFF):
                with self.subTest(compatible=compatible, state=state):
                    d, uart = self.driver(compatible)
                    d.m.memory[d.symbols["_uart_tx_failed"]] = state
                    self.invoke(d, "uart_write" if compatible else "_ay_uart_send", compatible=compatible)
                    self.assertEqual((d.carry, d.io, d.state_reads, d.failures), (True, 0, 1, 0))
                    self.assertEqual(d.byte("_uart_tx_failed"), state)

    def test_scalar_rx_and_bounded_initialization(self):
        d, uart = self.driver()
        self.assertEqual(d.call("uartRead", de=0x12E7, hl=0x3456), 60)
        self.assertFalse(d.carry)
        for byte in (0, 0x7F, 0x80, 0xFF):
            uart.feed(bytes([byte]))
            d.elapsed += 304
            self.assertEqual(d.call("uartRead"), 103)
            self.assertEqual((d.carry, d.m.a, d.m.de, d.m.hl), (True, byte, 0x12E7, 0x3456))
        for absent in (False, True):
            with self.subTest(absent=absent):
                d, uart = self.driver(absent=absent)
                d.m.memory[d.symbols["_uart_tx_failed"]] = 2
                uart.feed(bytes(range(64)))
                self.assertLess(d.call("_ay_uart_init"), 100000)
                self.assertEqual((d.byte("frames"), uart.status_reads), (10, 523))
                self.assertEqual(d.byte("_uart_tx_failed"), 0)
                self.assertEqual(d.failures, 0)
                if absent:
                    self.assertEqual(uart.data_reads, 523)
                self.assertEqual(uart.errors, [])

    def test_classic_string_failure_and_inline_sntp_e_lifetime(self):
        command = b"CMD arg\r\n"
        for failed_at in (None, 0, 4, len(command) - 1):
            with self.subTest(failed_at=failed_at):
                d, uart = self.driver(block_at=failed_at)
                uart.feed(b"RX")
                d.m.set_memory_block(0xC100, command + b"\0")
                d.call("_uart_send_string", hl=0xC100)
                count = len(command) if failed_at is None else failed_at
                self.assertEqual((d.carry, uart.sent, d.m.hl), (failed_at is not None, command[:count], 0xC100 + count))
                self.assertEqual((d.failures, uart.data_reads), (int(failed_at is not None), 0))
                self.assertEqual(d.m.sp, STACK + 2)
        for number in (10, 13, 19):
            with self.subTest(timezone=number):
                d, uart = self.driver()
                d.call("classic_timezone", a=number)
                self.assertEqual(uart.sent, str(number).encode())
                self.assertEqual(d.m.e, number - 10)
                self.assertFalse(d.carry)

    def test_open_and_closed_fast_cores_are_the_same_code(self):
        # Two files hold this code because z88dk finds a nested include only
        # with -I, and the fast selection has always built without it.
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            images = {}
            for name in ("divmmc_fast_open.inc", "divmmc_fast.inc"):
                lines = ["uart_tx_failed EQU 0x9000", "uart_tx_fail EQU 0x9123",
                         f'    INCLUDE "{source(name)}"']
                images[name] = assemble(tmp, "one", [f"    ORG {ORG}"] + lines,
                                        "z88dk-z80asm", "-b", "-o=one.bin", "one.asm")
            self.assertEqual(images["divmmc_fast.inc"],
                             images["divmmc_fast_open.inc"] + bytes([0xC3, 0x23, 0x91]))

    def test_default_and_compatible_selections_and_send_helpers(self):
        command = b"CMD arg\r\n"
        for parts, size in ((["divmmc_fast.inc", "divmmc_tx_fail.inc"], 68),
                            # Left open, the core runs into the destination: no jump.
                            (["divmmc_fast_open.inc", "divmmc_tx_fail.inc"], 65),
                            (["divmmc_core.inc"], CORE["divmmc"]), (["divmmc.inc"], COMPLETE["divmmc"])):
            with self.subTest(parts=parts), tempfile.TemporaryDirectory() as folder:
                tmp = Path(folder)
                includes = [source(p) for p in parts + ["divmmc_vars.inc"]]
                image = sjasmplus(tmp, "sj", includes)
                self.assertEqual(image, z80asm(tmp, "z80", includes))
                self.assertEqual(len(image), size + 1)
                table = symbols((tmp / "sj.sym").read_text())
                self.assertEqual("uart_write" in table, parts[-1] != "divmmc_tx_fail.inc")
                if "uart_write" not in table:
                    uart = ClassicUart(absent=True)
                    d = Driver((), uart, linked=({ORG: image}, table))
                    uart.stack = lambda: d.m.sp
                    self.assertLess(d.call("uart_write_fast", hl=0x345A, de=0x22E7), 12000)
                    self.assertEqual((d.carry, d.byte("uart_tx_failed"), uart.status_reads), (True, 1, 256))
                    self.assertEqual((d.m.e, d.m.hl, d.m.sp), (0xE7, 0x345A, STACK + 2))
                    for state in (1, 2):
                        d.m.memory[table["uart_tx_failed"]] = state
                        d.io = 0
                        d.call("uart_write_fast")
                        self.assertEqual((d.carry, d.io, d.byte("uart_tx_failed")), (True, 0, state))
                    continue
                for helper in ("uart_write_string", "uart_write_block"):
                    for failed_at in (None, 0, 4, len(command) - 1):
                        uart = ClassicUart(block_at=failed_at)
                        d = Driver(parts + ["send.inc", "divmmc_vars.inc"], uart)
                        uart.stack = lambda: d.m.sp
                        uart.feed(b"RX")
                        d.m.set_memory_block(0xC100, command + b"\0")
                        d.call(helper, hl=0xC100, bc=len(command), de=0x12E7, ix=0x1234, iy=0x5678)
                        count = len(command) if failed_at is None else failed_at
                        self.assertEqual((d.carry, uart.sent, d.m.hl), (failed_at is not None, command[:count], 0xC100 + count))
                        if helper == "uart_write_block":
                            self.assertEqual(d.m.bc, len(command) - count)
                        self.assertEqual((d.m.de, d.m.ix, d.m.iy, d.m.sp), (0x12E7, 0x1234, 0x5678, STACK + 2))
                        self.assertEqual(uart.data_reads, 0)
                        self.assertEqual(d.byte("uart_tx_failed"), int(failed_at is not None))
                        if failed_at is not None:
                            d.io = 0
                            d.call("uart_write", a=ord("!"))
                            self.assertEqual((d.carry, d.io), (True, 0))
                        self.assertEqual(uart.errors, [])


if __name__ == "__main__":
    unittest.main()

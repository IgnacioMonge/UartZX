"""Spectrum Next backend against a UART model built from the Next core HDL
(src/serial/uart.vhd) and ports.txt.

Modelled: 512-byte RX FIFO, 64-byte TX FIFO, sticky overflow and framing bits
cleared by any status read, the per-byte "received after an error" tag, FIFO
reset through the frame register, and the NextReg select/data pair. A write to
a full TX FIFO and a data read from an empty RX FIFO are errors. Timing is
emulated T-states, not hardware.
"""

import unittest
from collections import deque
from pathlib import Path

from harness import STACK, Driver

BAUDS = (9600, 19200, 38400, 57600, 230400, 460800, 576000, 921600, 1152000, 2000000)
PARTS = (
    ("next.inc",)
    + tuple(f"next_baud_{baud}.inc" for baud in BAUDS)
    + ("next_read_block_now.inc", "next_read_near_full.inc", "next_write_block.inc",
       "next_flush_budget.inc", "next_try_write.inc",
       "next_tx_idle.inc", "next_baud_khz.inc", "next_flow.inc",
       "send.inc", "next_vars.inc")
)
# The core without the blocking writer, for consumers that only try writes.
TRY_PARTS = ("next_core_try.inc", "next_try_write.inc", "next_read_block.inc", "next_vars.inc")
# NextReg 0x11 indices 0..6 plus the legacy 27 MHz entry (docs/hardware.md).
CLOCKS = (28000000, 28571429, 29464286, 30000000, 31000000, 32000000, 33000000, 27000000)  # fmt: skip
BYTE = 304  # T-states per byte: 115200 baud at 3.5 MHz
BUFFER = 0xC000
OVERFLOW, FRAMING = 0x04, 0x40
# IM1 toggles the selector between timing (0x11) and CPU speed (0x07).
NEXTREG_IRQ = bytes.fromhex("F5 C5 01 3B 24 ED 78 EE 16 ED 79 C1 F1 FB C9")


class NextUart:
    def __init__(self):
        self.timing = 0
        self.nextreg = 0
        self.reset = []  # (clock, value) written to NextReg 0x02
        self.select = []
        self.frame = []
        self.selected = 0  # ESP=0, Pi=1; traffic below models only the ESP
        self.divisors = [0, 0]  # 17-bit prescaler for ESP and Pi
        self.frame_registers = [0x18, 0x18]
        self.fifo = deque()  # (byte, received after an error)
        self.arrivals = deque()  # (clock, byte or None for a framing error)
        self.overflow = self.framing = False
        self.tx_done = deque()  # completion times of queued TX bytes
        self.tx_stuck = False
        self.byte = BYTE  # T-states a TX byte takes on the wire
        self.stick_at = None  # TX sticks once this many bytes are sent
        self.full_seen = 0  # status reads that found the TX FIFO full
        self.sent = bytearray()
        self.errors = []

    def feed(self, data, spacing=0):
        """Queue bytes `spacing` T-states apart, the first one now."""
        at = self.arrivals[-1][0] + spacing if self.arrivals else self.clock()
        for byte in data:
            self.arrivals.append((at, byte))
            at += spacing

    def _advance(self):
        now = self.clock()
        while self.arrivals and self.arrivals[0][0] <= now:
            _, byte = self.arrivals.popleft()
            if byte is None:
                self.framing = True
            elif len(self.fifo) >= 512:
                self.overflow = True
            else:
                self.fifo.append((byte, self.overflow or self.framing))
        while self.tx_done and self.tx_done[0] <= now:
            self.tx_done.popleft()

    def _tx_full(self):
        return self.tx_stuck or len(self.tx_done) >= 64

    def inp(self, port):
        self._advance()
        if port == 0x133B:
            status = (
                (0x40 if self.framing else 0)
                | (0x20 if self.fifo and self.fifo[0][1] else 0)
                | (0x10 if not self.tx_done else 0)
                | (0x08 if len(self.fifo) >= 384 else 0)
                | (0x04 if self.overflow else 0)
                | (0x02 if self._tx_full() else 0)
                | (0x01 if self.fifo else 0)
            )
            self.overflow = self.framing = False
            self.full_seen += bool(status & 0x02)
            return status
        if port == 0x143B:
            if not self.fifo:
                self.errors.append("data read from an empty RX FIFO")
                return 0
            return self.fifo.popleft()[0]
        if port == 0x153B:
            return (self.selected << 6) | (self.divisors[self.selected] >> 14)
        if port == 0x163B:
            return self.frame_registers[self.selected]
        if port == 0x243B:
            return self.nextreg
        if port == 0x253B:
            if self.nextreg == 0x07:
                return 0x33  # 28 MHz requested and active
            return self.timing if self.nextreg == 0x11 else 0xA5
        return 0xFF

    def out(self, port, value):
        self._advance()
        if port == 0x133B:
            if self._tx_full():
                self.errors.append("write to a full TX FIFO")
            else:
                self.sent.append(value)
                self.tx_stuck |= len(self.sent) == self.stick_at
                start = self.tx_done[-1] if self.tx_done else self.clock()
                self.tx_done.append(start + self.byte)
        elif port == 0x143B:
            divisor = self.divisors[self.selected]
            if value & 0x80:
                self.divisors[self.selected] = (divisor & ~0x3F80) | ((value & 0x7F) << 7)
            else:
                self.divisors[self.selected] = (divisor & ~0x7F) | value
        elif port == 0x153B:
            self.select.append(value)
            self.selected = (value >> 6) & 1
            if value & 0x10:
                low = self.divisors[self.selected] & 0x3FFF
                self.divisors[self.selected] = low | ((value & 7) << 14)
        elif port == 0x163B:
            self.frame.append(value)
            self.frame_registers[self.selected] = value
            if not self.selected and value & 0x80:
                self.fifo.clear()
                self.tx_done.clear()
                self.overflow = self.framing = False
        elif port == 0x243B:
            self.nextreg = value
        elif port == 0x253B and self.nextreg == 0x02:
            self.reset.append((self.clock(), value))


class NoUart:
    def inp(self, port):
        return 0xFF

    def out(self, port, value):
        pass


class FlushStatusUart(NextUart):
    """Inject RX events on selected status reads."""

    def __init__(self, status_at):
        super().__init__()
        self.status_at = status_at
        self.samples = 0

    def inp(self, port):
        event = 0
        if port == 0x133B:
            self.samples += 1
            event = self.status_at(self.samples)
            if event & 1:
                self.feed(b"X")
        return super().inp(port) | (event & 0xC4)


class Next(unittest.TestCase):
    def setUp(self):
        self.uart = NextUart()
        self.d = Driver(PARTS, self.uart)

    def tearDown(self):
        self.assertEqual(self.uart.errors, [])

    def errors(self, d=None):
        return (d or self.d).byte("uart_rx_errors")

    def table(self, baud):
        address = self.d.symbols[f"uart_baud_{baud}"]
        memory = self.d.m.memory
        return [
            memory[address + 2 * i] | memory[address + 2 * i + 1] << 8 for i in range(8)
        ]

    def test_baud_tables_are_nearest_divisors(self):
        for baud in (115200,) + BAUDS:
            for clock, divisor in zip(CLOCKS, self.table(baud)):
                best = min(
                    (clock // baud, clock // baud + 1),
                    key=lambda d: abs(clock / d - baud),
                )
                self.assertEqual(divisor, best, (baud, clock))
                self.assertLess(divisor, 1 << 14)  # bits 16..14 stay zero

    def test_fast_baud_metadata_matches_the_programmed_divisors(self):
        for baud in (1152000, 2000000):
            address = self.d.symbols[f"uart_baud_khz_{baud}"]
            for i, (clock, divisor) in enumerate(zip(CLOCKS, self.table(baud))):
                khz = int.from_bytes(self.d.m.memory[address + 2*i:address + 2*i + 2],
                                     "little")
                self.assertEqual(khz, (clock + 500 * divisor) // (1000 * divisor))
                self.assertLessEqual(abs(khz * 1000 - clock / divisor), 500)
                self.assertLess(abs(khz * 1000 / (clock / divisor) - 1), 0.0005)

    def test_model_frame_selection_and_divisor_write_enable(self):
        uart = self.uart
        uart.out(0x153B, 0x15)  # ESP upper divisor=5
        uart.out(0x143B, 0x01)
        uart.out(0x143B, 0x82)
        uart.out(0x163B, 0x0D)
        uart.out(0x153B, 0x53)  # Pi upper divisor=3
        uart.out(0x143B, 0x7F)
        uart.out(0x143B, 0x81)
        uart.out(0x163B, 0x72)
        self.assertEqual((uart.inp(0x153B), uart.inp(0x163B)), (0x43, 0x72))
        uart.out(0x153B, 0)     # selection alone must not overwrite ESP divisor
        self.assertEqual((uart.inp(0x153B), uart.inp(0x163B)), (5, 0x0D))
        self.assertEqual(uart.divisors, [0x14101, 0xC0FF])

    def test_flow_changes_only_esp_bit5_and_preserves_traffic_and_abi(self):
        d, uart = self.d, self.uart
        for enabled in (False, True):
            for selected in (0, 1):
                for frame in range(128):  # all operational combinations, reset clear
                    for routine, mask in (("uart_flow_enable", 0x20),
                                          ("uart_flow_disable", 0)):
                        with self.subTest(iff=enabled, selected=selected, frame=frame,
                                          routine=routine):
                            uart.selected = selected
                            uart.divisors = [0xD234, 0x16789]
                            uart.frame_registers = [frame, 0x4B]
                            uart.fifo = deque([(0x41, False), (0x42, True)])
                            uart.tx_done = deque([d.clock() + 1_000_000])
                            uart.overflow = uart.framing = True
                            d.m.memory[d.symbols["uart_rx_errors"]] = FRAMING
                            d.m.memory[d.symbols["uart_tx_failed"]] = 2
                            d.m.iff1 = d.m.iff2 = enabled
                            d.io = 0
                            self.assertLess(d.call(routine, hl=0x1234, ix=0x5678,
                                                   iy=0x9ABC), 300)
                            self.assertEqual(uart.frame_registers,
                                             [(frame & 0xDF) | mask, 0x4B])
                            self.assertEqual((uart.selected, uart.divisors),
                                             (selected, [0xD234, 0x16789]))
                            self.assertEqual((list(uart.fifo), len(uart.tx_done),
                                              uart.overflow, uart.framing),
                                             ([(0x41, False), (0x42, True)], 1, True, True))
                            self.assertEqual((self.errors(), d.byte("uart_tx_failed")),
                                             (FRAMING, 2))
                            self.assertEqual((d.m.hl, d.m.ix, d.m.iy, d.m.sp,
                                              d.m.iff1, d.m.iff2, d.io),
                                             (0x1234, 0x5678, 0x9ABC, 0xFF02,
                                              enabled, enabled, 5))

    def test_flow_serializes_selection_frame_update_and_restore(self):
        accesses = []

        class Checked(NextUart):
            def inp(uart, port):
                accesses.append(("in", port, d.m.iff1))
                return super().inp(port)

            def out(uart, port, value):
                accesses.append(("out", port, d.m.iff1))
                super().out(port, value)

        uart = Checked()
        d = Driver(("next_core.inc", "next_flow.inc", "next_vars.inc"), uart)
        uart.selected = 1
        for routine in ("uart_flow_enable", "uart_flow_disable"):
            accesses.clear()
            d.m.iff1 = d.m.iff2 = True
            d.call(routine)
            self.assertEqual(accesses, [("in", 0x153B, False), ("out", 0x153B, False),
                                        ("in", 0x163B, False), ("out", 0x163B, False),
                                        ("out", 0x153B, False)])
            self.assertEqual((uart.selected, d.m.iff1, d.m.iff2), (1, True, True))
        self.assertEqual(uart.errors, [])
        d.call("uart_init")
        self.assertEqual(uart.frame_registers[0], 0x18, "init always turns flow off")

    def test_tx_idle_includes_the_last_byte_on_the_wire_and_keeps_rx_errors(self):
        d, uart = self.d, self.uart
        uart.byte = 10000
        d.call("uart_write", a=0x55)
        uart.feed([None, 0x41])
        d.io = 0
        d.call("uart_tx_idle", de=0x1234, hl=0x5678, ix=0x1357, iy=0x2468)
        self.assertEqual((d.carry, d.io, self.errors()), (False, 1, FRAMING))
        self.assertEqual((d.m.de, d.m.hl, d.m.ix, d.m.iy, d.m.iff1),
                         (0x1234, 0x5678, 0x1357, 0x2468, False))
        self.assertEqual(len(uart.fifo), 1, "the query must not consume RX")
        # The model tracks completion of the last serial byte, not only FIFO room.
        d.elapsed = uart.tx_done[-1]
        d.call("uart_tx_idle")
        self.assertTrue(d.carry)
        d.m.memory[d.symbols["uart_tx_failed"]] = 2
        d.call("uart_tx_idle")
        self.assertEqual((d.carry, d.byte("uart_tx_failed")), (True, 2))

    def test_status_queries_and_immediate_tx_for_every_flag_combination(self):
        d, uart = self.d, self.uart
        for status in range(256):
            uart.inp = lambda port: status if port == 0x133B else 0x5A
            errors = status & (FRAMING | OVERFLOW)
            ready = bool(status & 1) and not errors
            for routine, carry, io in (
                ("uart_ready", ready, 1),
                ("uart_read_raw", ready, 1 + int(ready)),
                ("uart_tx_idle", bool(status & 0x10), 1),
                ("uart_try_write", bool(status & 2), 1 if status & 2 else 2),
            ):
                with self.subTest(routine=routine, status=status):
                    d.m.memory[d.symbols["uart_rx_errors"]] = 0
                    d.io = 0
                    uart.tx_done.clear()
                    d.call(routine, a=0x55)
                    self.assertEqual((d.carry, d.io, self.errors()), (carry, io, errors))
                    if routine == "uart_read_raw" and ready:
                        self.assertEqual(d.m.a, 0x5A)

    def test_init_programs_the_uart(self):
        d = self.d
        for timing in range(8):
            self.uart.timing = timing
            self.uart.selected = 1
            self.uart.divisors = [0x1FFFF, 0x12345]
            self.uart.select.clear()
            self.uart.frame.clear()
            self.uart.feed(b"stale")
            d.m.memory[d.symbols["uart_tx_failed"]] = 1
            d.m.memory[d.symbols["uart_rx_errors"]] = OVERFLOW
            iff = bool(timing & 1)
            took = d.call("uart_init", iff1=iff, iff2=iff)
            self.assertEqual((took, d.m.de, d.m.iff1, d.m.iff2), (364 if iff else 360, 2 * timing, iff, iff))
            self.assertEqual(self.uart.select, [0x30, 0x30])
            self.assertEqual(self.uart.frame, [0x98, 0x18])
            self.assertEqual(self.uart.divisors, [self.table(115200)[timing], 0x12345])
            self.assertEqual((d.byte("uart_tx_failed"), self.errors()), (0, 0))
            d.call("uart_read")
            self.assertFalse(d.carry)

    def test_set_baud(self):
        d = self.d
        for timing in range(8):
            self.uart.timing = timing
            d.call("uart_init")  # re-init must replace the previous timing, including mode 0
            self.uart.nextreg = 7
            d.m.memory[d.symbols["uart_tx_failed"]] = 2
            d.m.memory[d.symbols["uart_rx_errors"]] = FRAMING
            for baud in (115200,) + BAUDS:
                self.uart.selected = 1
                self.uart.divisors = [0x1FFFF, 0x12345]
                d.io = 0
                took = d.call("uart_set_baud", hl=d.symbols[f"uart_baud_{baud}"])
                self.assertEqual((took, d.io, self.uart.nextreg, d.m.de), (163, 3, 7, 2 * timing))
                self.assertEqual(self.uart.selected, 0)
                self.assertEqual(self.uart.divisors, [self.table(baud)[timing], 0x12345])
                self.assertEqual((d.byte("uart_tx_failed"), self.errors()), (2, FRAMING))

    def test_set_baud_before_init_samples_once_without_resetting_the_uart(self):
        d = self.d
        self.uart.timing = 0xFF  # reserved bits set, timing index 7
        self.uart.feed(b"Q")
        for ticks, accesses in ((285, 5), (163, 3)):
            d.io = 0
            took = d.call("uart_set_baud", hl=d.symbols["uart_baud_115200"], iff1=False, iff2=False)
            self.assertEqual((took, d.io, d.m.de, self.uart.divisors[0]), (ticks, accesses, 14, 234))
            self.assertFalse(d.m.iff1 or d.m.iff2)
        self.assertEqual(self.uart.frame, [])
        d.call("uart_read")
        self.assertEqual((d.carry, d.m.a), (True, ord("Q")))

    def test_set_divisor_uses_one_word_without_nextregs(self):
        d = self.d
        self.uart.nextreg = 7
        for baud in (115200,) + BAUDS:
            for timing, divisor in enumerate(self.table(baud)):
                self.uart.selected = 1
                self.uart.divisors = [0x1FFFF, 0x12345]
                iff = bool(timing & 1)
                d.io = d.elapsed = 0
                hl = d.symbols[f"uart_baud_{baud}"] + 2 * timing
                took = d.call("uart_set_divisor", hl=hl, bc=0xFFFF, de=0xABCD, iff1=iff, iff2=iff)
                self.assertEqual((took, d.io, self.uart.nextreg, self.uart.selected), (110, 3, 7, 0))
                self.assertEqual(self.uart.divisors, [divisor, 0x12345])
                self.assertEqual((d.m.iff1, d.m.iff2, d.m.de), (iff, iff, 0xABCD))

    def test_baud_changes_accept_an_irq_at_every_phase(self):
        for d in (self.d, Driver(TRY_PARTS, NextUart())):
            d.device.timing = 7
            d.call("uart_init")
            d.m.set_memory_block(0x0038, NEXTREG_IRQ)
            # CALL + RET exposes the boundary after the driver's own RET.
            d.symbols["caller"] = BUFFER
            d.FRAME = 512
            for name, ticks, offset in (("uart_set_baud", 163, 0), ("uart_set_divisor", 110, 14)):
                entry = d.symbols[name]
                d.m.set_memory_block(BUFFER, bytes((0xCD, entry & 255, entry >> 8, 0xC9)))
                for phase in range(1, ticks + 1):
                    d.elapsed = d.FRAME - 17 - phase
                    d.io = 0
                    d.device.nextreg = 0x11
                    d.device.divisors[0] = 0
                    took = d.call("caller", hl=d.symbols["uart_baud_115200"] + offset, iff1=True, iff2=True)
                    self.assertEqual((took, d.io, d.device.nextreg), (17 + ticks + 110 + 10, 5, 7), (name, phase))
                    self.assertEqual(d.device.divisors[0], 234, phase)
                    self.assertTrue(d.m.iff1 and d.m.iff2)

    def test_set_baud_splits_all_14_bit_encodings_across_a_page(self):
        d = self.d
        self.uart.timing = 0
        for divisor in range(1 << 14):
            d.m.memory[BUFFER - 1:BUFFER + 1] = divisor.to_bytes(2, "little")
            self.uart.divisors[0] = 0x1FFFF
            d.call("uart_set_baud", hl=BUFFER - 1)
            self.assertEqual(self.uart.divisors[0], divisor)

    def test_set_baud_survives_two_interrupts_switching_nextregs(self):
        # Two IRQs can restore 0x11 after the wrong data was read, fooling readback.
        for d in (self.d, Driver(TRY_PARTS, NextUart())):
            d.device.timing = 7
            d.m.set_memory_block(0x0038, NEXTREG_IRQ)
            d.FRAME = 122  # 110 T for interrupt entry and handler, 12 T between
            for first, accesses in (("uart_init", 8), ("uart_set_baud", 5)):
                for phase in range(1, d.FRAME + 1):
                    d.m.memory[d.symbols["uart_timing_cache"]] = 0
                    d.elapsed = d.FRAME - phase
                    for name, count in ((first, accesses), ("uart_set_baud", 3)):
                        d.io = 0
                        d.device.divisors[0] = 0
                        d.call(name, hl=d.symbols["uart_baud_115200"], de=0xFFFF, iff1=True, iff2=True)
                        self.assertGreaterEqual(d.io, count + 4, phase)  # two or more IRQs
                        self.assertEqual((d.device.divisors[0], d.m.de), (234, 14), phase)
                        self.assertTrue(d.m.iff1 and d.m.iff2)

    def test_set_baud_preserves_disabled_interrupts(self):
        self.uart.timing = 7
        self.d.m.iff1 = self.d.m.iff2 = False
        self.d.call("uart_set_baud", hl=self.d.symbols["uart_baud_9600"])
        self.assertEqual(self.uart.divisors[0], self.table(9600)[7])
        self.assertEqual((self.d.m.iff1, self.d.m.iff2), (False, False))
        Driver(PARTS, NoUart()).call("uart_init")  # bounded without NextRegs

    def test_read(self):
        d = self.d
        self.assertEqual(d.call("uart_read_raw", de=0x1234, hl=0x5678), 40)
        self.assertFalse(d.carry)
        self.assertEqual(d.call("uart_read"), 62)
        self.assertFalse(d.carry)
        self.uart.feed(b"\x00Q")
        self.assertEqual(d.call("uart_read_raw"), 74)
        self.assertEqual((d.carry, d.m.a), (True, 0))
        self.assertEqual(d.call("uart_read"), 96)
        self.assertEqual(
            (d.carry, d.m.a, d.m.de, d.m.hl), (True, ord("Q"), 0x1234, 0x5678)
        )

    def test_ready_does_not_consume(self):
        d = self.d
        self.uart.feed(b"Z")
        for _ in range(3):
            d.call("uart_ready")
            self.assertTrue(d.carry)
        d.call("uart_read")
        self.assertEqual((d.carry, d.m.a), (True, ord("Z")))
        d.call("uart_ready")
        self.assertFalse(d.carry)

    def test_overflow_stops_reception_until_flush(self):
        d = self.d
        self.uart.feed(bytes(600))  # 88 more than the FIFO holds
        d.call("uart_read")  # the read that sees the error reports no byte
        self.assertEqual((d.carry, self.errors()), (False, OVERFLOW))
        d.io = 0
        for routine in ("uart_read", "uart_ready"):
            d.call(routine)
            self.assertFalse(d.carry)
        d.call("uart_read_block", hl=BUFFER, b=8)
        self.assertEqual((d.carry, d.m.hl, d.m.d), (False, BUFFER, 8))
        self.assertEqual(d.io, 0, "a latched driver must not touch the ports")
        d.call("uart_read_raw")  # the raw read carries on
        self.assertTrue(d.carry)
        d.call("uart_flush", hl=0x4321)
        self.assertEqual((self.errors(), len(self.uart.fifo), d.m.hl), (0, 0, 0x4321))
        self.uart.feed(b"K")
        d.call("uart_read")
        self.assertEqual((d.carry, d.m.a), (True, ord("K")))

    def test_framing_error_is_latched_by_every_status_reader(self):
        for routine in ("uart_read", "uart_read_raw", "uart_ready", "uart_write"):
            with self.subTest(routine):
                uart = NextUart()
                d = Driver(PARTS, uart)
                uart.feed([None, 0x41])
                d.call(routine, a=0x55)
                self.assertEqual(self.errors(d), FRAMING)
                if routine == "uart_write":  # sending does not depend on RX
                    self.assertEqual((d.carry, uart.sent), (False, b"\x55"))
                else:
                    self.assertFalse(d.carry)
                self.assertEqual(uart.errors, [])

    def test_flush_takes_a_full_fifo_and_its_stragglers(self):
        d = self.d
        self.uart.feed(bytes(512))
        # Enough stragglers to outlast the drain: the FIFO looks empty between them.
        self.uart.feed(bytes(400), spacing=BYTE)
        d.call("uart_flush")
        self.assertFalse(self.uart.arrivals or self.uart.fifo)
        self.assertEqual(self.errors(), 0)
        Driver(PARTS, NoUart()).call("uart_flush")  # bounded on a floating bus

    def test_flush_reports_input_that_never_stops(self):
        d = self.d
        self.uart.feed(bytes(600))
        d.call("uart_read")
        self.assertEqual(self.errors(), OVERFLOW)
        self.uart.feed(bytes(5000), spacing=BYTE)  # more than UART_FLUSH_MAX
        d.call("uart_flush", hl=0x4321)
        self.assertTrue(d.carry, "it gave up")
        self.assertEqual((self.errors(), d.m.hl), (OVERFLOW, 0x4321))
        d.call("uart_read")
        self.assertFalse(d.carry)  # still refused
        d.call("uart_flush")  # the rest of the burst, then silence
        self.assertEqual((d.carry, self.errors()), (False, 0))
        self.assertFalse(self.uart.arrivals or self.uart.fifo)

    def test_flush_that_gives_up_refuses_reads(self):
        d = self.d
        # Only the first status read sees framing. Later clean bytes exhaust
        # the discard limit, and the failed flush must still report both bits.
        self.uart.feed([None])
        self.uart.feed(bytes(600))  # overflows, and no read has seen it
        self.uart.feed(bytes(5000), spacing=BYTE)
        self.assertEqual(self.errors(), 0)
        d.call("uart_flush")
        self.assertTrue(d.carry, "it gave up")
        self.assertEqual(self.errors(), FRAMING | OVERFLOW)
        d.call("uart_read")
        self.assertFalse(d.carry)  # not the tail of a burst it cut
        d.call("uart_flush")
        self.assertEqual((d.carry, self.errors()), (False, 0))

    def test_flush_that_ends_at_its_limit_does_not_give_up(self):
        d = self.d
        self.uart.feed(bytes(d.symbols["UART_FLUSH_MAX"]), spacing=BYTE)
        d.call("uart_flush")  # the limit, then silence
        self.assertEqual((d.carry, self.errors()), (False, 0))
        self.uart.feed(b"K")
        d.call("uart_read")
        self.assertEqual((d.carry, d.m.a), (True, ord("K")))

    def test_flush_requires_clean_samples_after_a_late_rx_error(self):
        for routine in ("uart_flush", "uart_flush_budget"):
            for error in (OVERFLOW, FRAMING, OVERFLOW | FRAMING):
                for ready in (False, True):
                    with self.subTest(routine=routine, error=error, ready=ready):
                        uart = FlushStatusUart(
                            lambda n: error | int(ready) if n == 2048 else 0)
                        d = Driver(PARTS, uart)
                        d.m.memory[d.symbols["uart_rx_errors"]] = OVERFLOW
                        d.m.memory[d.symbols["uart_tx_failed"]] = 2
                        d.m.iff1 = d.m.iff2 = ready
                        d.call(routine, de=4096, hl=0x4321, ix=0x1234, iy=0x5678)
                        self.assertEqual((d.carry, uart.samples, d.io),
                                         (False, 4096, 4096 + int(ready)))
                        self.assertEqual((d.byte("uart_rx_errors"),
                                          d.byte("uart_tx_failed")), (0, 2))
                        self.assertEqual((d.m.hl, d.m.ix, d.m.iy, d.m.sp,
                                          d.m.iff1, d.m.iff2),
                                         (0x4321, 0x1234, 0x5678, 0xFF02, ready, ready))
                        self.assertEqual((list(uart.fifo), uart.errors), ([], []))

    def test_flush_error_activity_is_bounded_and_keeps_diagnostics(self):
        for routine in ("uart_flush", "uart_flush_budget"):
            for error in (FRAMING, FRAMING | OVERFLOW):
                for ready in (False, True):
                    with self.subTest(routine=routine, error=error, ready=ready):
                        # A sample with both a new error and a byte counts only once.
                        uart = FlushStatusUart(
                            lambda n: error | (int(ready) if n % 2 else 0))
                        d = Driver(PARTS, uart)
                        d.call(routine, de=4097, hl=0x4321)
                        self.assertEqual((d.carry, uart.samples, d.io,
                                          self.errors(d), d.m.hl),
                                         (True, 4097, 4097 + 2049 * int(ready),
                                          FRAMING | OVERFLOW, 0x4321))
                        d.io = 0
                        d.call("uart_read")
                        self.assertEqual((d.carry, d.io), (False, 0))
                        uart.status_at = lambda n: 0
                        d.call(routine, de=2048)
                        self.assertEqual((d.carry, self.errors(d)), (False, 0))
                        self.assertEqual((list(uart.fifo), uart.errors), ([], []))

    def test_flush_zero_budget_counts_errors_and_allows_the_last_clean_sample(self):
        for last_error in (65536 - 2048, 65536):
            with self.subTest(last_error=last_error):
                uart = FlushStatusUart(
                    lambda n: FRAMING if n % 2048 == 0 and n <= last_error else 0)
                d = Driver(PARTS, uart)
                d.call("uart_flush_budget", de=0)
                self.assertEqual((uart.samples, d.io), (65536, 65536))
                self.assertEqual((d.carry, self.errors(d)),
                                 (False, 0) if last_error < 65536
                                 else (True, FRAMING | OVERFLOW))
                self.assertEqual(uart.errors, [])

    def test_flush_ignores_the_break_level(self):
        for routine in ("uart_flush", "uart_flush_budget"):
            with self.subTest(routine=routine):
                uart = FlushStatusUart(lambda n: 0x80)
                d = Driver(PARTS, uart)
                d.call(routine, de=2048)
                self.assertEqual((d.carry, uart.samples, self.errors(d)),
                                 (False, 2048, 0))
                self.assertEqual(uart.errors, [])

    def test_write(self):
        d = self.d
        for byte in b"AT\r\n":
            took = d.call("uart_write", a=byte, bc=0x1111, de=0x2222, hl=0x3333)
            self.assertEqual((d.carry, took), (False, 128))
            self.assertEqual(
                (d.m.a, d.m.bc, d.m.de, d.m.hl), (byte, 0x1111, 0x2222, 0x3333)
            )
        self.assertEqual(self.uart.sent, b"AT\r\n")

    def test_flush_budget_bounds_drip_that_restarts_each_quiet_window(self):
        class Drip(NextUart):
            samples = 0

            def inp(uart, port):
                if port == 0x133B:
                    uart.samples += 1
                    if uart.samples % 2047 == 0 and uart.samples <= 8 * 2047:
                        uart.feed(b"X")
                return super(Drip, uart).inp(port)

        for routine in ("uart_flush", "uart_flush_budget"):
            with self.subTest(routine=routine):
                uart = Drip()
                d = Driver(PARTS, uart)
                took = d.call(routine, de=4096, hl=0x4321, ix=0x1234, iy=0x5678)
                self.assertEqual((d.m.hl, d.m.ix, d.m.iy, d.m.iff1),
                                 (0x4321, 0x1234, 0x5678, False))
                if routine == "uart_flush":
                    self.assertEqual((d.carry, uart.samples), (False, 8 * 2047 + 2048))
                else:
                    self.assertLess(took, 500_000)
                    self.assertEqual((d.carry, uart.samples, d.byte("uart_rx_errors")),
                                     (True, 4096, OVERFLOW))
                    d.io = 0
                    d.call("uart_read")
                    self.assertEqual((d.carry, d.io), (False, 0))
                    uart.samples = 8 * 2047  # stop the source, then recover
                    d.call(routine, de=2048)
                    self.assertEqual((d.carry, d.byte("uart_rx_errors")), (False, 0))
                self.assertEqual(uart.errors, [])

    def test_flush_budget_boundaries_and_error_capture(self):
        for budget in (1, 2047, 2048, 2049, 4096):
            with self.subTest(budget=budget):
                uart = NextUart()
                d = Driver(PARTS, uart)
                uart.feed([None])
                d.io = 0
                d.call("uart_flush_budget", de=budget)
                self.assertEqual(d.io, min(budget, 2049))
                self.assertEqual((d.carry, d.byte("uart_rx_errors")),
                                 (True, FRAMING | OVERFLOW) if budget < 2049 else (False, 0))
                self.assertEqual(uart.errors, [])

        class Continuous(NextUart):
            def inp(uart, port):
                if port == 0x133B:
                    uart.feed(b"X")
                return super(Continuous, uart).inp(port)

        uart = Continuous()
        d = Driver(PARTS, uart)
        d.call("uart_flush_budget", de=0)
        self.assertEqual((d.carry, d.io, d.byte("uart_rx_errors")),
                         (True, 2 * 65536, OVERFLOW))
        self.assertEqual(uart.errors, [])

    def test_try_write_samples_once_and_distinguishes_busy_from_failure(self):
        for parts in (PARTS, TRY_PARTS):
            uart = NextUart()
            self.check_try_write(Driver(parts, uart), uart, parts[0])

    def check_try_write(self, d, uart, selection):
        for failed, full, sent, samples in ((0, False, True, 2), (0, True, False, 1),
                                            (1, False, False, 0), (2, False, False, 0)):
            with self.subTest(selection=selection, failed=failed, full=full):
                d.m.memory[d.symbols["uart_tx_failed"]] = failed
                uart.tx_stuck = full
                uart.feed([None])
                before = bytes(uart.sent)
                d.io = 0
                took = d.call("uart_try_write", a=0xA5, bc=0x1111, de=0x2222,
                              hl=0x3333, ix=0x1234, iy=0x5678)
                self.assertLess(took, 350)
                self.assertEqual((d.carry, d.io, d.byte("uart_tx_failed")),
                                 (not sent, samples, failed))
                self.assertEqual((d.m.a, d.m.bc, d.m.de, d.m.hl, d.m.ix, d.m.iy,
                                  d.m.sp, d.m.iff1),
                                 (0xA5, 0x1111, 0x2222, 0x3333, 0x1234, 0x5678,
                                  0xFF02, False))
                self.assertEqual(bytes(uart.sent), before + (b"\xA5" if sent else b""))
                if samples:
                    self.assertEqual(d.byte("uart_rx_errors"), FRAMING)

    def test_try_write_allows_rx_service_while_tx_stays_full(self):
        for parts, spacing in ((p, s) for p in (PARTS, TRY_PARTS) for s in (140, BYTE)):
            with self.subTest(selection=parts[0], spacing=spacing):
                uart = NextUart()
                d = Driver(parts, uart)
                uart.tx_stuck = True
                data = bytes((7 * i) & 255 for i in range(1024))
                uart.feed(data, spacing=spacing)
                end = BUFFER
                for _ in range(128):
                    d.call("uart_try_write", a=0x55)
                    self.assertTrue(d.carry)
                    d.call("uart_read_block", hl=end, b=32)
                    end = d.m.hl
                    if not (uart.arrivals or uart.fifo):
                        break
                self.assertEqual(bytes(d.m.memory[BUFFER:end]), data)
                self.assertEqual((d.byte("uart_tx_failed"), d.byte("uart_rx_errors"),
                                  uart.overflow), (0, 0, False))
                uart.tx_stuck = False
                d.call("uart_try_write", a=0x55)
                self.assertEqual((d.carry, bytes(uart.sent)), (False, b"\x55"))
                self.assertEqual(uart.errors, [])

    def test_write_waits_for_room(self):
        d = self.d
        # At 128 T-states per call, 160 writes fill the 64-byte FIFO
        # while the wire drains one byte every 304 T-states.
        data = bytes(range(160))
        for byte in data:
            d.call("uart_write", a=byte, bc=0x1111, de=0x2222, hl=0x3333)
            self.assertEqual(
                (d.carry, d.m.a, d.m.bc, d.m.de, d.m.hl),
                (False, byte, 0x1111, 0x2222, 0x3333),
            )
        self.assertGreater(self.uart.full_seen, 0, "the FIFO never filled")
        self.assertEqual(self.uart.sent, data)

    def test_bridgezx_can_extend_the_tx_wait(self):
        d = self.d
        wait = d.symbols["uart_write_full"]
        self.assertEqual(bytes(d.m.memory[wait:wait + 4]), b"\xd5\x11\x00\x10")
        d.m.memory[wait + 3] = 0x80
        self.uart.tx_stuck = True
        d.call("uart_write", a=0x55)
        self.assertEqual((d.carry, d.io, d.byte("uart_tx_failed")), (True, 32769, 1))

    def test_write_fails_closed(self):
        d = self.d
        self.uart.tx_stuck = True
        d.call("uart_write", a=0x55, bc=0x1111, de=0x2222, hl=0x3333)
        self.assertTrue(d.carry)
        self.assertEqual(
            (d.m.a, d.m.bc, d.m.de, d.m.hl), (0x55, 0x1111, 0x2222, 0x3333)
        )
        self.assertTrue(d.byte("uart_tx_failed"))
        self.uart.tx_stuck = False
        d.io = 0
        d.call("uart_write", a=0x56)
        self.assertTrue(d.carry)
        self.assertEqual(d.io, 0, "a latched driver must not touch the ports")
        d.call("uart_init")
        d.call("uart_write", a=0x57)
        self.assertEqual((d.carry, self.uart.sent), (False, b"\x57"))

    def test_read_block_single_byte_full_or_idle(self):
        for room, ticks, reads in ((1, 110, 2), (2, 5404, 98)):
            with self.subTest(room=room):
                self.uart.feed(b"Q")
                self.d.io = 0
                took = self.d.call("uart_read_block", hl=BUFFER, b=room, f=1)
                self.assertEqual((took, self.d.io, self.d.carry, self.d.m.d),
                                 (ticks, reads, room == 1, room - 1))
                self.assertEqual((self.d.m.hl, self.d.m.memory[BUFFER]), (BUFFER + 1, ord("Q")))

    def test_read_block(self):
        d = self.d
        data = bytes((5 * i + 1) & 0xFF for i in range(300))

        took = d.call("uart_read_block", hl=BUFFER, b=32)  # nothing waiting
        self.assertEqual((d.carry, d.m.hl, d.m.d), (False, BUFFER, 32))
        self.assertLess(took, 120)

        self.uart.feed(data[:20], spacing=BYTE)  # arrives while the block runs
        d.call("uart_read_block", hl=BUFFER, b=32)
        self.assertEqual((d.carry, d.m.hl, d.m.d), (False, BUFFER + 20, 12))
        self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 20]), data[:20])

        self.uart.feed(data)  # already in the FIFO; B=0 means 256
        took = d.call("uart_read_block", hl=BUFFER, b=0)
        self.assertEqual((d.carry, d.m.hl, d.m.d), (True, BUFFER + 256, 0))
        self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 256]), data[:256])
        self.assertEqual(took, 61 * 256 + 64)
        d.call("uart_read_block", hl=BUFFER, b=64)
        self.assertEqual((d.carry, d.m.hl), (False, BUFFER + 44))
        self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 44]), data[256:])

    def test_read_block_restarts_idle_window_and_checks_errors(self):
        # After the first byte, each following byte arrives on the 96th poll.
        for last_poll, final_status in ((289, 0), (194, 1 | FRAMING), (289, 1 | FRAMING)):
            with self.subTest(last_poll=last_poll, final_status=final_status):
                def status(sample):
                    if sample in (1, 97, 193):
                        return 1
                    return final_status if sample == last_poll else 0

                uart = FlushStatusUart(status)
                d = Driver(PARTS, uart)
                d.m.memory[BUFFER + 3] = 0xA5
                d.call("uart_read_block", hl=BUFFER, b=4)
                self.assertEqual((d.carry, d.m.hl, d.m.d, uart.samples),
                                 (False, BUFFER + 3, 1, last_poll))
                self.assertEqual(bytes(d.m.memory[BUFFER:BUFFER + 4]), b"XXX\xa5")
                self.assertEqual((self.errors(d), len(uart.fifo), uart.errors),
                                 (final_status & FRAMING, final_status & 1, []))

    def test_read_block_now_returns_on_the_first_empty_sample(self):
        d = self.d
        self.assertEqual(d.call("uart_read_block_now", hl=BUFFER, b=0), 86)
        self.assertEqual((d.carry, d.m.hl, d.m.d, d.io), (False, BUFFER, 0, 1))

        self.uart.feed(b"AB", spacing=BYTE)
        d.io = 0
        self.assertEqual(d.call("uart_read_block_now", hl=BUFFER, b=2), 150)
        self.assertEqual((d.carry, d.m.hl, d.m.d, d.io), (False, BUFFER + 1, 1, 3))
        d.elapsed += BYTE  # the second byte arrives between calls
        d.call("uart_read_block_now", hl=d.m.hl, b=d.m.d)
        self.assertEqual((d.carry, d.m.hl, d.m.d), (True, BUFFER + 2, 0))
        self.assertEqual(bytes(d.m.memory[BUFFER:BUFFER + 2]), b"AB")

    def test_read_block_now_respects_capacity(self):
        d = self.d
        data = bytes(range(256)) + b"Z"
        self.uart.feed(data)
        d.m.memory[BUFFER + 256] = 0xA5
        d.m.iff1 = d.m.iff2 = True
        self.assertEqual(d.call("uart_read_block_now", hl=BUFFER, b=0, e=0x5A), 16434)
        self.assertEqual((d.carry, d.m.hl, d.m.d, d.m.e), (True, BUFFER + 256, 0, 0x5A))
        self.assertEqual(bytes(d.m.memory[BUFFER:BUFFER + 257]), data[:256] + bytes([0xA5]))
        self.assertEqual((d.io, d.m.iff1, d.m.iff2), (512, True, True))
        d.call("uart_read")
        self.assertEqual((d.carry, d.m.a), (True, ord("Z")))

    def test_read_block_now_latches_errors_before_consuming(self):
        for error in (OVERFLOW, FRAMING, OVERFLOW | FRAMING):
            for ready in (0, 1):
                with self.subTest(error=error, ready=ready):
                    uart = FlushStatusUart(lambda sample: 1 if sample == 1 else error | ready)
                    d = Driver(PARTS, uart)
                    d.m.iff1 = d.m.iff2 = False
                    d.m.memory[BUFFER + 1] = 0xA5
                    d.call("uart_read_block_now", hl=BUFFER, b=2)
                    self.assertEqual((d.carry, d.m.hl, d.m.d), (False, BUFFER + 1, 1))
                    self.assertEqual(bytes(d.m.memory[BUFFER:BUFFER + 2]), bytes([ord("X"), 0xA5]))
                    self.assertEqual((self.errors(d), len(uart.fifo), d.io), (error, ready, 3))
                    d.call("uart_read_block_now", hl=d.m.hl, b=d.m.d)
                    self.assertEqual((d.carry, d.m.hl, d.m.d, d.io), (False, BUFFER + 1, 1, 3))
                    self.assertEqual((d.m.iff1, d.m.iff2, uart.errors), (False, False, []))

    def test_read_block_stops_at_an_error(self):
        d = self.d
        self.uart.feed(b"abcde")
        self.uart.feed([None, 0x7A], spacing=4 * BYTE)  # after the five are stored
        d.call("uart_read_block", hl=BUFFER, b=32)
        self.assertEqual((d.carry, d.m.hl, self.errors()), (False, BUFFER + 5, FRAMING))
        self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 5]), b"abcde")

    def test_esp_reset(self):
        d = self.d
        d.m.iff1 = d.m.iff2 = True
        d.call("uart_esp_reset")
        (start, hold), (end, release) = self.uart.reset
        self.assertEqual((hold, release, d.frames), (0x80, 0x00, 25))
        # Called as a frame begins: the hold lasts 25 frames, give or take the
        # few T-states of the routine itself.
        self.assertLess(abs(end - start - 25 * Driver.FRAME), 100)
        self.assertTrue(d.m.iff1)

    def test_reset_control_preserves_interrupt_state_without_waiting(self):
        for enabled in (False, True):
            uart = NextUart()
            d = Driver(("next_core.inc", "next_reset.inc", "next_vars.inc"), uart)
            d.m.iff1 = d.m.iff2 = enabled
            for routine, value in (("uart_esp_reset_assert", 0x80),
                                   ("uart_esp_reset_release", 0)):
                self.assertLess(d.call(routine, iy=0x1234, hl=0x5678), 200)
                self.assertEqual((uart.reset[-1][1], d.m.iff1, d.m.iff2),
                                 (value, enabled, enabled))
                self.assertEqual((d.m.iy, d.m.hl, d.frames), (0x1234, 0x5678, 0))
            self.assertEqual(uart.errors, [])

    def test_send_helpers(self):
        d = self.d
        d.m.set_memory_block(0xC100, b"AT+GMR\r\n\0")
        d.call("uart_write_string", hl=0xC100)
        self.assertEqual((d.carry, self.uart.sent), (False, b"AT+GMR\r\n"))

    def test_block_send_holds_input_back(self):
        # Both FIFOs start empty. A byte can overflow RX between the last
        # OUT and RET, or even between RET and the next reader's first IN.
        for routine, byte, length, lost_at_ret, lost_at_read in (
            ("uart_write_block", BYTE, 574, False, False),
            ("uart_write_block", BYTE, 575, False, True),
            ("uart_write_block", BYTE, 576, True, True),
            ("uart_write_block", 140, 391, False, False),
            ("uart_write_block", 140, 392, True, True),
            ("uart_write_block_fast", 140, 573, False, False),
            ("uart_write_block_fast", 140, 574, False, False),  # 3 T before overflow
            ("uart_write_block_fast", 140, 575, True, True),
        ):
            with self.subTest(routine=routine, byte=byte, length=length):
                uart = NextUart()
                uart.byte = byte
                d = Driver(PARTS, uart)
                uart.feed(bytes(range(256)) * 4, spacing=byte)
                d.call(routine, hl=BUFFER, bc=length)
                self.assertEqual((d.carry, len(uart.sent)), (False, length))
                uart._advance()  # settle hardware events through RET, without reading status
                self.assertEqual(
                    uart.overflow or self.errors(d) == OVERFLOW, lost_at_ret
                )
                d.elapsed += 17  # CALL uart_read_block_now
                d.call("uart_read_block_now", hl=BUFFER, b=32)
                self.assertEqual(self.errors(d), OVERFLOW if lost_at_read else 0)
                count = 0 if lost_at_read else 32
                self.assertEqual(d.m.hl, BUFFER + count)
                self.assertEqual(
                    bytes(d.m.memory[BUFFER : d.m.hl]), bytes(range(count))
                )
                self.assertEqual(uart.errors, [])

    def test_pending_rx_during_a_512_byte_send(self):
        uart = NextUart()
        d = Driver(PARTS, uart)
        uart.feed(bytes(128))
        uart.feed(bytes(1024), spacing=BYTE)
        d.call("uart_write_block", hl=BUFFER, bc=512)
        uart._advance()
        self.assertTrue(uart.overflow or d.byte("uart_rx_errors") & OVERFLOW)
        self.assertEqual(uart.errors, [])

    def test_fast_duplex_with_pending_input(self):
        # 2 Mbaud at 28 MHz, 480 bytes already pending. Compare the same
        # first burst with and without RX service, then stream both ways.
        tx = bytes(range(256)) * 128
        rx = bytes((i * 31 + 7) & 255 for i in range(len(tx) + 480))
        for drain_first in (False, True):
            with self.subTest(drain_first=drain_first):
                uart = NextUart()
                uart.byte = 140
                d = Driver(PARTS, uart)
                uart.feed(rx[:480])
                uart.feed(rx[480:], spacing=uart.byte)
                got = bytearray()
                for pos in range(0, len(tx), 128):
                    if drain_first:
                        d.elapsed += 17
                        d.call("uart_read_block_now", hl=BUFFER, b=128)
                        got.extend(d.m.memory[BUFFER : d.m.hl])
                    d.m.set_memory_block(BUFFER, tx[pos : pos + 128])
                    d.elapsed += 17
                    d.call("uart_write_block_fast", hl=BUFFER, bc=128)
                    self.assertFalse(d.carry)
                    d.elapsed += 100  # caller work per pair of blocks
                    uart._advance()
                    if not drain_first:
                        self.assertTrue(uart.overflow or self.errors(d) == OVERFLOW)
                        break
                    self.assertEqual((uart.overflow, self.errors(d)), (False, 0))
                if drain_first:
                    for _ in range(4):  # drain the remaining FIFO
                        d.call("uart_read_block_now", hl=BUFFER, b=128)
                        got.extend(d.m.memory[BUFFER : d.m.hl])
                    self.assertEqual((bytes(got), bytes(uart.sent)), (rx, tx))
                    self.assertEqual((self.errors(d), uart.overflow), (0, False))
                self.assertEqual(uart.errors, [])

    def test_servicing_rx_between_sends_preserves_pending_input(self):
        # 115200 at 3.5/28 MHz, 9600 at 3.5 MHz, and 2 Mbaud at 28 MHz.
        # The latter needs block RX (61 T/byte); the per-byte guarded read
        # plus consumer bookkeeping cannot sustain a 140 T/byte input stream.
        for byte in (304, 2431, 3646, 140):
            for pending in (128, 480):
                with self.subTest(byte=byte, pending=pending):
                    uart = NextUart()
                    uart.byte = byte
                    d = Driver(("next_core.inc", "next_read_block.inc",
                                Path(__file__).with_name("next_duplex.inc"),
                                "next_vars.inc"), uart)
                    initial = bytes((7 * i) & 255 for i in range(pending))
                    arriving = bytes((5 * i + 3) & 255 for i in range(1024))
                    tx = bytes((3 * i + 1) & 255 for i in range(512))
                    d.m.set_memory_block(BUFFER, tx)
                    uart.feed(initial)
                    uart.feed(arriving, spacing=byte)
                    d.call("duplex_send", hl=BUFFER, bc=512, de=0xC800)
                    self.assertEqual((d.carry, bytes(uart.sent)), (False, tx))
                    end = d.m.de
                    for _ in range(64):  # finish the bounded incoming test burst
                        d.call("uart_read_block", hl=end, b=32)
                        end = d.m.hl
                        if not (uart.arrivals or uart.fifo):
                            break
                    self.assertEqual(bytes(d.m.memory[0xC800:end]), initial + arriving)
                    self.assertEqual((d.byte("uart_rx_errors"), uart.overflow), (0, False))
                    self.assertEqual(uart.errors, [])

    def block_send(self, routine, length, setup=None):
        """Send `length` bytes from BUFFER with `routine` on a fresh UART."""
        uart = NextUart()
        d = Driver(PARTS, uart)
        data = bytes((7 * i + 3) & 0xFF for i in range(length))
        d.m.set_memory_block(BUFFER, data)
        if setup:
            setup(uart, d)
        d.io = 0
        took = d.call(routine, hl=BUFFER, bc=length)
        self.assertEqual(uart.errors, [])
        result = (
            d.carry, d.m.hl - BUFFER, d.m.bc, bytes(uart.sent),
            d.byte("uart_tx_failed"), self.errors(d), d.io == 0,
        )  # fmt: skip
        return result, took, uart

    def test_write_block_fast_matches_send_inc(self):
        def framing(uart, d):  # a receive error halfway through
            uart.feed([None], spacing=0)
            uart.arrivals[0] = (150 * BYTE, None)

        def stick(uart, d):  # the transmitter dies after 100 bytes
            uart.stick_at = 100

        def latched(uart, d):  # an earlier write had failed
            d.m.memory[d.symbols["uart_tx_failed"]] = 1

        for name, length, setup in (
            ("empty", 0, None),
            ("empty, failure latched", 0, latched),
            ("waits for room", 300, None),
            ("receive error", 300, framing),
            ("transmitter dies", 300, stick),
            ("failure latched", 300, latched),
        ):
            with self.subTest(name):
                slow, _, uart = self.block_send("uart_write_block", length, setup)
                fast, _, _ = self.block_send("uart_write_block_fast", length, setup)
                self.assertEqual(fast, slow)
                if name == "waits for room":
                    self.assertGreater(uart.full_seen, 0)
                    self.assertEqual(slow[:4], (False, 300, 0, slow[3]))
                if name == "receive error":
                    self.assertEqual(slow[5], FRAMING)
                if name == "transmitter dies":
                    self.assertEqual(slow[:3], (True, 100, 200))
                if name == "failure latched":
                    self.assertEqual(slow[:4] + slow[6:], (True, 0, 300, b"", True))

    def test_write_block_fast_zero_length_with_latched_failure(self):
        d = self.d
        for failure in (1, 2, 0xFF):
            d.m.memory[d.symbols["uart_tx_failed"]] = failure
            took = d.call("uart_write_block_fast", hl=BUFFER, bc=0, f=1)
            self.assertEqual((took, d.carry, d.m.bc, d.m.hl, d.io), (48, False, 0, BUFFER, 0))
            d.call("uart_write_block_fast", hl=BUFFER, bc=256)
            self.assertEqual((d.carry, d.m.bc, d.m.hl, d.io), (True, 256, BUFFER, 0))
            self.assertEqual(d.byte("uart_tx_failed"), failure)

    def test_write_block_fast_latches_rx_errors_on_each_ready_path(self):
        # Exercise both halves of a pair and the first byte after a span.
        for length in (1, 2, 3, 257):
            with self.subTest(length=length):
                uart = FlushStatusUart(lambda n: FRAMING if n == length else 0)
                uart.byte = 50
                d = Driver(PARTS, uart)
                d.m.memory[d.symbols["uart_rx_errors"]] = OVERFLOW
                data = bytes(i & 0xFF for i in range(length))
                d.m.set_memory_block(BUFFER, data)
                d.call("uart_write_block_fast", hl=BUFFER, bc=length)
                self.assertEqual((d.carry, d.m.hl, d.m.bc), (False, BUFFER + length, 0))
                self.assertEqual((uart.sent, uart.samples, uart.errors), (data, length, []))
                self.assertEqual(self.errors(d), FRAMING | OVERFLOW)

    def test_write_block_fast_latches_errors_while_full(self):
        for errors in (OVERFLOW, FRAMING, OVERFLOW | FRAMING):
            with self.subTest(errors=errors):
                uart = FlushStatusUart(lambda n: errors if n == 1 else 0)
                uart.tx_done.extend([150] * 64)
                d = Driver(PARTS, uart)
                d.m.memory[BUFFER] = 0xA5
                d.call("uart_write_block_fast", hl=BUFFER, bc=1)
                self.assertEqual((self.errors(d), uart.full_seen, uart.samples), (errors, 1, 2))
                self.assertEqual((d.carry, d.m.bc, d.m.hl, uart.sent, uart.errors),
                                 (False, 0, BUFFER + 1, b"\xa5", []))

    def test_write_block_fast_reports_remaining_across_chunk_boundary(self):
        length = 513
        data = bytes((7 * i + 3) & 0xFF for i in range(length))
        for accepted in (1, 2, 255, 256, 257, 258, 512):
            with self.subTest(accepted=accepted):
                def stall(uart, d):
                    uart.stick_at = accepted

                result, _, _ = self.block_send("uart_write_block_fast", length, stall)
                self.assertEqual(result, (True, accepted, length - accepted,
                                          data[:accepted], 1, 0, False))

    def test_write_block_fast_initial_stall_preserves_full_length(self):
        # E=0 represents 256. Even 0xFFFF must round-trip on CF.
        uart = NextUart()
        uart.tx_stuck = True
        d = Driver(PARTS, uart)
        for length in (1, 255, 256, 257, 512, 0xFF00, 0xFF01, 0xFFFF):
            with self.subTest(length=length):
                d.m.memory[d.symbols["uart_tx_failed"]] = 0
                d.call("uart_write_block_fast", hl=BUFFER, bc=length)
                self.assertEqual((d.carry, d.m.hl, d.m.bc, d.byte("uart_tx_failed")),
                                 (True, BUFFER, length, 1))
        self.assertEqual((uart.sent, uart.errors), (b"", []))

    def test_write_block_fast_maximum_length_without_stack_writes(self):
        # The source spans the code and stack. A ready TX must leave both untouched.
        d = self.d
        self.uart.byte = 50
        d.m.memory[STACK-8:STACK+2] = b"abcdefgh\0\0"
        expected = bytes(d.m.memory[:0xFFFF])
        took = d.call("uart_write_block_fast", hl=0, bc=0xFFFF, ix=0x1234, iy=0x5678)
        self.assertEqual((d.carry, d.m.hl, d.m.bc, d.m.sp), (False, 0xFFFF, 0, STACK + 2))
        self.assertEqual((d.m.ix, d.m.iy), (0x1234, 0x5678))
        self.assertEqual(bytes(self.uart.sent), expected)
        self.assertEqual(bytes(d.m.memory[:0xFFFF]), expected)
        self.assertLessEqual(took, 3844348)  # a9d86f0, ready TX

    def test_write_block_fast_cost(self):
        def fast_line(uart, d):  # the FIFO never fills: the loop alone
            uart.byte = 50

        _, slow, _ = self.block_send("uart_write_block", 1024, fast_line)
        self.assertEqual(slow // 1024, 183)
        # Exercise both exits of the pair loop and the first span of each length.
        for length, expected in ((0, 47), (1, 144), (2, 199), (3, 261), (64, 3826),
                                 (255, 15003), (256, 15058), (257, 15161),
                                 (512, 30075), (1024, 60109)):
            with self.subTest(length=length):
                result, fast, _ = self.block_send("uart_write_block_fast", length, fast_line)
                self.assertEqual(result[:3], (False, length, 0))
                self.assertEqual(fast, expected)

        def at_two_mbaud(uart, d):
            uart.byte = 140

        result, fast, uart = self.block_send("uart_write_block_fast", 1024, at_two_mbaud)
        self.assertEqual(result[:3], (False, 1024, 0))
        self.assertGreater(uart.full_seen, 0)
        self.assertLessEqual(fast, 134628)  # a9d86f0 including waits

    def test_read_near_full_drains_cleanly_without_dma_or_iff_change(self):
        class PortGuardUart(NextUart):
            def __init__(self):
                super().__init__()
                self.outs = []

            def out(self, port, value):
                self.outs.append((port, value))
                super().out(port, value)

        payload = bytes((i * 11 + 5) & 0xFF for i in range(400))
        for queued, room, n in ((384, 0, 256), (400, 0, 256), (384, 1, 1), (400, 100, 100)):
            for iff in (False, True):
                with self.subTest(queued=queued, room=room, iff=iff):
                    uart = PortGuardUart()
                    d = Driver(PARTS, uart)
                    uart.feed(payload[:queued])
                    d.m.memory[BUFFER + n] = 0xA5
                    d.m.memory[STACK - 16 : STACK] = bytes([0xA5]) * 16
                    d.m.iff1 = d.m.iff2 = iff
                    d.io = 0
                    took = d.call("uart_read_near_full", hl=BUFFER, b=room, e=0x5A,
                                  ix=0x1234, iy=0x5678)
                    self.assertEqual(
                        (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
                         d.m.e, d.m.ix, d.m.iy, d.m.sp, d.m.iff1, d.m.iff2),
                        (True, True, 0, BUFFER + n, 0,
                         0x5A, 0x1234, 0x5678, STACK + 2, iff, iff),
                    )
                    self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + n]), payload[:n])
                    self.assertEqual(d.m.memory[BUFFER + n], 0xA5)
                    self.assertEqual(bytes(d.m.memory[STACK - 16 : STACK]), bytes([0xA5]) * 16)
                    self.assertEqual(bytes(b for b, _ in uart.fifo), payload[n:queued])
                    self.assertEqual((self.errors(d), d.io, took, uart.outs, uart.errors),
                                     (0, n + 2, 34 * n + 117, [], []))

    def test_read_near_full_refuses_cleanly_below_threshold(self):
        class PortGuardUart(NextUart):
            def __init__(self):
                super().__init__()
                self.outs = []

            def out(self, port, value):
                self.outs.append((port, value))
                super().out(port, value)

        for queued in (0, 1, 383):
            payload = bytes((i * 7 + 3) & 0xFF for i in range(queued))
            for room in (0, 64):
                for iff in (False, True):
                    with self.subTest(queued=queued, room=room, iff=iff):
                        uart = PortGuardUart()
                        d = Driver(PARTS, uart)
                        uart.feed(payload)
                        d.m.memory[BUFFER] = 0xA5
                        d.m.iff1 = d.m.iff2 = iff
                        d.io = 0
                        took = d.call("uart_read_near_full", hl=BUFFER, b=room, e=0x5A,
                                      ix=0x1234, iy=0x5678)
                        self.assertEqual(
                            (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
                             d.m.e, d.m.ix, d.m.iy, d.m.sp, d.m.iff1, d.m.iff2),
                            (False, True, 0, BUFFER, room,
                             0x5A, 0x1234, 0x5678, STACK + 2, iff, iff),
                        )
                        self.assertEqual(d.m.memory[BUFFER], 0xA5)
                        self.assertEqual(bytes(b for b, _ in uart.fifo), payload)
                        self.assertEqual((self.errors(d), d.io, took, uart.outs, uart.errors),
                                         (0, 1, 66, [], []))

    def test_read_near_full_aborts_immediately_when_error_already_latched(self):
        for err in (OVERFLOW, FRAMING, OVERFLOW | FRAMING):
            for room in (0, 64):
                with self.subTest(err=err, room=room):
                    uart = self.uart
                    d = self.d
                    uart.fifo.clear()
                    uart.arrivals.clear()
                    uart.feed(bytes(400))
                    uart._advance()
                    d.m.memory[d.symbols["uart_rx_errors"]] = err
                    d.m.memory[BUFFER] = 0xA5
                    d.m.iff1 = d.m.iff2 = True
                    d.io = 0
                    took = d.call("uart_read_near_full", hl=BUFFER, b=room, e=0x5A,
                                  ix=0x1234, iy=0x5678)
                    self.assertEqual(
                        (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
                         d.m.e, d.m.ix, d.m.iy, d.m.iff1, d.m.iff2),
                        (False, False, err, BUFFER, room,
                         0x5A, 0x1234, 0x5678, True, True),
                    )
                    self.assertEqual((d.m.memory[BUFFER], len(uart.fifo), self.errors(d),
                                      d.io, took, uart.errors),
                                     (0xA5, 400, err, 0, 32, []))

    def test_read_near_full_classifies_all_status_bit_combinations(self):
        uart, d = self.uart, self.d
        orig_inp = NextUart.inp
        for status in range(256):
            with self.subTest(status=status):
                uart.fifo.clear()
                uart.arrivals.clear()
                uart.overflow = uart.framing = False
                d.m.memory[d.symbols["uart_rx_errors"]] = 0
                d.m.memory[BUFFER] = 0xA5
                d.io = 0
                reads = [0]

                def sweep_inp(port, s=status, count=reads):
                    if port == 0x133B:
                        count[0] += 1
                        return s if count[0] == 1 else 0x00
                    return orig_inp(uart, port)

                uart.inp = sweep_inp
                if (status & (OVERFLOW | FRAMING | 0x08)) == 0x08:
                    uart.feed(bytes(range(16)))
                    uart._advance()
                    took = d.call("uart_read_near_full", hl=BUFFER, b=16)
                    self.assertEqual(
                        (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
                         self.errors(d), d.io, took, len(uart.fifo)),
                        (True, True, 0, BUFFER + 16, 0,
                         0, 18, 34 * 16 + 117, 0),
                    )
                    self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 16]), bytes(range(16)))
                elif status & (OVERFLOW | FRAMING):
                    err = status & (OVERFLOW | FRAMING)
                    took = d.call("uart_read_near_full", hl=BUFFER, b=16)
                    self.assertEqual(
                        (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
                         self.errors(d), d.io, took, d.m.memory[BUFFER]),
                        (False, False, err, BUFFER, 16, err, 1, 179, 0xA5),
                    )
                else:
                    took = d.call("uart_read_near_full", hl=BUFFER, b=16)
                    self.assertEqual(
                        (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
                         self.errors(d), d.io, took, d.m.memory[BUFFER]),
                        (False, True, 0, BUFFER, 16, 0, 1, 66, 0xA5),
                    )
                self.assertEqual(uart.errors, [])

    def test_read_near_full_detects_mid_burst_errors_on_final_resample(self):
        payload = bytes((i * 13 + 7) & 0xFF for i in range(400))
        for trigger in (1, 128, 256):
            for err in (OVERFLOW, FRAMING, OVERFLOW | FRAMING):
                with self.subTest(trigger=trigger, err=err):
                    class MidBurstErrorUart(NextUart):
                        def __init__(self):
                            super().__init__()
                            self.rx_reads = 0

                        def inp(self, port):
                            val = super().inp(port)
                            if port == 0x143B:
                                self.rx_reads += 1
                                if self.rx_reads == trigger:
                                    if err & OVERFLOW:
                                        self.overflow = True
                                    if err & FRAMING:
                                        self.framing = True
                            return val

                    uart = MidBurstErrorUart()
                    d = Driver(PARTS, uart)
                    uart.feed(payload)
                    d.io = 0
                    took = d.call("uart_read_near_full", hl=BUFFER, b=0)
                    self.assertEqual(
                        (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
                         self.errors(d), d.io, took),
                        (False, False, err, BUFFER + 256, 0,
                         err, 258, 34 * 256 + 186),
                    )
                    self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 256]), payload[:256])
                    self.assertFalse(uart.overflow or uart.framing)
                    d.io = 0
                    d.call("uart_read_near_full", hl=BUFFER, b=0)
                    self.assertEqual((d.carry, bool(d.m.f & 0x40), d.io), (False, False, 0))
                    d.call("uart_read")
                    self.assertEqual((d.carry, d.io), (False, 0))
                    self.assertEqual(uart.errors, [])

        # Real arrival-driven overflow mid-burst (512 B queued, +1 arrival after entry poll).
        uart = NextUart()
        d = Driver(PARTS, uart)
        full_fifo = bytes(i & 0xFF for i in range(512))
        uart.feed(full_fifo)
        d.elapsed = 0
        uart.arrivals.append((60, 0xEE))  # arrives after entry IN (T=48), before first INI (T=78)
        d.io = 0
        took = d.call("uart_read_near_full", hl=BUFFER, b=0)
        self.assertEqual(
            (d.carry, bool(d.m.f & 0x40), d.m.a, d.m.hl, d.m.d,
             self.errors(d), d.io, took),
            (False, False, OVERFLOW, BUFFER + 256, 0, OVERFLOW, 258, 34 * 256 + 186),
        )
        self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 256]), full_fifo[:256])
        self.assertEqual(uart.errors, [])


if __name__ == "__main__":
    unittest.main()

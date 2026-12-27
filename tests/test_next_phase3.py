"""Tests for Phase 3 ZX Spectrum Next leaves: zxnDMA bursts and Hardware IM2 ring ISR."""

import re
import tempfile
import unittest
from pathlib import Path

from harness import ORG, ROOT, STACK, Driver, assemble, sjasmplus, source, z80asm
from test_modularity import CORE, STATE
from test_next import BUFFER, FRAMING, NextUart

BSS = 0xD000
RING = 0xC800
RING_PAGE = RING >> 8


class ZxnDmaNextUart(NextUart):
    """NextUart extended with zxnDMA (port 0x6B) WR0..WR6 command decoding."""

    def __init__(self, memory=None):
        super().__init__()
        self.memory = memory
        self.dma_transfers = []
        self.dma_writes = []  # (port, value) of every write to the zxnDMA port
        self._dma_reset()

    def _dma_reset(self):
        self._dma_expect = []
        self._dma_wr0 = None
        self._dma_wr1 = None
        self._dma_wr2 = None
        self._dma_wr4 = None
        self._dma_wr5 = None
        self._dma_port_a = 0
        self._dma_port_b = 0
        self._dma_len = 0
        self._dma_loaded = False

    def _dma_write(self, value):
        if self._dma_expect:
            field = self._dma_expect.pop(0)
            if field == "a_lo":
                self._dma_port_a = (self._dma_port_a & 0xFF00) | value
            elif field == "a_hi":
                self._dma_port_a = (self._dma_port_a & 0x00FF) | (value << 8)
            elif field == "len_lo":
                self._dma_len = (self._dma_len & 0xFF00) | value
            elif field == "len_hi":
                self._dma_len = (self._dma_len & 0x00FF) | (value << 8)
            elif field == "b_lo":
                self._dma_port_b = (self._dma_port_b & 0xFF00) | value
            elif field == "b_hi":
                self._dma_port_b = (self._dma_port_b & 0x00FF) | (value << 8)
            return

        if value == 0xC3:
            self._dma_reset()
        elif value == 0x7D:
            self._dma_wr0 = value
            self._dma_loaded = False
            self._dma_expect = ["a_lo", "a_hi", "len_lo", "len_hi"]
        elif (value & 0xC7) == 0x04:
            self._dma_wr1 = value
        elif (value & 0xC7) == 0x00:
            self._dma_wr2 = value
        elif value == 0xAD:
            self._dma_wr4 = value
            self._dma_expect = ["b_lo", "b_hi"]
        elif value == 0x82:
            self._dma_wr5 = value
        elif value == 0xCF:
            if None in (self._dma_wr0, self._dma_wr1, self._dma_wr2, self._dma_wr4, self._dma_wr5):
                self.errors.append("DMA LOAD before WR0..WR5 setup")
            else:
                self._dma_loaded = True
        elif value == 0x87:
            self._dma_exec()
        else:
            self.errors.append(f"unexpected zxnDMA command {value:#04x}")

    def _dma_exec(self):
        if not self._dma_loaded:
            self.errors.append("DMA ENABLE before LOAD")
            return
        if self._dma_len == 0:
            self.errors.append("DMA ENABLE with length 0 (would transfer 65536 bytes)")
            return
        if self.memory is None:
            self.errors.append("DMA memory buffer not attached")
            return
        a_io = bool(self._dma_wr1 & 0x08)
        b_io = bool(self._dma_wr2 & 0x08)
        a_mode = (self._dma_wr1 >> 4) & 3
        b_mode = (self._dma_wr2 >> 4) & 3
        pa, pb = self._dma_port_a, self._dma_port_b
        if a_io and a_mode == 2 and not b_io and b_mode == 1:
            for i in range(self._dma_len):
                self.memory[(pb + i) & 0xFFFF] = self.inp(pa)
            self.dma_transfers.append(("rx", pa, pb, self._dma_len))
        elif not a_io and a_mode == 1 and b_io and b_mode == 2:
            for i in range(self._dma_len):
                self.out(pb, self.memory[(pa + i) & 0xFFFF])
            self.dma_transfers.append(("tx", pa, pb, self._dma_len))
        else:
            self.errors.append(
                f"unsupported DMA mode WR1={self._dma_wr1:#04x} WR2={self._dma_wr2:#04x}"
            )
        self._dma_loaded = False

    def out(self, port, value):
        if (port & 0xFF) == 0x6B:
            self.dma_writes.append((port, value))
            self._advance()
            self._dma_write(value)
            return
        super().out(port, value)


class NextIm2Uart(NextUart):
    """NextUart extended with NextReg 0xC6 (INT EN 2) and 0xCA (INT STAT 2)."""

    def __init__(self, int_en_2=0x54):
        super().__init__()
        self.int_en_2 = int_en_2
        self.int_stat_2 = 0x00
        self.stat2_acks = []

    def inp(self, port):
        if port == 0x253B and self.nextreg == 0xC6:
            return self.int_en_2
        if port == 0x253B and self.nextreg == 0xCA:
            return self.int_stat_2
        return super().inp(port)

    def out(self, port, value):
        if port == 0x253B and self.nextreg == 0xC6:
            self.int_en_2 = value & 0xFF
            return
        if port == 0x253B and self.nextreg == 0xCA:
            self.stat2_acks.append(value & 0xFF)
            self.int_stat_2 &= ~(value & 0xFF)
            return
        super().out(port, value)


class NextPhase3(unittest.TestCase):
    def test_assembly_parity_sizes_and_separate_object_link(self):
        cases = (
            ("next_dma_block", ("next_core.inc", "next_dma_block.inc"), ("next_vars.inc",),
             ("uart_init", "uart_dma_read_block"), CORE["next"] + 88),
            ("next_im2_ring", ("next_core.inc", "next_read_block_now.inc", "ring256.inc",
                               "next_ring256_fast.inc", "next_im2_ring.inc"),
             ("next_vars.inc", "ring256_vars.inc"),
             ("uart_init", "uart_ring_init", "uart_im2_enable", "uart_im2_disable", "uart_im2_rx_isr"),
             CORE["next"] + 30 + 113 + 55 + 71),
        )
        for name, code_parts, var_parts, pubs, expected_code in cases:
            with self.subTest(leaf=name), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                includes = [source(p) for p in code_parts + var_parts]
                sj = sjasmplus(tmp, "sj", includes)
                z80 = z80asm(tmp, "z80", includes)
                self.assertEqual(sj, z80)
                var_size = STATE["next"] + (3 if "ring256_vars.inc" in var_parts else 0)
                self.assertEqual(len(sj), expected_code + var_size)
                (tmp / "caller.asm").write_text(
                    f"SECTION code_user\nORG {ORG}\n"
                    f"EXTERN {', '.join(pubs)}\n"
                    + "\n".join(f"call {p}" for p in pubs)
                    + f"\nret\nSECTION bss_user\nORG {BSS}\n"
                )
                lines = (
                    ["SECTION code_user", f"PUBLIC {', '.join(pubs)}"]
                    + [f'INCLUDE "{source(p)}"' for p in code_parts]
                    + ["SECTION bss_user"]
                    + [f'INCLUDE "{source(p)}"' for p in var_parts]
                )
                assemble(
                    tmp, "linked", lines, "z88dk-z80asm", f"-I{ROOT / 'src'}",
                    "-b", "-m", "-split-bin", "-o=linked.bin", "caller.asm", "linked.asm",
                )
                linked_code = (tmp / "linked_code_user.bin").read_bytes()
                linked_bss = (tmp / "linked_bss_user.bin").read_bytes()
                self.assertEqual(len(linked_bss), var_size)  # zero extra BSS RAM
                self.assertEqual(len(linked_code), len(sj) - var_size + 3 * len(pubs) + 1)
                symbols = {
                    sym: int(val, 16)
                    for sym, val in re.findall(
                        r"^(\w+)\s+= \$([0-9A-F]+) ;", (tmp / "linked.map").read_text(), re.M
                    )
                }
                for sym in pubs:
                    self.assertIn(sym, symbols)

    def test_rx_near_full_core_export_combines_cleanly_without_redefinition(self):
        cases = (
            ("full_combo", ("next_core.inc", "next_read_block_now.inc", "ring256.inc",
                            "next_ring256_fast.inc", "next_dma_block.inc", "next_im2_ring.inc",
                            "next_read_near_full.inc"),
             ("next_vars.inc", "ring256_vars.inc"),
             CORE["next"] + 30 + 113 + 55 + 88 + 71 + 34, 6),
            ("try_combo", ("next_core_try.inc", "next_dma_block.inc", "next_read_near_full.inc"),
             ("next_vars.inc",),
             143 + 88 + 34, 3),
        )
        for name, code_parts, var_parts, expected_code, expected_bss in cases:
            with self.subTest(combo=name), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                includes = [source(p) for p in code_parts + var_parts]
                sj = sjasmplus(tmp, "sj", includes)
                z80 = z80asm(tmp, "z80", includes)
                self.assertEqual(sj, z80)
                self.assertEqual(len(sj), expected_code + expected_bss)

        # Verify exact individual core/DMA/BSS byte budgets stayed unchanged.
        for parts, expected in (
            (("next_core.inc", "next_vars.inc"), CORE["next"] + STATE["next"]),
            (("next_core.inc", "next_dma_block.inc", "next_vars.inc"), CORE["next"] + 88 + STATE["next"]),
        ):
            with self.subTest(parts=parts), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                includes = [source(p) for p in parts]
                sj = sjasmplus(tmp, "sj", includes)
                self.assertEqual(sj, z80asm(tmp, "z80", includes))
                self.assertEqual(len(sj), expected)

    def test_dma_read_burst_clamp_tail_and_gates(self):
        uart = ZxnDmaNextUart()
        d = Driver(("next_core.inc", "next_read_block_now.inc", "next_dma_block.inc", "next_vars.inc"), uart)
        uart.memory = d.m.memory
        d.call("uart_init")

        # BC == 0 must do zero I/O and leave HL untouched.
        d.io = 0
        d.call("uart_dma_read_block", hl=BUFFER, bc=0, ix=0x1234, iy=0x5678)
        self.assertEqual((d.carry, d.m.hl, d.m.bc, d.io, d.m.ix, d.m.iy),
                         (False, BUFFER, 0, 0, 0x1234, 0x5678))

        # Below RX_NEAR_FULL (383 bytes): refuses DMA, leaves bytes untouched for tail fallback.
        uart.feed(bytes(i & 0xFF for i in range(383)))
        d.m.iff1 = d.m.iff2 = False
        d.call("uart_dma_read_block", hl=BUFFER, bc=500, ix=0x1234, iy=0x5678)
        self.assertEqual((d.carry, d.m.hl, d.m.bc, d.m.iff1, d.m.ix, d.m.iy),
                         (False, BUFFER, 0, False, 0x1234, 0x5678))
        self.assertEqual((uart.dma_transfers, uart.dma_writes), ([], []))

        # At RX_NEAR_FULL (383 + 17 = 400 bytes), room=500 clamps to 384; tail finishes 16 bytes.
        payload = bytes((i * 3 + 1) & 0xFF for i in range(400))
        uart.fifo.clear()
        uart.feed(payload)
        d.m.iff1 = d.m.iff2 = True
        d.call("uart_dma_read_block", hl=BUFFER, bc=500, ix=0x1234, iy=0x5678)
        self.assertEqual((d.carry, d.m.hl, d.m.bc, d.m.iff1, d.m.ix, d.m.iy),
                         (True, BUFFER + 384, 384, True, 0x1234, 0x5678))
        self.assertEqual(uart.dma_transfers, [("rx", 0x143B, BUFFER, 384)])
        # The program validated on a physical Next, value for value and in order.
        # OTIR varies the high address byte; the core decodes only 0x6B.
        self.assertEqual([value for _, value in uart.dma_writes], [
            0xC3, 0x7D, 0x3B, 0x14, 384 & 0xFF, 384 >> 8, 0x2C, 0x10, 0xAD,
            BUFFER & 0xFF, BUFFER >> 8, 0x82, 0xCF, 0x87])

        d.call("uart_read_block_now", hl=BUFFER + 384, b=16)
        self.assertEqual((d.carry, d.m.hl, d.m.d), (True, BUFFER + 400, 0))
        self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 400]), payload)

        # Partial room (100 < 384) when RX_NEAR_FULL is set transfers exactly 100 bytes.
        uart.feed(payload)
        d.m.iff1 = d.m.iff2 = False
        d.call("uart_dma_read_block", hl=BUFFER, bc=100)
        self.assertEqual((d.carry, d.m.hl, d.m.bc, d.m.iff1), (True, BUFFER + 100, 100, False))
        self.assertEqual(bytes(d.m.memory[BUFFER : BUFFER + 100]), payload[:100])

        # New RX framing/overflow error on status read latches error and blocks DMA.
        uart.feed([None])
        d.call("uart_dma_read_block", hl=BUFFER, bc=384)
        self.assertEqual((d.carry, d.m.hl, d.m.bc, d.byte("uart_rx_errors")),
                         (False, BUFFER, 0, FRAMING))

        # Pre-existing latched error skips I/O completely.
        d.io = 0
        d.call("uart_dma_read_block", hl=BUFFER, bc=384)
        self.assertEqual((d.carry, d.io, d.m.bc), (False, 0, 0))
        self.assertEqual(uart.errors, [])

    def test_im2_isr_stack_use(self):
        parts = ("next_core.inc", "next_read_block_now.inc", "ring256.inc",
                 "next_ring256_fast.inc", "next_im2_ring.inc", "next_vars.inc", "ring256_vars.inc")
        for head, feed, depth in ((0, b"abc", 12), (0, [None], 16),
                                  (255, b"abc", 14), (255, [0x41, None, 0x42], 18)):
            with self.subTest(head=head, feed=feed):
                uart = NextIm2Uart()
                d = Driver(parts, uart)
                d.call("uart_init")
                d.call("uart_ring_init", a=RING_PAGE)
                d.m.memory[d.symbols["uart_ring_head"]] = head
                d.m.memory[d.symbols["uart_ring_tail"]] = head
                uart.feed(feed)
                d.elapsed += 100_000
                d.m.memory[STACK - 64 : STACK] = bytes([0xA5]) * 64
                d.call("uart_im2_rx_isr", iff1=False, iff2=False)
                used = STACK - next(a for a in range(STACK - 64, STACK) if d.m.memory[a] != 0xA5)
                # Below the interrupted PC, which the interrupt itself pushed: 20 bytes at most.
                self.assertEqual(used, depth)

    def test_im2_enable_disable_and_isr_drain_wrap_and_backpressure(self):
        uart = NextIm2Uart(int_en_2=0x54)
        parts = ("next_core.inc", "next_read_block_now.inc", "ring256.inc",
                 "next_ring256_fast.inc", "next_im2_ring.inc", "next_vars.inc", "ring256_vars.inc")
        d = Driver(parts, uart)
        d.call("uart_init")
        d.call("uart_ring_init", a=RING_PAGE)

        # Enable with IFF1=False and IFF1=True; bits 2..7 (0x54) must stay untouched.
        d.m.iff1 = d.m.iff2 = False
        d.call("uart_im2_enable", a=0xFF, e=0x33, hl=0x4455, ix=0x1111, iy=0x2222)
        self.assertEqual((uart.int_en_2, d.m.e, d.m.hl, d.m.ix, d.m.iy, d.m.iff1),
                         (0x57, 0x33, 0x4455, 0x1111, 0x2222, False))

        d.m.iff1 = d.m.iff2 = True
        d.call("uart_im2_enable", a=0x02)
        self.assertEqual((uart.int_en_2, d.m.iff1), (0x56, True))

        # Pre-advance ring head to 240 so ISR drain wraps across page boundary 0xFF -> 0x00.
        for i in range(240):
            d.call("uart_ring_push", a=i)
        for _ in range(240):
            d.call("uart_ring_pop")

        burst = bytes((0xA0 + i) & 0xFF for i in range(40))
        uart.feed(burst)
        uart.int_stat_2 = 0x06  # bit 1 = UART0 RX near-full, bit 2 = UART0 TX
        uart.nextreg = 0x11     # caller active NextReg before interrupt

        d.call("uart_im2_rx_isr", iff1=False, iff2=False,
               af=0x9942, bc=0x1234, de=0x5678, hl=0x9ABC, ix=0xDEAD, iy=0xBEEF)
        self.assertEqual((d.m.af, d.m.bc, d.m.de, d.m.hl, d.m.ix, d.m.iy),
                         (0x9942, 0x1234, 0x5678, 0x9ABC, 0xDEAD, 0xBEEF))
        self.assertEqual((d.m.iff1, d.m.iff2), (True, True))
        self.assertEqual(uart.nextreg, 0x11)
        # Early-RETI clears the request; the software status in 0xCA is the application's.
        self.assertEqual((uart.stat2_acks, uart.int_stat_2), ([], 0x06))
        self.assertEqual(uart.int_en_2, 0x56)    # still armed

        got = []
        while True:
            d.call("uart_ring_pop")
            if not d.carry:
                break
            got.append(d.m.a)
        self.assertEqual(bytes(got), burst)

        # Anti-livelock 1: 300 bytes in FIFO fills 255-slot ring -> masks bits 0..1 of NextReg 0xC6.
        uart.feed(bytes(i & 0xFF for i in range(300)))
        uart.int_stat_2 = 0x03
        d.call("uart_im2_rx_isr", iff1=False, iff2=False)
        self.assertEqual(uart.int_en_2, 0x54)    # UART0 RX masked, bits 2..7 kept
        self.assertEqual(len(uart.fifo), 45)
        self.assertEqual((d.m.iff1, d.m.iff2), (True, True))
        d.call("uart_ring_clear")
        uart.fifo.clear()

        # Anti-livelock 2: RX framing error stops drain -> masks bits 0..1 of NextReg 0xC6.
        d.call("uart_im2_enable", a=0x01)
        self.assertEqual(uart.int_en_2, 0x55)
        uart.feed([None, 0x41])
        d.call("uart_im2_rx_isr", iff1=False, iff2=False)
        self.assertEqual(d.byte("uart_rx_errors"), FRAMING)
        self.assertEqual(uart.int_en_2, 0x54)
        self.assertEqual((d.m.iff1, d.m.iff2), (True, True))

        d.call("uart_im2_enable", a=0x02)
        d.call("uart_im2_disable")
        self.assertEqual(uart.int_en_2, 0x54)
        self.assertEqual(uart.errors, [])

    def test_game_im2_consumer_rearms_only_when_masked(self):
        parts = ("next_core.inc", "next_flush.inc", "next_read_block_now.inc", "ring256_init.inc",
                 "ring256_read.inc",
                 "next_ring256_fast.inc", "next_im2_ring.inc", ROOT / "examples/next_im2_rx.inc",
                 "next_vars.inc", "ring256_vars.inc")
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            includes = [source(p) for p in parts]
            self.assertEqual(sjasmplus(tmp, "sj", includes), z80asm(tmp, "z80", includes))
        uart = NextIm2Uart(int_en_2=0x54)
        d = Driver(parts, uart)
        d.call("uart_ring_init", a=RING_PAGE)

        def service(masked):
            d.call("game_im2_service", iff1=False, iff2=False)
            self.assertEqual((d.carry, uart.int_en_2), (masked, 0x54 if masked else 0x55))
            self.assertEqual((d.m.iff1, d.m.iff2), (False, False))

        service(False)
        data = bytes((i * 7) & 255 for i in range(512))
        uart.feed(data)
        service(False)  # armed: the main loop must not race the ISR for these bytes
        self.assertEqual(d.byte("uart_ring_head"), 0)
        d.call("uart_im2_rx_isr", iff1=False, iff2=False)
        self.assertEqual((uart.int_en_2, len(uart.fifo)), (0x54, 257))
        for pos in range(0, 512, 128):
            d.call("uart_ring_read", hl=BUFFER + pos, b=128, iff1=True, iff2=True)
            self.assertEqual(d.m.a, 128)
            service(pos < 256)  # first two refills leave the ring full
        self.assertEqual(bytes(d.m.memory[BUFFER:BUFFER + 512]), data)
        self.assertEqual((len(uart.fifo), d.byte("uart_rx_errors")), (0, 0))

        # A bad stop bit alone cannot raise an RX-available interrupt.
        uart.feed([None])
        service(True)
        self.assertEqual((d.byte("uart_rx_errors"), len(uart.fifo)), (FRAMING, 0))
        d.call("uart_flush")
        self.assertFalse(d.carry)
        service(False)

        d.call("uart_im2_disable")
        uart.feed([None, 0x42])
        service(True)  # framing fault with free space, CF alone would miss it
        self.assertEqual((d.byte("uart_rx_errors"), len(uart.fifo)), (FRAMING, 1))
        service(True)  # leave recovery to the caller
        self.assertEqual(uart.errors, [])

    def test_im2_early_reti_order_prevents_vhdl_edge_loss(self):
        class VhdlIm2Uart(NextIm2Uart):
            def __init__(self):
                super().__init__(int_en_2=0x01)
                self.im2_int_req = True
                self.prev_avail = True
                self.events = []
                self.inject_after_first_read = False
                self.inject_on_empty_poll = False

            def step_edge(self):
                avail = len(self.fifo) > 0
                if avail and not self.prev_avail and (self.int_en_2 & 0x01):
                    self.im2_int_req = True
                    self.int_stat_2 |= 0x01
                self.prev_avail = avail

            def inp(self, port):
                val = super().inp(port)
                if port == 0x143B:
                    self.events.append(("fifo_read", len(self.fifo)))
                    if self.inject_after_first_read:
                        self.inject_after_first_read = False
                        self.fifo.append((0x5A, False))
                    self.step_edge()
                elif port == 0x133B and (val & 0x01) == 0:
                    self.events.append(("fifo_empty_poll", 0))
                    if self.inject_on_empty_poll:
                        # Byte arrives in the ISR epilogue right after drain observes empty FIFO.
                        self.inject_on_empty_poll = False
                        self.fifo.append((0x5B, False))
                        self.step_edge()
                return val

        parts = ("next_core.inc", "next_read_block_now.inc", "ring256.inc",
                 "next_ring256_fast.inc", "next_im2_ring.inc", "next_vars.inc", "ring256_vars.inc")
        for start_iff2 in (False, True):
            with self.subTest(iff2=start_iff2):
                uart = VhdlIm2Uart()
                d = Driver(parts, uart)
                d.call("uart_init")
                d.call("uart_ring_init", a=RING_PAGE)
                uart.fifo.append((0x41, False))
                uart.inject_after_first_read = True
                uart.inject_on_empty_poll = True

                reti_states = []

                def on_reti():
                    # T80N RETI copies IFF2 -> IFF1 before S_ISR -> S_0 clears im2_int_req.
                    d.m.iff1 = d.m.iff2
                    reti_states.append((d.m.iff1, d.m.iff2, len(uart.fifo)))
                    uart.events.append(("reti", len(uart.fifo)))
                    uart.im2_int_req = False

                d.m.set_reti_callback(on_reti)
                d.call("uart_im2_rx_isr", iff1=False, iff2=start_iff2)

                self.assertEqual(len(reti_states), 1)
                self.assertEqual(reti_states[0], (False, False, 1))
                self.assertEqual(uart.events[0], ("reti", 1))
                self.assertEqual(
                    [e[0] for e in uart.events],
                    ["reti", "fifo_read", "fifo_read", "fifo_empty_poll"],
                )
                # Epilogue byte must stay latched for the second IRQ (not wiped by exit RETI).
                self.assertTrue(uart.im2_int_req)
                self.assertEqual(len(uart.fifo), 1)
                self.assertEqual((d.m.iff1, d.m.iff2), (True, True))

                # Second IRQ drains the epilogue byte cleanly and leaves FIFO/REQ idle.
                d.call("uart_im2_rx_isr", iff1=False, iff2=start_iff2)
                self.assertEqual(len(reti_states), 2)
                self.assertFalse(uart.im2_int_req)
                self.assertEqual(len(uart.fifo), 0)

                got = []
                while True:
                    d.call("uart_ring_pop")
                    if not d.carry:
                        break
                    got.append(d.m.a)
                self.assertEqual(bytes(got), b"\x41\x5A\x5B")
                self.assertEqual(uart.errors, [])


if __name__ == "__main__":
    unittest.main()

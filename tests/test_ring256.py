"""Tests for optional 256-byte circular RX ring and 50 Hz non-blocking game-frame loop."""

import re
import tempfile
import unittest
from pathlib import Path

from harness import ORG, ROOT, Driver, assemble, sjasmplus, source, z80asm
from test_divmmc import ZxUnoUart
from test_modularity import CORE, STATE
from test_next import FRAMING, OVERFLOW, FlushStatusUart, NextUart

BSS = 0xD000
RING = 0xC000
RING_PAGE = RING >> 8


class Ring256(unittest.TestCase):
    def test_assembly_parity_sizes_and_separate_object_link(self):
        cases = (
            ("divmmc", ("divmmc_core.inc", "ring256.inc"), ("divmmc_vars.inc", "ring256_vars.inc"), 115),
            ("next", ("next_core.inc", "next_read_block_now.inc", "ring256.inc", "next_ring256_fast.inc"),
             ("next_vars.inc", "ring256_vars.inc"), 30 + 115 + 57),
        )
        for name, code_parts, var_parts, extra in cases:
            with self.subTest(backend=name), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                includes = [source(p) for p in code_parts + var_parts]
                sj = sjasmplus(tmp, "sj", includes)
                z80 = z80asm(tmp, "z80", includes)
                self.assertEqual(sj, z80)
                self.assertEqual(len(sj), CORE[name] + extra + STATE[name] + 3)
                (tmp / "caller.asm").write_text(
                    f"SECTION code_user\nORG {ORG}\n"
                    "EXTERN uart_init, uart_ring_init, uart_ring_drain, uart_ring_pop\n"
                    "call uart_init\ncall uart_ring_init\ncall uart_ring_drain\ncall uart_ring_pop\nret\n"
                    f"SECTION bss_user\nORG {BSS}\n"
                )
                lines = [
                    "SECTION code_user",
                    "PUBLIC uart_init, uart_ring_init, uart_ring_drain, uart_ring_pop",
                ] + [f'INCLUDE "{source(p)}"' for p in code_parts] + [
                    "SECTION bss_user",
                ] + [f'INCLUDE "{source(p)}"' for p in var_parts]
                assemble(
                    tmp, "linked", lines, "z88dk-z80asm", f"-I{ROOT / 'src'}",
                    "-b", "-m", "-split-bin", "-o=linked.bin", "caller.asm", "linked.asm",
                )
                linked_code = (tmp / "linked_code_user.bin").read_bytes()
                linked_bss = (tmp / "linked_bss_user.bin").read_bytes()
                self.assertEqual(len(linked_code), len(sj) - len(linked_bss) + 13)
                symbols = {
                    sym: int(val, 16)
                    for sym, val in re.findall(
                        r"^(\w+)\s+= \$([0-9A-F]+) ;", (tmp / "linked.map").read_text(), re.M
                    )
                }
                self.assertGreaterEqual(symbols["uart_ring_head"], BSS)

    def test_each_routine_is_a_leaf_and_the_whole_is_their_sum(self):
        leaves = {"init": 11, "used": 9, "free": 10, "push": 20, "pop": 17, "drain": 48}
        state = [source("next_vars.inc"), source("ring256_vars.inc")]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            core = len(sjasmplus(tmp, "core", [source("next_core.inc")] + state))
            whole = [source("next_core.inc"), source("ring256.inc")] + state
            split = [source("next_core.inc")] + [source(f"ring256_{leaf}.inc") for leaf in leaves] + state
            image = sjasmplus(tmp, "whole", whole)
            self.assertEqual(image, sjasmplus(tmp, "split", split))
            self.assertEqual(image, z80asm(tmp, "z80", split))
            self.assertEqual(len(image) - core, sum(leaves.values()))
            for leaf, size in dict(leaves, read=44).items():
                parts = [source("next_core.inc"), source(f"ring256_{leaf}.inc")] + state
                alone = sjasmplus(tmp, leaf, parts)
                self.assertEqual(alone, z80asm(tmp, leaf + "_z80", parts))
                self.assertEqual(len(alone) - core, size, leaf)

    def test_read_copies_in_order_across_the_wrap_and_frees(self):
        parts = ("next_core.inc", "ring256.inc", "ring256_read.inc", "next_vars.inc", "ring256_vars.inc")
        d = Driver(parts, NextUart())
        d.call("uart_ring_init", a=RING_PAGE)
        buf = 0xC400

        d.call("uart_ring_read", hl=buf, b=10, ix=0x1234, iy=0x5678)  # empty ring
        self.assertEqual((d.m.a, bool(d.m.f & 0x40), d.m.hl, d.m.ix, d.m.iy), (0, True, buf, 0x1234, 0x5678))

        for i in range(250):  # move head and tail to 250, next to the page end
            d.call("uart_ring_push", a=i)
            d.call("uart_ring_pop")
        data = bytes((3 * i + 7) & 0xFF for i in range(40))
        for byte in data:
            d.call("uart_ring_push", a=byte)

        d.call("uart_ring_read", hl=buf, b=0)  # zero room copies nothing
        self.assertEqual((d.m.a, bool(d.m.f & 0x40), d.m.hl), (0, True, buf))
        d.m.memory[buf + 16] = 0xEE
        took = d.call("uart_ring_read", hl=buf, b=16)  # capped by the room, across 0xFF -> 0x00
        self.assertEqual((d.m.a, bool(d.m.f & 0x40), d.m.hl), (16, False, buf + 16))
        self.assertEqual((bytes(d.m.memory[buf : buf + 16]), d.m.memory[buf + 16]), (data[:16], 0xEE))
        d.call("uart_ring_used")
        self.assertEqual(d.m.a, 24)
        more = d.call("uart_ring_read", hl=buf, b=255)  # capped by what is queued
        self.assertEqual((took, more), (21 * 16 + 169, 21 * 24 + 138))  # wrap, contiguous
        self.assertEqual((d.m.a, d.m.hl, bytes(d.m.memory[buf : buf + 24])), (24, buf + 24, data[16:]))
        d.call("uart_ring_pop")
        self.assertFalse(d.carry)

        for i in range(255):  # a full ring leaves in one call
            d.call("uart_ring_push", a=i ^ 0x5A)
        self.assertEqual(d.call("uart_ring_read", hl=buf, b=255), 5524)
        self.assertEqual((d.m.a, bytes(d.m.memory[buf : buf + 255])), (255, bytes(i ^ 0x5A for i in range(255))))
        d.call("uart_ring_free")
        self.assertEqual(d.m.a, 255)

    def test_read_page_end_and_interrupted_wrap(self):
        d = Driver(("ring256_push.inc", "ring256_read.inc", "ring256_vars.inc"), NextUart())
        m, buf = d.m, 0xC400
        m.memory[d.symbols["uart_ring_page"]] = RING_PAGE
        # IM1 tries to push 0x7E during the second span, preserving the caller's registers.
        push = d.symbols["uart_ring_push"].to_bytes(2, "little")
        m.set_memory_block(0x0038, bytes.fromhex("F5 C5 E5 3E 7E CD") + push + bytes.fromhex("E1 C1 F1 FB C9"))
        for size in (6, 40, 255):
            with self.subTest(size=size):
                head = (250 + size) & 255
                m.memory[d.symbols["uart_ring_head"]] = head
                m.memory[d.symbols["uart_ring_tail"]] = 250
                m.set_memory_block(RING, bytes(range(256)))
                m.set_memory_block(buf, b"\xA5" * (size + 1))
                d.frames = 0
                d.elapsed = d.FRAME - 500
                d.call("uart_ring_read", hl=buf, b=255, iff1=True, iff2=True)
                self.assertEqual((m.a, m.hl, d.byte("uart_ring_tail")), (size, buf + size, head))
                self.assertEqual(bytes(m.memory[buf:buf + size]), (bytes(range(256)) * 2)[250:250 + size])
                self.assertEqual((m.memory[buf + size], d.frames, m.iff1), (0xA5, int(size > 6), True))
                # A full ring stays full until the second span is safe to reuse.
                self.assertEqual(d.byte("uart_ring_head"), head + (size == 40))
                if size == 40:
                    self.assertEqual(m.memory[RING + head], 0x7E)

    def test_push_pop_wraparound_capacity_and_abi(self):
        uart = NextUart()
        d = Driver(("next_core.inc", "ring256.inc", "next_vars.inc", "ring256_vars.inc"), uart)
        d.m.memory[RING - 1] = 0xA5
        d.m.memory[RING + 256] = 0x5A
        d.m.iff1 = d.m.iff2 = True
        d.call("uart_ring_init", a=RING_PAGE, ix=0x1234, iy=0x5678, bc=0x1122, de=0x3344)
        self.assertEqual((d.m.ix, d.m.iy, d.m.bc, d.m.de, d.m.iff1), (0x1234, 0x5678, 0x1122, 0x3344, True))

        d.call("uart_ring_used")
        self.assertEqual(d.m.a, 0)
        self.assertTrue(d.m.f & 0x40)
        d.call("uart_ring_free")
        self.assertEqual(d.m.a, 255)
        self.assertEqual(d.call("uart_ring_pop"), 44)
        self.assertFalse(d.carry)

        # Fill all 255 slots, then reject 256th without corrupting byte 0.
        for i in range(255):
            took = d.call("uart_ring_push", a=i ^ 0x55, c=0x77, de=0x8899, ix=0x1234, iy=0x5678)
            self.assertEqual((took, d.carry), (96, True))
            self.assertEqual((d.m.c, d.m.de, d.m.ix, d.m.iy), (0x77, 0x8899, 0x1234, 0x5678))
        d.call("uart_ring_free")
        self.assertEqual(d.m.a, 0)
        self.assertTrue(d.m.f & 0x40)
        d.call("uart_ring_push", a=0xEE)
        self.assertFalse(d.carry)

        # Pop 20 bytes, push 20 more across 0xFF -> 0x00 boundary.
        out = []
        for _ in range(20):
            took = d.call("uart_ring_pop", bc=0x4455, de=0x6677, ix=0x1234, iy=0x5678)
            self.assertEqual((took, d.carry), (84, True))
            self.assertEqual((d.m.bc, d.m.de, d.m.ix, d.m.iy), (0x4455, 0x6677, 0x1234, 0x5678))
            out.append(d.m.a)
        for j in range(20):
            d.call("uart_ring_push", a=(j + 255) & 0xFF)
            self.assertTrue(d.carry)
        d.call("uart_ring_free")
        self.assertEqual(d.m.a, 0)
        while True:
            d.call("uart_ring_pop")
            if not d.carry:
                break
            out.append(d.m.a)
        expected = [i ^ 0x55 for i in range(255)] + [(j + 255) & 0xFF for j in range(20)]
        self.assertEqual(out, expected)
        self.assertEqual((d.m.memory[RING - 1], d.m.memory[RING + 256]), (0xA5, 0x5A))

        d.call("uart_ring_push", a=0x99)
        d.call("uart_ring_clear")
        d.call("uart_ring_used")
        self.assertEqual(d.m.a, 0)

    def test_ring_drain_on_divmmc_and_next(self):
        # divMMC: non-blocking ring drain reads what is already held (1 byte/304 T).
        uart = ZxUnoUart()
        d = Driver(("divmmc_core.inc", "ring256.inc", "divmmc_vars.inc", "ring256_vars.inc"), uart)
        d.call("uart_init")
        d.call("uart_ring_init", a=RING_PAGE)
        self.assertEqual(d.call("uart_ring_drain", b=128), 218)
        self.assertEqual((d.m.a, d.carry), (0, False))
        uart.feed(b"ABC")
        d.io = 0
        d.call("uart_ring_drain", b=0)
        self.assertEqual((d.m.a, d.carry, d.io), (0, False, 0))
        self.assertEqual(d.call("uart_ring_drain", b=128), 391)
        self.assertEqual((d.m.a, d.carry), (1, False))
        d.elapsed += 400
        d.call("uart_ring_drain", b=3)
        self.assertEqual((d.m.a, d.carry), (1, False))
        d.elapsed += 400
        d.call("uart_ring_drain", b=3)
        self.assertEqual((d.m.a, d.carry), (1, False))
        got = []
        for _ in range(3):
            d.call("uart_ring_pop")
            self.assertTrue(d.carry)
            got.append(d.m.a)
        self.assertEqual(bytes(got), b"ABC")

        # Next: full ring triggers 0 I/O and CF=1; framing error stops drain cleanly.
        uart = NextUart()
        d = Driver(("next_core.inc", "ring256.inc", "ring256_read.inc", "next_vars.inc", "ring256_vars.inc"), uart)
        d.call("uart_init")
        d.call("uart_ring_init", a=RING_PAGE)
        uart.feed(bytes(range(255)))
        self.assertEqual(d.call("uart_ring_drain", b=255), 42459)
        self.assertEqual((d.m.a, d.carry), (255, True))
        uart.feed(b"Z")
        d.io = 0
        self.assertEqual(d.call("uart_ring_drain", b=10), 54)
        self.assertEqual((d.m.a, d.carry, d.io), (0, True, 0))
        self.assertEqual(d.call("uart_ring_read", hl=0xC400, b=255), 5492)
        self.assertEqual(bytes(d.m.memory[0xC400:0xC4FF]), bytes(range(255)))

        uart = FlushStatusUart(lambda sample: 1 if sample <= 2 else (FRAMING | 1))
        d = Driver(("next_core.inc", "ring256.inc", "next_vars.inc", "ring256_vars.inc"), uart)
        d.call("uart_init")
        d.call("uart_ring_init", a=RING_PAGE)
        d.call("uart_ring_drain", b=16)
        self.assertEqual((d.m.a, d.carry, d.byte("uart_rx_errors")), (2, False, FRAMING))
        self.assertEqual(len(uart.fifo), 1)

    def test_next_ring_drain_fast_wraparound_errors_and_frame_budget(self):
        uart = NextUart()
        d = Driver(
            ("next_core.inc", "next_flush.inc", "next_read_block_now.inc", "ring256.inc",
             "next_ring256_fast.inc", "next_vars.inc", "ring256_vars.inc"),
            uart,
        )
        d.m.memory[RING - 1] = 0xA5
        d.m.memory[RING + 256] = 0x5A
        d.call("uart_init")
        d.call("uart_ring_init", a=RING_PAGE)

        # B=0 no-op
        uart.feed(b"X")
        d.io = 0
        d.call("uart_ring_drain_fast", b=0)
        self.assertEqual((d.m.a, d.carry, d.io), (0, False, 0))
        d.call("uart_flush")

        # Empty FIFO
        d.call("uart_ring_drain_fast", b=64)
        self.assertEqual((d.m.a, d.carry), (0, False))

        # Exact wraparound: head=240, tail=240 -> B=32 drains 16 + 16 = 32 bytes.
        d.m.memory[d.symbols["uart_ring_head"]] = 240
        d.m.memory[d.symbols["uart_ring_tail"]] = 240
        payload = bytes((i + 1) & 0xFF for i in range(40))
        uart.feed(payload)
        d.call("uart_ring_drain_fast", b=32, ix=0x1357, iy=0x2468)
        self.assertEqual((d.m.a, d.carry, d.byte("uart_ring_head")), (32, False, 16))
        self.assertEqual((d.m.ix, d.m.iy), (0x1357, 0x2468))
        self.assertEqual((d.m.memory[RING - 1], d.m.memory[RING + 256]), (0xA5, 0x5A))
        popped = []
        for _ in range(32):
            d.call("uart_ring_pop")
            self.assertTrue(d.carry)
            popped.append(d.m.a)
        self.assertEqual(bytes(popped), payload[:32])
        d.call("uart_flush")

        # Partial second span capped by free space: head=250, tail=10 (free=15), B=30 -> 6 + 9 = 15 (CF=1).
        d.m.memory[d.symbols["uart_ring_head"]] = 250
        d.m.memory[d.symbols["uart_ring_tail"]] = 250
        uart.feed(b"0123456789")
        d.call("uart_ring_drain_fast", b=30)
        self.assertEqual((d.m.a, d.carry, d.byte("uart_ring_head")), (10, False, 4))
        popped = []
        while True:
            d.call("uart_ring_pop")
            if not d.carry:
                break
            popped.append(d.m.a)
        self.assertEqual(bytes(popped), b"0123456789")

        # Wraparound capped by free space when tail is ahead: head=250, tail=10 -> free=15.
        d.m.memory[d.symbols["uart_ring_head"]] = 250
        d.m.memory[d.symbols["uart_ring_tail"]] = 10
        uart.feed(bytes(range(20)))
        d.call("uart_ring_drain_fast", b=30)
        self.assertEqual((d.m.a, d.carry, d.byte("uart_ring_head")), (15, True, 9))
        self.assertEqual(bytes(d.m.memory[RING + 250 : RING + 256]) + bytes(d.m.memory[RING : RING + 9]), bytes(range(15)))
        d.call("uart_flush")

        # Full 255-byte drain within 28 MHz / 50 Hz frame budget (< 20,000 T).
        d.call("uart_ring_clear")
        big = bytes(i ^ 0xAA for i in range(255))
        uart.feed(big)
        took = d.call("uart_ring_drain_fast", b=255)
        self.assertEqual((d.m.a, d.carry), (255, True))
        self.assertEqual(took, 16558)
        self.assertEqual((d.m.memory[RING - 1], d.m.memory[RING + 256]), (0xA5, 0x5A))
        # Full ring makes zero UART I/O.
        uart.feed(b"Z")
        d.io = 0
        self.assertEqual(d.call("uart_ring_drain_fast", b=10), 54)
        self.assertEqual((d.m.a, d.carry, d.io), (0, True, 0))

        # A framing error in the second span preserves bytes from both spans.
        uart = FlushStatusUart(lambda sample: 1 if sample <= 2 else (FRAMING | 1))
        d = Driver(
            ("next_core.inc", "next_read_block_now.inc", "ring256.inc",
             "next_ring256_fast.inc", "next_vars.inc", "ring256_vars.inc"),
            uart,
        )
        d.call("uart_init")
        d.call("uart_ring_init", a=RING_PAGE)
        d.m.memory[d.symbols["uart_ring_head"]] = d.m.memory[d.symbols["uart_ring_tail"]] = 255
        d.call("uart_ring_drain_fast", b=16)
        self.assertEqual((d.m.a, d.carry, d.byte("uart_rx_errors")), (2, False, FRAMING))
        self.assertEqual(d.byte("uart_ring_head"), 1)
        self.assertEqual(len(uart.fifo), 1)
        d.call("uart_ring_pop")
        self.assertEqual(d.m.a, ord("X"))
        d.call("uart_ring_pop")
        self.assertEqual(d.m.a, ord("X"))
        self.assertEqual(uart.errors, [])

    def test_game_frame_loop_nonblocking_on_next_and_divmmc(self):
        tx_buf = 0xD200
        example = (ROOT / "examples" / "game_frame_loop.inc").as_posix()

        # Next: small paced burst with TX stalled during the first two frames.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            wrapper = tmp / "next_game.asm"
            wrapper.write_text(
                f'    include "{source("next_core.inc")}"\n'
                f'    include "{source("next_read_block_now.inc")}"\n'
                f'    include "{source("next_try_write.inc")}"\n'
                f'    include "{source("ring256.inc")}"\n'
                f'    include "{source("ring256_read.inc")}"\n'
                f'    include "{source("next_ring256_fast.inc")}"\n'
                "GAME_RING_DRAIN EQU uart_ring_drain_fast\n"
                "GAME_TRY_WRITE  EQU uart_try_write\n"
                f'    include "{example}"\n'
                f'    include "{source("next_vars.inc")}"\n'
                f'    include "{source("ring256_vars.inc")}"\n'
            )
            self.assertEqual(
                sjasmplus(tmp, "sj", [wrapper.as_posix()]),
                z80asm(tmp, "z80", [wrapper.as_posix()]),
            )
            uart = NextUart()
            d = Driver((wrapper,), uart)
            d.call("uart_init")
            d.call("uart_ring_init", a=RING_PAGE)
            tx_payload = bytes((i * 7 + 3) & 0xFF for i in range(64))
            rx_payload = bytes((i * 5 + 1) & 0xFF for i in range(120))
            d.m.set_memory_block(tx_buf, tx_payload)
            uart.feed(rx_payload, spacing=140)
            uart.tx_stuck = True  # stall TX on frame 0..1

            ptr = tx_buf
            rem = len(tx_payload)
            received = bytearray()
            start = d.elapsed
            for frame in range(12):
                d.elapsed = start + frame * 560_000  # 28 MHz, 50 Hz
                if frame == 2:
                    uart.tx_stuck = False
                took = d.call("game_net_frame_step", hl=ptr, b=64, c=min(rem, 16))
                self.assertLess(took, 20_000)
                rem -= d.m.hl - ptr
                ptr = d.m.hl
                while True:
                    d.call("uart_ring_pop")
                    if not d.carry:
                        break
                    received.append(d.m.a)
            self.assertEqual(rem, 0)
            self.assertEqual(bytes(uart.sent), tx_payload)
            self.assertEqual(bytes(received), rx_payload)
            self.assertEqual(uart.errors, [])

            # At 2 Mbaud a 20 ms gap overflows even with the whole ring free.
            # With more frequent service the same 4000-byte stream survives.
            stream = bytes((i * 13 + 1) & 255 for i in range(4000))
            for period, budget in ((560_000, 255), (128 * 140, 128)):
                with self.subTest(period=period):
                    uart = NextUart()
                    d = Driver((wrapper,), uart)
                    d.call("uart_ring_init", a=RING_PAGE)
                    uart.feed(stream, spacing=140)
                    received = bytearray()
                    start = d.elapsed
                    for tick in range(34):
                        due = start + tick * period
                        self.assertLessEqual(d.elapsed, due)
                        d.elapsed = due + 17
                        d.call("game_net_frame_step", hl=tx_buf, b=budget, c=0)
                        if d.byte("uart_rx_errors"):
                            break
                        d.elapsed += 17
                        d.call("uart_ring_read", hl=tx_buf, b=budget)
                        received.extend(d.m.memory[tx_buf:d.m.hl])
                    if period == 560_000:
                        self.assertEqual((tick, d.byte("uart_rx_errors")), (1, OVERFLOW))
                    else:
                        self.assertEqual((d.byte("uart_rx_errors"), uart.overflow), (0, False))
                        self.assertEqual(received, stream)
                    self.assertEqual(uart.errors, [])

        # divMMC: same non-blocking frame step API.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            wrapper = tmp / "divmmc_game.asm"
            wrapper.write_text(
                f'    include "{source("divmmc_fast.inc")}"\n'
                f'    include "{source("divmmc_tx_fail.inc")}"\n'
                f'    include "{source("divmmc_try_write_fast.inc")}"\n'
                f'    include "{source("ring256.inc")}"\n'
                "GAME_RING_DRAIN EQU uart_ring_drain\n"
                "GAME_TRY_WRITE  EQU uart_try_write_fast\n"
                f'    include "{example}"\n'
                f'    include "{source("divmmc_vars.inc")}"\n'
                f'    include "{source("ring256_vars.inc")}"\n'
            )
            self.assertEqual(
                sjasmplus(tmp, "sj", [wrapper.as_posix()]),
                z80asm(tmp, "z80", [wrapper.as_posix()]),
            )
            uart = ZxUnoUart()
            d = Driver((wrapper,), uart)
            d.call("uart_init")
            d.call("uart_ring_init", a=RING_PAGE)
            tx_payload = b"GAMEPACKET!"
            rx_payload = b"ACK123"
            d.m.set_memory_block(tx_buf, tx_payload)
            uart.feed(rx_payload)
            ptr, rem = tx_buf, len(tx_payload)
            received = bytearray()
            for _ in range(len(tx_payload) + 8):
                took = d.call("game_net_frame_step", hl=ptr, b=8, c=min(rem, 4))
                self.assertLess(took, 20_000)
                rem -= d.m.hl - ptr
                ptr = d.m.hl
                while True:
                    d.call("uart_ring_pop")
                    if not d.carry:
                        break
                    received.append(d.m.a)
                d.elapsed += 69888
            self.assertEqual(rem, 0)
            self.assertEqual(bytes(uart.sent), tx_payload)
            self.assertEqual(bytes(received), rx_payload)
            self.assertEqual(uart.errors, [])


if __name__ == "__main__":
    unittest.main()

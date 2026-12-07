"""End-to-end z88dk C binding tests compiled with zcc (sccz80 & zsdcc) and executed on Z80."""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from harness import ORG, ROOT, Driver
from test_divmmc import ZxUnoUart
from test_next import NextUart
from test_next_phase3 import NextIm2Uart, ZxnDmaNextUart

BINDINGS = ROOT / "bindings" / "z88dk"
SRC = ROOT / "src"

DIVMMC_C = """
#include <stdint.h>
#include "uartzx.h"

uint8_t rx_buf[264];
uint8_t ring_raw[512];
const uint8_t tx_data[6] = { 0x00, 0x41, 0x7F, 0x80, 0xFF, 0x0D };

int main(void) { return 0; }

uint16_t test_divmmc_init_and_tx(void) {
    uint16_t sent;

    uartzx_init();
    if (uartzx_read() != UARTZX_NO_BYTE) return 1;
    if (uartzx_ready() != 0u) return 2;

    if (uartzx_write(0x00u) != 0u) return 3;
    if (uartzx_write(0xFFu) != 0u) return 4;
    if (uartzx_write_string("AT\\r\\n") != 0u) return 5;

    sent = uartzx_write_block(tx_data, sizeof(tx_data));
    if (sent != sizeof(tx_data)) return 6;
    if (uartzx_write_block(tx_data, 0u) != 0u) return 7;
    if (uartzx_tx_failed() != 0u) return 8;
    return 0u;
}

uint16_t test_divmmc_scalar_rx(uint8_t expected) __z88dk_fastcall {
    if (uartzx_ready() == 0u) return 1;
    if (uartzx_read() != (int16_t)expected) return 2;
    return 0u;
}

uint16_t test_divmmc_block(void) {
    uint16_t got;

    rx_buf[0] = 0xAAu;
    if (uartzx_read_block(rx_buf, 0u) != 0u) return 1;
    if (rx_buf[0] != 0xAAu) return 2;

    rx_buf[256] = 0x5Au;
    got = uartzx_read_block(rx_buf, 300u);
    if (got != 256u) return 3;
    if (rx_buf[256] != 0x5Au) return 4;
    return 0u;
}

uint16_t test_divmmc_raw_and_flush(void) {
    if (uartzx_read_raw() != 0x11) return 1;
    if (uartzx_flush() != 0u) return 2;
    if (uartzx_read() != UARTZX_NO_BYTE) return 3;
    return 0u;
}

uint16_t test_divmmc_try_and_busy(void) {
    uint8_t r;

    uartzx_init();
    r = uartzx_try_write(0x41u);
    if (r != UARTZX_TX_OK) return 1;
    r = uartzx_try_write(0x42u);
    if (r != UARTZX_TX_BUSY) return 2;
    return 0u;
}

uint16_t test_divmmc_try_busy_rx(void) {
    if (uartzx_try_write(0x43u) != UARTZX_TX_BUSY_RX) return 1;
    if (uartzx_read() != 0x5Au) return 2;
    if (uartzx_try_write(0x43u) != UARTZX_TX_BUSY) return 3;
    return 0u;
}

uint16_t test_divmmc_tx_fail_latch(void) {
    if (uartzx_write(0x55u) != 1u) return 1;
    if (uartzx_tx_failed() == 0u) return 2;
    if (uartzx_try_write(0x56u) != UARTZX_TX_FAILED) return 3;
    if (uartzx_write_block(tx_data, sizeof(tx_data)) != 0u) return 4;
    if (uartzx_write_string("NO") != 1u) return 5;
    return 0u;
}

uint16_t test_divmmc_ring(void) {
    uint8_t *ring = (uint8_t *)(((uint16_t)ring_raw + 255u) & 0xFF00u);
    uint8_t drained;

    uartzx_ring_init(ring);
    if (uartzx_ring_used() != 0u || uartzx_ring_free() != 255u) return 1;
    if (uartzx_ring_pop() != UARTZX_NO_BYTE) return 2;
    if (uartzx_ring_push(0x12u) != 1u) return 3;
    if (uartzx_ring_used() != 1u || uartzx_ring_free() != 254u) return 4;
    if (uartzx_ring_pop() != 0x12) return 5;
    drained = uartzx_ring_drain(4u);
    if (drained != 1u) return 6;
    if (uartzx_ring_pop() != 0x41) return 7;
    uartzx_ring_clear();
    if (uartzx_ring_used() != 0u) return 8;
    if (uartzx_ring_read(rx_buf, 300u) != 0u) return 9;
    uartzx_ring_push(0x21u);
    uartzx_ring_push(0x22u);
    uartzx_ring_push(0x23u);
    if (uartzx_ring_read(rx_buf, 0u) != 0u) return 10;
    if (uartzx_ring_read(rx_buf, 2u) != 2u || rx_buf[0] != 0x21u || rx_buf[1] != 0x22u) return 11;
    rx_buf[1] = 0xEEu;
    if (uartzx_ring_read(rx_buf, 300u) != 1u || rx_buf[0] != 0x23u || rx_buf[1] != 0xEEu) return 12;
    if (uartzx_ring_used() != 0u) return 13;
    return 0u;
}
"""

NEXT_C = """
#include <stdint.h>
#include "uartzx.h"

uint8_t rx_buf[264];
uint8_t dma_rx_buf[400];
uint8_t ring_raw[512];
const uint8_t tx_data[8] = { 0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x80 };

int main(void) { return 0; }

uint16_t test_next_init_and_tx(void) {
    uint16_t sent;

    uartzx_init();
    uartzx_set_baud(uartzx_baud_2000000);
    if (uartzx_baud_khz_2000000[7] != 1929u) return 1;
    if (uartzx_baud_khz_1152000[0] != 1167u) return 2;
    if (uartzx_baud_19200[7] != 1406u || uartzx_baud_38400[7] != 703u) return 20;
    if (uartzx_baud_460800[7] != 59u || uartzx_baud_921600[7] != 29u) return 21;
    if (uartzx_baud_576000[7] != 47u) return 22;

    uartzx_flow_enable();
    uartzx_flow_disable();

    if (uartzx_read() != UARTZX_NO_BYTE) return 3;
    if (uartzx_ready() != 0u) return 4;

    if (uartzx_write(0x00u) != 0u) return 5;
    if (uartzx_write_string("AT\\r\\n") != 0u) return 6;
    sent = uartzx_write_block(tx_data, sizeof(tx_data));
    if (sent != sizeof(tx_data)) return 7;
    if (uartzx_write_block(tx_data, 0u) != 0u) return 8;
    if (uartzx_tx_idle() != 0u) return 9;
    return 0u;
}

uint16_t test_next_rx(void) {
    uint16_t got;

    if (uartzx_ready() == 0u) return 1;
    if (uartzx_read() != 0x00) return 2;
    if (uartzx_read() != 0xFF) return 3;

    rx_buf[0] = 0xAAu;
    if (uartzx_read_block(rx_buf, 0u) != 0u) return 4;
    if (uartzx_read_block_now(rx_buf, 0u) != 0u) return 5;
    if (rx_buf[0] != 0xAAu) return 6;

    rx_buf[256] = 0x5Au;
    got = uartzx_read_block_now(rx_buf, 300u);
    if (got != 256u) return 7;
    if (rx_buf[256] != 0x5Au) return 8;

    got = uartzx_read_block(rx_buf, 16u);
    if (got != 2u) return 9;
    if (rx_buf[0] != 0x33u || rx_buf[1] != 0x44u) return 10;
    return 0u;
}

uint16_t test_next_errors_and_recovery(void) {
    if (uartzx_read() != UARTZX_NO_BYTE) return 1;
    if (uartzx_rx_errors() != UARTZX_ERR_FRAMING) return 2;
    if (uartzx_ready() != 0u) return 3;
    if (uartzx_read_raw() != 0x7Au) return 4;
    if (uartzx_flush_budget(100u) != 1u) return 5;
    if ((uartzx_rx_errors() & UARTZX_ERR_OVERFLOW) == 0u) return 6;
    if (uartzx_flush() != 0u) return 7;
    if (uartzx_rx_errors() != 0u) return 8;
    return 0u;
}

uint16_t test_next_try_busy(void) {
    if (uartzx_try_write(0x55u) != UARTZX_TX_BUSY) return 1;
    if (uartzx_tx_failed() != 0u) return 2;
    return 0u;
}

uint16_t test_next_partial_block_and_fail(void) {
    uint16_t sent = uartzx_write_block(tx_data, sizeof(tx_data));
    if (sent != 2u) return 1;
    if (uartzx_tx_failed() == 0u) return 2;
    if (uartzx_try_write(0x66u) != UARTZX_TX_FAILED) return 3;
    if (uartzx_write(0x77u) != 1u) return 4;
    return 0u;
}

uint16_t test_next_reset_and_idle(void) {
    uartzx_esp_reset_assert();
    uartzx_esp_reset_release();
    uartzx_esp_reset();
    return uartzx_tx_idle();
}

uint16_t test_next_ring_wraparound(void) {
    uint8_t *ring = (uint8_t *)(((uint16_t)ring_raw + 255u) & 0xFF00u);
    uint16_t i;

    uartzx_ring_init(ring);
    for (i = 0u; i < 245u; ++i) {
        if (uartzx_ring_push((uint8_t)i) != 1u) return 1;
    }
    for (i = 0u; i < 240u; ++i) {
        if (uartzx_ring_pop() != (int16_t)i) return 2;
    }
    if (uartzx_ring_drain(32u) != 20u) return 3;
    if (uartzx_ring_used() != 25u) return 4;
    for (i = 240u; i < 245u; ++i) {
        if (uartzx_ring_pop() != (int16_t)i) return 5;
    }
    for (i = 0u; i < 20u; ++i) {
        if (uartzx_ring_pop() != (int16_t)(0x80u + i)) return 6;
    }
    if (uartzx_ring_pop() != UARTZX_NO_BYTE) return 7;
    return 0u;
}

uint16_t test_next_phase3_dma_and_im2(void) {
    uint16_t i;
    uint16_t got;

    if (uartzx_dma_read_block(dma_rx_buf, 0u) != 0u) return 1;
    if (uartzx_dma_read_block(dma_rx_buf, 400u) != UARTZX_DMA_RX_MAX) return 2;
    got = uartzx_read_block_now(dma_rx_buf + UARTZX_DMA_RX_MAX, 16u);
    if (got != 16u) return 3;
    for (i = 0u; i < 400u; ++i) {
        if (dma_rx_buf[i] != (uint8_t)((i * 5u + 3u) & 0xFFu)) return 4;
    }

    uartzx_im2_enable(UARTZX_IM2_RX_NEAR_FULL);
    uartzx_im2_disable();
    return 0u;
}
"""


class NextPhase3Device(ZxnDmaNextUart, NextIm2Uart):
    pass


def compile_c_driver(target, clib, c_source, asm_file):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "app.c").write_text(c_source)
        cmd = [
            "zcc", f"+{target}", "-vn", f"-clib={clib}", "-startup=31",
            f"-pragma-define:CRT_ORG_CODE={ORG:#x}", "-m",
            f"-I{BINDINGS.as_posix()}",
            f"-Ca-I{SRC.as_posix()}",
            f"-Ca-I{BINDINGS.as_posix()}",
            "app.c", asm_file.as_posix(), "-o", "app",
        ]
        done = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
        if done.returncode or done.stdout or done.stderr:
            raise AssertionError(f"{' '.join(cmd)}:\n{done.stdout}{done.stderr}")
        code = (tmp / "app_CODE.bin").read_bytes()
        symbols = {
            name: int(value, 16)
            for name, value in re.findall(
                r"^(\w+)\s+= \$([0-9A-F]+) ;", (tmp / "app.map").read_text(), re.M
            )
        }
        return {ORG: code}, symbols


class Z88dkBindings(unittest.TestCase):
    def test_divmmc_c_bindings_across_compilers(self):
        asm = BINDINGS / "uartzx_divmmc.asm"
        for clib in ("new", "sdcc_iy", "sdcc_ix"):
            with self.subTest(clib=clib):
                linked = compile_c_driver("zx", clib, DIVMMC_C, asm)
                uart = ZxUnoUart()
                d = Driver((), uart, linked=linked)
                uart.feed(b"\xDE")  # stale byte discarded by uartzx_init
                d.call("_test_divmmc_init_and_tx")
                self.assertEqual(d.m.hl, 0)
                self.assertEqual(
                    bytes(uart.sent),
                    b"\x00\xFFAT\r\n\x00\x41\x7F\x80\xFF\x0D",
                )

                uart.feed(b"\x00\xFF" + bytes(range(256)) + b"\x11\x22\x33")
                d.elapsed += 400
                d.call("_test_divmmc_scalar_rx", l=0x00)
                self.assertEqual(d.m.hl, 0)
                d.elapsed += 400
                d.call("_test_divmmc_scalar_rx", l=0xFF)
                self.assertEqual(d.m.hl, 0)
                d.elapsed += 400
                d.call("_test_divmmc_block")
                self.assertEqual(d.m.hl, 0)
                d.elapsed += 400
                d.call("_test_divmmc_raw_and_flush")
                self.assertEqual(d.m.hl, 0)
                rx_addr = linked[1]["_rx_buf"]
                self.assertEqual(
                    bytes(d.m.memory[rx_addr : rx_addr + 256]), bytes(range(256))
                )
                self.assertEqual(uart.errors, [])

                uart = ZxUnoUart()
                d = Driver((), uart, linked=linked)
                d.call("_test_divmmc_try_and_busy")
                self.assertEqual(d.m.hl, 0)
                uart.feed(b"\x5A")
                uart.busy_until = d.clock() + 1000
                d.call("_test_divmmc_try_busy_rx")
                self.assertEqual(d.m.hl, 0)
                d.elapsed += 400
                uart.busy_until = d.clock() + 100_000
                d.call("_test_divmmc_tx_fail_latch")
                self.assertEqual(d.m.hl, 0)
                uart = ZxUnoUart()
                d = Driver((), uart, linked=linked)
                d.call("uart_init")
                uart.feed(b"ABC")
                d.call("_test_divmmc_ring")
                self.assertEqual(d.m.hl, 0)
                self.assertEqual(uart.errors, [])

    def test_next_c_bindings_across_compilers(self):
        asm = BINDINGS / "uartzx_next.asm"
        for clib in ("new", "sdcc_iy"):
            with self.subTest(clib=clib):
                linked = compile_c_driver("zxn", clib, NEXT_C, asm)
                uart = NextPhase3Device()
                uart.timing = 7
                d = Driver((), uart, linked=linked)
                uart.memory = d.m.memory
                uart.feed(b"stale")
                d.call("_test_next_init_and_tx")
                self.assertEqual(d.m.hl, 0)
                uart.feed(b"\x00\xFF" + bytes(range(256)) + b"\x33\x44")
                d.call("_test_next_rx")
                self.assertEqual(d.m.hl, 0)
                self.assertEqual(uart.divisors[0], 14)
                self.assertEqual(
                    bytes(uart.sent),
                    b"\x00AT\r\n\x10\x20\x30\x40\x50\x60\x70\x80",
                )
                self.assertEqual(uart.frame, [0x98, 0x18, 0x38, 0x18])
                self.assertEqual(uart.errors, [])

                uart.feed([None, 0x7A])
                d.call("_test_next_errors_and_recovery")
                self.assertEqual(d.m.hl, 0)
                self.assertEqual(d.byte("uart_rx_errors"), 0)

                uart.tx_stuck = True
                d.call("_test_next_try_busy")
                self.assertEqual(d.m.hl, 0)
                uart.tx_stuck = False
                uart.stick_at = len(uart.sent) + 2
                d.call("_test_next_partial_block_and_fail")
                self.assertEqual(d.m.hl, 0)

                d.call("uart_init")
                d.elapsed += 100_000
                d.m.iff1 = d.m.iff2 = True
                d.call("_test_next_reset_and_idle")
                self.assertEqual(d.m.hl, 1)
                self.assertEqual([v for _, v in uart.reset], [0x80, 0x00, 0x80, 0x00])
                d.call("uart_init")
                uart.feed(bytes(0x80 + i for i in range(20)))
                d.call("_test_next_ring_wraparound")
                self.assertEqual(d.m.hl, 0)

                d.call("uart_init")
                uart.feed(bytes((i * 5 + 3) & 0xFF for i in range(400)))
                d.call("_test_next_phase3_dma_and_im2")
                self.assertEqual(d.m.hl, 0)
                self.assertEqual(uart.int_en_2, 0x54)
                self.assertIn("_uartzx_im2_rx_isr", linked[1])
                self.assertEqual(uart.errors, [])


if __name__ == "__main__":
    unittest.main()

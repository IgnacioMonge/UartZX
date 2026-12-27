"""The z88dk libraries link only the modules a program references.

Each backend's module list (bindings/z88dk/uartzx_<backend>.lst) is built into
a library with the documented command. An assembly caller and a C program then
link against it: what they do not call must not be in the binary.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from ay_model import T_3_5, AyUart
from harness import ORG, ROOT, Driver
from test_divmmc import ZxUnoUart
from test_modularity import BSS, CORE, STATE
from test_next import NextUart

BINDINGS = ROOT / "bindings" / "z88dk"
SRC = ROOT / "src"
MAP = re.compile(r"^(\w+)\s+= \$([0-9A-F]+) ;", re.M)

C_PROGRAM = """
#include <stdint.h>
#include "uartzx.h"

uint8_t buf[8];

int main(void) { return 0; }

uint16_t test_duplex(void) {
    uartzx_init();
    if (uartzx_write(0x41u) != 0u) return 1;
    if (uartzx_write_string("T\\r") != 0u) return 2;
    if (uartzx_tx_failed() != 0u) return 3;
    return 0u;
}

int16_t test_read(void) { return uartzx_read(); }
"""
# Wrappers and leaves test_duplex and test_read never reference.
ABSENT = ("_uartzx_flush", "uart_flush", "_uartzx_ready", "uart_ready", "_uartzx_read_block",
          "uart_read_block", "uart_write_block", "_uartzx_ring_pop", "uart_ring_pop",
          "uart_ring_head", "_uartzx_read_raw", "_uartzx_try_write")
AY_PROGRAM = C_PROGRAM + """
uint16_t test_ay_rest(void) {
    uint16_t got;

    if (uartzx_ready() != 0u) return 1;
    got = uartzx_read_block(buf, 8u);
    if (got != 3u || buf[0] != 0x31u || buf[2] != 0x33u) return 2;
    if (uartzx_try_write(0x5Au) != UARTZX_TX_OK) return 3;
    if (uartzx_write_block(buf, 2u) != 2u) return 4;
    if (uartzx_rx_errors() != 0u || uartzx_flush() != 0u) return 5;
    if (uartzx_read_raw() != UARTZX_NO_BYTE) return 6;
    uartzx_init_keep_mixer();
    return 0u;
}
"""


def run(tmp, *cmd):
    done = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
    if done.returncode or done.stdout or done.stderr:
        raise AssertionError(f"{' '.join(map(str, cmd))}:\n{done.stdout}{done.stderr}")


def modules(backend, suffix):
    text = (BINDINGS / f"uartzx_{backend}.{suffix}").read_text()
    return re.findall(r"lib/\w+\.asm", text)


def library(tmp, backend):
    """The documented build: objects and library outside the source tree."""
    run(tmp, "z88dk-z80asm", f"-I{SRC}", f"-I{BINDINGS}", f"-O{tmp / 'obj'}",
        f"-x{tmp / ('uartzx_' + backend + '.lib')}", f"@{BINDINGS / ('uartzx_' + backend + '.lst')}")


def compile_c(tmp, target, source, *link, clib="sdcc_iy"):
    (tmp / "app.c").write_text(source)
    run(tmp, "zcc", f"+{target}", "-vn", f"-clib={clib}", "-startup=31",
        f"-pragma-define:CRT_ORG_CODE={ORG:#x}", "-m", f"-I{BINDINGS}", "app.c", *link, "-o", "app")
    code = (tmp / "app_CODE.bin").read_bytes()
    symbols = {name: int(value, 16) for name, value in MAP.findall((tmp / "app.map").read_text())}
    return {ORG: code}, symbols


class Z88dkLibrary(unittest.TestCase):
    def test_whole_objects_include_every_listed_module(self):
        for backend in CORE:
            listed = modules(backend, "lst")
            self.assertEqual(modules(backend, "asm"), listed)
            self.assertEqual(len(set(listed)), len(listed))
            for module in listed:
                self.assertTrue((BINDINGS / module).is_file(), module)
        on_disk = {f"lib/{path.name}" for path in (BINDINGS / "lib").glob("*.asm")}
        self.assertEqual(on_disk, {m for backend in CORE for m in modules(backend, "lst")})

    def test_assembly_caller_links_only_the_core(self):
        for backend in CORE:
            with self.subTest(backend=backend), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                library(tmp, backend)
                (tmp / "caller.asm").write_text(
                    f"SECTION code_user\nORG {ORG}\n"
                    "EXTERN uart_init, uart_read, uart_write\n"
                    "call uart_init\ncall uart_read\ncall uart_write\nret\n"
                    f"SECTION bss_user\nORG {BSS}\n"
                )
                run(tmp, "z88dk-z80asm", "-b", "-m", "-split-bin", "-o=linked.bin",
                    f"-L{tmp}", f"-luartzx_{backend}", "caller.asm")
                # The caller costs 10 bytes; the rest is exactly the minimal core.
                self.assertEqual(len((tmp / "linked_code_user.bin").read_bytes()), CORE[backend] + 10)
                self.assertEqual(len((tmp / "linked_bss_user.bin").read_bytes()), STATE[backend])

    def test_next_leaves_and_constants_reach_an_assembly_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            library(tmp, "next")
            (tmp / "caller.asm").write_text(
                f'INCLUDE "lib/uartzx_syms.inc"\nSECTION code_user\nORG {ORG}\n'
                "call uart_read_near_full\nld bc, UART_DMA_RX_MAX\nld a, NEXTREG_INT_STAT_2\n"
                f'INCLUDE "{ROOT / "examples" / "next_im2_rx.inc"}"\n'
                f"SECTION bss_user\nORG {BSS}\n"
            )
            run(tmp, "z88dk-z80asm", "-b", "-m", "-split-bin", "-o=linked.bin", f"-I{BINDINGS}",
                f"-L{tmp}", "-luartzx_next", "caller.asm")
            symbols = {name for name, _ in MAP.findall((tmp / "linked.map").read_text())}
            self.assertLessEqual({"uart_read_near_full", "uart_im2_rx_isr", "uart_ring_drain_fast"}, symbols)

    def test_c_program_links_only_what_it_calls(self):
        for backend, target, device in (("divmmc", "zx", ZxUnoUart), ("next", "zxn", NextUart)):
            with self.subTest(backend=backend), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                library(tmp, backend)
                linked = compile_c(tmp, target, C_PROGRAM, f"-L{tmp}", f"-luartzx_{backend}")
                whole = compile_c(tmp, target, C_PROGRAM, f"-Ca-I{SRC}", f"-Ca-I{BINDINGS}",
                                  BINDINGS / f"uartzx_{backend}.asm")
                for name in ABSENT:
                    self.assertNotIn(name, linked[1])
                    self.assertIn(name, whole[1])
                saved = len(whole[0][ORG]) - len(linked[0][ORG])
                self.assertGreater(saved, {"divmmc": 300, "next": 1000}[backend])
                uart = device()
                d = Driver((), uart, linked=linked)
                d.call("_test_duplex")
                self.assertEqual((d.m.hl, bytes(uart.sent)), (0, b"AT\r"))
                uart.feed(b"\x80")
                d.elapsed += 1000
                d.call("_test_read")
                self.assertEqual(d.m.hl, 0x80)
                d.call("_test_read")
                self.assertEqual(d.m.hl, 0xFFFF)
                self.assertEqual(uart.errors, [])

    def test_ay_c_binding(self):
        for clib in ("sdcc_iy", "sdcc_ix", "new"):
            with self.subTest(clib=clib), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                library(tmp, "ay")
                linked = compile_c(tmp, "zx", AY_PROGRAM, f"-L{tmp}", "-luartzx_ay", clib=clib)
                for name in ("uart_esp_set_9600", "_uartzx_ring_pop", "uart_ring_head", "_uartzx_ring_drain"):
                    self.assertNotIn(name, linked[1])
                # The whole object assembles and links too: no module clashes with another.
                whole = compile_c(tmp, "zx", AY_PROGRAM, f"-Ca-I{SRC}", f"-Ca-I{BINDINGS}",
                                  BINDINGS / "uartzx_ay.asm", clib=clib)
                for name in ("uart_esp_set_9600", "_uartzx_esp_set_9600", "_uartzx_init_keep_mixer"):
                    self.assertIn(name, whole[1])
                self.assertLess(linked[1]["uart_init"], 0xC000)  # timed code in uncontended memory
                uart = AyUart()
                d = Driver((), uart, linked=linked)
                uart.interrupts = lambda: d.m.iff1
                d.call("_test_duplex")
                self.assertEqual((d.m.hl, uart.sent(T_3_5)), (0, b"AT\r"))
                uart.feed(b"\x80")
                d.call("_test_read")
                self.assertEqual(d.m.hl, 0x80)
                d.call("_test_read")
                self.assertEqual(d.m.hl, 0xFFFF)
                uart.feed(b"123")
                d.call("_test_ay_rest")
                self.assertEqual((d.m.hl, uart.sent(T_3_5)), (0, b"AT\rZ12"))
                self.assertEqual((uart.regs[7] & 0x40, uart.errors), (0x40, []))


if __name__ == "__main__":
    unittest.main()

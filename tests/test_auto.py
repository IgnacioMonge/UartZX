"""<backend>_auto.inc (sjasmplus IFUSED) assembles exactly the leaves a program references.

Each case names the entry points a program uses and the leaves that selection
must produce, in the order of the auto file. The image must equal the same
leaves included by hand, wherever the references are and inside a MODULE too.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from harness import ORG, source

CASES = {
    "next": (
        ((), ("next_core.inc",)),
        (("uart_ready", "uart_flush"), ("next_core.inc", "next_ready.inc", "next_flush.inc")),
        (("uart_im2_rx_isr", "uart_ring_init", "uart_ring_pop"),
         ("next_core.inc", "next_im2_ring.inc", "next_ring256_fast.inc", "ring256_init.inc",
          "ring256_free.inc", "ring256_pop.inc", "next_read_block_now.inc")),
        (("uart_im2_disable",),
         ("next_core.inc", "next_im2_ring.inc", "next_ring256_fast.inc", "ring256_free.inc",
          "next_read_block_now.inc")),
        (("uart_ring_clear", "uart_ring_read", "uart_ring_drain"),
         ("next_core.inc", "ring256_drain.inc", "ring256_read.inc", "ring256_init.inc",
          "ring256_used.inc", "ring256_free.inc")),
        (("uart_esp_reset_assert",), ("next_core.inc", "next_reset.inc")),
        (("uart_esp_reset", "uart_esp_reset_release"), ("next_core.inc", "next_esp_reset.inc")),
        (("uart_write_string", "uart_flow_disable", "uart_baud_460800", "uart_baud_khz_2000000"),
         ("next_core.inc", "send_string.inc", "next_flow.inc", "next_baud_460800.inc",
          "next_baud_khz.inc")),
        (("uart_dma_read_block", "uart_write_block_fast", "uart_write_block", "uart_read_block",
          "uart_flush_budget", "uart_try_write", "uart_tx_idle", "uart_baud_2000000"),
         ("next_core.inc", "next_dma_block.inc", "next_write_block.inc", "send_block.inc",
          "next_read_block.inc", "next_flush_budget.inc", "next_try_write.inc",
          "next_tx_idle.inc", "next_baud_2000000.inc")),
    ),
    "divmmc": (
        ((), ("divmmc_fast_open.inc", "divmmc_tx_fail.inc")),
        (("uart_write",), ("divmmc_fast_open.inc", "divmmc_tx_fail.inc", "divmmc_write.inc")),
        (("uart_write_string", "uart_ready"),
         ("divmmc_fast_open.inc", "divmmc_tx_fail.inc", "send_string.inc", "divmmc_write.inc",
          "divmmc_ready.inc")),
        (("uart_try_write_fast", "uart_read_block", "uart_flush", "uart_ring_push"),
         ("divmmc_fast_open.inc", "divmmc_tx_fail.inc", "divmmc_try_write_fast.inc",
          "ring256_push.inc", "divmmc_read_block.inc", "divmmc_flush.inc")),
    ),
    "ay": (
        ((), ("ay_core.inc",)),
        (("uart_init_keep_mixer", "uart_esp_set_9600", "uart_write_block"),
         ("ay_init_keep_mixer.inc", "ay_core.inc", "ay_speed.inc", "send_block.inc")),
        (("uart_flush", "uart_read_block", "uart_ready", "uart_ring_drain"),
         ("ay_core.inc", "ring256_drain.inc", "ring256_free.inc", "ay_flush.inc",
          "ay_read_block.inc", "ay_ready.inc")),
    ),
}
ENTRY = re.compile(r"^(?:Uart\.)?(uart_\w+): EQU", re.M)


def build(tmp, name, lines):
    (tmp / f"{name}.asm").write_text("\n".join(lines) + "\n")
    done = subprocess.run(
        ["sjasmplus", "--nologo", "--msg=war", f"--raw={name}.bin", f"--sym={name}.sym", f"{name}.asm"],
        cwd=tmp, capture_output=True, text=True,
    )  # fmt: skip
    if done.returncode or done.stdout or done.stderr:
        raise AssertionError(f"sjasmplus {name}:\n{done.stdout}{done.stderr}")
    labels = set(ENTRY.findall((tmp / f"{name}.sym").read_text()))
    return (tmp / f"{name}.bin").read_bytes(), labels


class Auto(unittest.TestCase):
    def test_selection_equals_the_leaves_included_by_hand(self):
        for backend, cases in CASES.items():
            auto = [f'    include "{source(backend + "_auto.inc")}"']
            state = [f'    include "{source(name)}"' for name in (backend + "_vars.inc", "ring256_vars.inc")]
            for used, leaves in cases:
                with self.subTest(backend=backend, used=used), tempfile.TemporaryDirectory() as tmp:
                    tmp = Path(tmp)
                    names = ("uart_init",) + used
                    use = ["    dw " + ", ".join(names)]
                    hand = [f'    include "{source(leaf)}"' for leaf in leaves]
                    org = [f"    org {ORG}"]
                    want, labels = build(tmp, "hand", org + use + hand + state)
                    self.assertEqual(build(tmp, "before", org + use + auto + state), (want, labels))
                    # References that follow the include select the same code.
                    image, found = build(tmp, "after", org + auto + state + use)
                    self.assertEqual((len(image), found), (len(want), labels))
                    # Inside a MODULE the references of that module count.
                    module = org + ["    dw " + ", ".join("Uart." + name for name in names)]
                    module += ["    module Uart"] + auto + state + ["    endmodule"]
                    self.assertEqual(build(tmp, "module", module), (want, labels))


if __name__ == "__main__":
    unittest.main()

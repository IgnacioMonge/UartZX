; divMMC / ZX-Uno driver that sizes itself. sjasmplus only.
;
;     include "UartZX/src/divmmc_auto.inc"
;
; assembles the fast core with the default failure destination (uart_init,
; uart_read, uart_read_raw, uart_write_fast) and, of everything else, only
; what the program references: the A-input uart_write adapter included. See
; next_auto.inc for how IFUSED selects, and each leaf for its contract.
; State is not included: put divmmc_vars.inc, and ring256_vars.inc when the
; ring is used, in RAM. A program with its own uart_tx_fail selects
; divmmc_fast.inc by hand instead. z88dk-z80asm: the library of bindings/z88dk.

    include "divmmc_fast_open.inc"
    include "divmmc_tx_fail.inc"        ; at once: the open core runs into it

    IFUSED uart_try_write_fast
        include "divmmc_try_write_fast.inc"
    ENDIF

    include "common_auto.inc"

    IFUSED uart_write
        include "divmmc_write.inc"
    ENDIF
    IFUSED uart_read_block
        include "divmmc_read_block.inc"
    ENDIF
    IFUSED uart_ready
        include "divmmc_ready.inc"
    ENDIF
    IFUSED uart_flush
        include "divmmc_flush.inc"
    ENDIF

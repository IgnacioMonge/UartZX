; Optional divMMC / ZX-Uno TX attempt. Include after divmmc_fast.inc, the
; compatible core or the full driver. With divmmc_fast_open.inc place its
; failure destination first. Uses the existing uart_tx_failed byte.
; L = byte. CF=0 accepted. CF=1 unsent: a zero latch means busy, a nonzero
; latch means a previous failure. Busy leaves the latch clear for a retry.
; Clobbers AF/BC. Preserves DE/HL, IX/IY, alternate registers and IFF.
; Entry to RET: ready 137 T, busy 102 T, latched 32 T. No internal stack.

uart_try_write_fast:
    ld a, (uart_tx_failed)
    or a
    scf
    ret nz                      ; preserve the failure and leave the ports alone
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b
    in a, (c)                   ; status only, RX stays pending
    and UART_BYTE_SENDING
    jp z, uart_write_send       ; shared data-port write from L, CF=0
    scf
    ret

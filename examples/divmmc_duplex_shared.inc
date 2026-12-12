; Alternative to divmmc_duplex.inc for sustained simultaneous traffic.
; Include just one version after divmmc_try_write_fast.inc. Same entry and
; contract: HL/B = TX pointer/count, DE/C = RX pointer/room (0..255).
; CF=1 leaves the unsent suffix in HL/B. Check uart_tx_failed before retry.
; Both buffers advance independently. RX may continue after the last TX.
; Exclusive UART access and ESP CTS required. Any ISR using ZXUNO_ADDR
; must restore the selection. Benchmark with your ESP: phase matters.
;
; One clean, ready sample lets us select DATA once for both IN and OUT.
; If RX has no room, leave the byte held and use the normal TX-only path.

divmmc_duplex_send:
    ld a, b
    or a
    ret z
    ld a, (uart_tx_failed)
    or a
    scf
    ret nz
divmmc_duplex_next:
    push hl
    ld l, (hl)
    ld h, 16                    ; attempts left for this byte
divmmc_duplex_attempt:
    ld a, c
    or a
    jr z, divmmc_duplex_tx_only
    push bc
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b
    in a, (c)
    rlca
    rlca                        ; S from IN = RX pending, CF = TX busy
    jp p, divmmc_duplex_no_rx
    dec b
    ld a, UART_DATA_REG
    out (c), a
    inc b
    in a, (c)                   ; CF still says whether this same port may take TX
    jr c, divmmc_duplex_store
    out (c), l
divmmc_duplex_store:
    pop bc
    ld (de), a
    inc de
    dec c
    jr c, divmmc_duplex_retry   ; POP, INC DE and DEC C preserve the busy bit
divmmc_duplex_accepted:
    pop hl
    inc hl
    djnz divmmc_duplex_next
    ret

divmmc_duplex_tx_only:
    push bc
    call uart_try_write_fast
    pop bc
    jr nc, divmmc_duplex_accepted
    dec h
    jr nz, divmmc_duplex_tx_only
    jr divmmc_duplex_unsent

divmmc_duplex_no_rx:
    jr c, divmmc_duplex_busy
    dec b
    ld a, UART_DATA_REG
    out (c), a
    inc b
    out (c), l
    pop bc
    jr divmmc_duplex_accepted
divmmc_duplex_busy:
    pop bc
divmmc_duplex_retry:
    dec h
    jp z, divmmc_duplex_unsent  ; keep the last busy sample beyond 1 byte at 28 MHz
    ld a, (uart_tx_failed)
    or a
    jr z, divmmc_duplex_attempt
divmmc_duplex_unsent:
    pop hl
    scf
    ret

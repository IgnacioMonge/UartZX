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
    ld h, 16                    ; status samples left for this TX byte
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

divmmc_duplex_pair:
    dec b
    ld a, UART_DATA_REG
    out (c), a
    inc b
    in a, (c)                   ; CF still says whether this same port may take TX
    jr c, divmmc_duplex_rxonly
    out (c), l
    pop bc
    ld (de), a
    inc de
    dec c

divmmc_duplex_accepted:
    pop hl
    inc hl
    djnz divmmc_duplex_next
    ret

divmmc_duplex_rxonly:
    pop bc
    ld (de), a
    inc de
    dec c
    dec h
    jr z, divmmc_duplex_unsent
    ; RX just released CTS. Give TX one try before looking for another byte.
divmmc_duplex_tx_only:
    push bc
    call uart_try_write_fast
    pop bc
    jp nc, divmmc_duplex_accepted
    dec h
    jr nz, divmmc_duplex_attempt
    jr divmmc_duplex_unsent

divmmc_duplex_no_rx:
    jr c, divmmc_duplex_busy
    ; Only our OUT can start TX. Spend up to two remaining samples on late RX.
    ; DEC H and IN preserve the clear carry from the TX-ready sample.
    dec h
    jr z, divmmc_duplex_commit
    in a, (c)
    jp m, divmmc_duplex_pair
    dec h
    jr z, divmmc_duplex_commit
    in a, (c)
    jp m, divmmc_duplex_pair
divmmc_duplex_commit:
    call uart_write_send
    pop bc
    jr divmmc_duplex_accepted

divmmc_duplex_busy:
    pop bc
    dec h
    jp z, divmmc_duplex_unsent  ; keep the last busy sample beyond 1 byte at 28 MHz
    ld a, (uart_tx_failed)
    or a
    jr z, divmmc_duplex_attempt
divmmc_duplex_unsent:
    pop hl
    scf
    ret

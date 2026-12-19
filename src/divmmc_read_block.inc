; Optional divmmc uart_read_block; include after divmmc_core.inc.
; No extra state. Contract and constants: divmmc_core.inc.

uart_read_block:
    ld d, b                     ; D = room
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b
    or a                        ; empty return needs CF=0
    in e, (c)                   ; S = RX ready, A keeps the selector
    ret p
    dec b
    dec a                       ; UART_DATA_REG = UART_STAT_REG - 1
    out (c), a
    inc b
    ini                         ; store, advance HL, restore BC = ZXUNO_ADDR
uart_read_block_status:
    inc a                       ; INI keeps A, restore UART_STAT_REG
    out (c), a
    inc b
    dec d
    scf                         ; INI leaves CF undefined on real hardware
    ret z                       ; no stack traffic for one byte
    push de                     ; save room only when another byte fits
    ; Keep the data selector in A while D samples status. Two initial
    ; polls align the loop with 304..312 T arrivals on Classic.
    dec a
    or a                        ; IN and DEC preserve CF=0 on timeout
    ld e, UART_IDLE_POLLS * 4 / 6 + 1 ; 2 + 5 x 6 = 32 polls
    jr uart_read_block_first
uart_read_block_poll:
    in d, (c)
    jp m, uart_read_block_byte
    in d, (c)
    jp m, uart_read_block_byte
    in d, (c)
    jp m, uart_read_block_byte
    in d, (c)
    jp m, uart_read_block_byte
uart_read_block_first:
    in d, (c)
    jp m, uart_read_block_byte
    in d, (c)
    jp m, uart_read_block_byte
    dec e
    jp nz, uart_read_block_poll
    pop de
    ret
uart_read_block_byte:
    dec b
    out (c), a
    inc b
    ini
    pop de
    jr uart_read_block_status

; Optional divmmc uart_read_block; include after divmmc_core.inc.
; No extra state. Contract and constants: divmmc_core.inc.

uart_read_block:
    ld d, b                     ; D = room
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b                       ; status stays selected while polling
    in a, (c)
    add a, a
    ret nc                      ; nothing waiting
    push de                     ; keep remaining room while D selects data
    ld d, UART_DATA_REG
uart_read_block_byte:
    dec b
    out (c), d
    inc b
    ini                         ; store, HL+1, B back to ZXUNO_ADDR, release RTS
    pop de
    ld a, UART_STAT_REG
    out (c), a
    inc b
    dec d
    scf                         ; INI leaves CF undefined on real hardware
    ret z                       ; buffer full, CF=1
    push de
    ld de, UART_DATA_REG * 256 + UART_IDLE_POLLS
uart_read_block_poll:
    ; Keep the selector ready so RTS drops 43 T after a positive sample.
    in a, (c)
    jp m, uart_read_block_byte
    in a, (c)
    jp m, uart_read_block_byte
    in a, (c)
    jp m, uart_read_block_byte
    in a, (c)
    jp m, uart_read_block_byte
    dec e
    jr nz, uart_read_block_poll
    pop de
    or a                        ; IN preserves the carry from the last byte
    ret

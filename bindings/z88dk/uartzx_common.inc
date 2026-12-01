; Shared thin z88dk C ABI wrappers for divMMC and Next.
; Included inside SECTION code_user by uartzx_divmmc.asm and uartzx_next.asm.

    PUBLIC _uartzx_init, _uartzx_read, _uartzx_read_raw, _uartzx_ready
    PUBLIC _uartzx_flush, _uartzx_read_block, _uartzx_write_string, _uartzx_tx_failed
    PUBLIC _uartzx_ring_init, _uartzx_ring_clear, _uartzx_ring_used
    PUBLIC _uartzx_ring_free, _uartzx_ring_push, _uartzx_ring_pop

_uartzx_init EQU uart_init

_uartzx_read:
    call uart_read
    ld l, a
    ld h, 0                     ; preserves CF
    ret c
    ld hl, 0xFFFF
    ret

_uartzx_read_raw:
    call uart_read_raw
    ld l, a
    ld h, 0                     ; preserves CF
    ret c
    ld hl, 0xFFFF
    ret

_uartzx_ready:
    call uart_ready
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret

_uartzx_flush:
    call uart_flush
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret

_uartzx_read_block:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    ld a, b
    or c
    jr z, uartzx_rb_zero
    ld a, b
    or a
    jr z, uartzx_rb_call
    ld c, 0                     ; clamp room >= 256 to 256 (B = 0)
uartzx_rb_call:
    ld b, c
    push hl
    call uart_read_block
    pop de
    or a
    sbc hl, de
    ret
uartzx_rb_zero:
    ld h, b
    ld l, c
    ret

_uartzx_write_string:
    call uart_write_string
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret

_uartzx_tx_failed:
    ld a, (uart_tx_failed)
    ld l, a
    ld h, 0
    ret

_uartzx_ring_init:
    ld a, h
    jp uart_ring_init

_uartzx_ring_clear EQU uart_ring_clear

_uartzx_ring_used:
    call uart_ring_used
    ld l, a
    ld h, 0
    ret

_uartzx_ring_free:
    call uart_ring_free
    ld l, a
    ld h, 0
    ret

_uartzx_ring_push:
    ld a, l
    call uart_ring_push
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret

_uartzx_ring_pop:
    call uart_ring_pop
    ld l, a
    ld h, 0                     ; preserves CF
    ret c
    ld hl, 0xFFFF
    ret

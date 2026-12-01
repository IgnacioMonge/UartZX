; z88dk C binding object for ZX Spectrum Next.
; Includes all optional Next leaves and baud tables; copy and trim unused
; includes when targeting tighter memory budgets.

    SECTION code_user

    INCLUDE "next.inc"
    INCLUDE "next_read_block_now.inc"
    INCLUDE "next_write_block.inc"
    INCLUDE "next_try_write.inc"
    INCLUDE "next_flush_budget.inc"
    INCLUDE "next_tx_idle.inc"
    INCLUDE "next_flow.inc"
    INCLUDE "next_baud_9600.inc"
    INCLUDE "next_baud_57600.inc"
    INCLUDE "next_baud_230400.inc"
    INCLUDE "next_baud_1152000.inc"
    INCLUDE "next_baud_2000000.inc"
    INCLUDE "next_baud_khz.inc"
    INCLUDE "send.inc"
    INCLUDE "ring256.inc"
    INCLUDE "next_ring256_fast.inc"
    INCLUDE "next_dma_block.inc"
    INCLUDE "next_im2_ring.inc"
    INCLUDE "uartzx_common.inc"

    PUBLIC _uartzx_set_baud
    PUBLIC _uartzx_flow_enable, _uartzx_flow_disable
    PUBLIC _uartzx_im2_enable, _uartzx_im2_disable, _uartzx_im2_rx_isr
    PUBLIC _uartzx_esp_reset_assert, _uartzx_esp_reset_release, _uartzx_esp_reset
    PUBLIC _uartzx_baud_9600, _uartzx_baud_57600, _uartzx_baud_115200
    PUBLIC _uartzx_baud_230400, _uartzx_baud_1152000, _uartzx_baud_2000000
    PUBLIC _uartzx_baud_khz_1152000, _uartzx_baud_khz_2000000
    PUBLIC _uartzx_write, _uartzx_try_write, _uartzx_write_block
    PUBLIC _uartzx_rx_errors, _uartzx_read_block_now
    PUBLIC _uartzx_dma_read_block, _uartzx_dma_write_block
    PUBLIC _uartzx_flush_budget, _uartzx_tx_idle, _uartzx_ring_drain

_uartzx_set_baud EQU uart_set_baud
_uartzx_flow_enable EQU uart_flow_enable
_uartzx_flow_disable EQU uart_flow_disable
_uartzx_im2_disable EQU uart_im2_disable
_uartzx_im2_rx_isr EQU uart_im2_rx_isr
_uartzx_esp_reset_assert EQU uart_esp_reset_assert
_uartzx_esp_reset_release EQU uart_esp_reset_release
_uartzx_esp_reset EQU uart_esp_reset

_uartzx_baud_9600 EQU uart_baud_9600
_uartzx_baud_57600 EQU uart_baud_57600
_uartzx_baud_115200 EQU uart_baud_115200
_uartzx_baud_230400 EQU uart_baud_230400
_uartzx_baud_1152000 EQU uart_baud_1152000
_uartzx_baud_2000000 EQU uart_baud_2000000
_uartzx_baud_khz_1152000 EQU uart_baud_khz_1152000
_uartzx_baud_khz_2000000 EQU uart_baud_khz_2000000

_uartzx_write:
    ld a, l                     ; fastcall byte is in L
    call uart_write
    ld hl, 0
    ret nc
    inc l
    ret

_uartzx_try_write:
    ld a, l                     ; fastcall byte is in L
    call uart_try_write
    ld hl, 0                    ; preserves CF
    ret nc                      ; 0: accepted
    inc l
    ld a, (uart_tx_failed)
    or a
    ret z                       ; 1: TX FIFO full (retryable)
    inc l                       ; 2: previous failure latched
    ret

_uartzx_write_block:
    pop hl                      ; return address
    pop bc                      ; BC = len
    ex (sp), hl                 ; HL = buf, return address on SP
    push bc
    call uart_write_block_fast  ; BC = bytes remaining
    pop hl
    or a
    sbc hl, bc
    ret

_uartzx_rx_errors:
    ld a, (uart_rx_errors)
    ld l, a
    ld h, 0
    ret

_uartzx_read_block_now:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    ld a, b
    or c
    jr z, uartzx_rbn_zero
    ld a, b
    or a
    jr z, uartzx_rbn_call
    ld c, 0                     ; clamp room >= 256 to 256 (B = 0)
uartzx_rbn_call:
    ld b, c
    push hl
    call uart_read_block_now
    pop de
    or a
    sbc hl, de
    ret
uartzx_rbn_zero:
    ld h, b
    ld l, c
    ret

_uartzx_flush_budget:
    ex de, hl                   ; fastcall samples in HL -> DE
    call uart_flush_budget
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret

_uartzx_tx_idle:
    call uart_tx_idle
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret

_uartzx_ring_drain:
    ld b, l
    call uart_ring_drain_fast
    ld l, a
    ld h, 0
    ret

_uartzx_dma_read_block:
    pop hl                      ; return address
    pop bc                      ; BC = room
    ex (sp), hl                 ; HL = buf, return address on SP
    call uart_dma_read_block    ; BC = transferred (0..384)
    ld h, b
    ld l, c
    ret

_uartzx_dma_write_block:
    pop hl                      ; return address
    pop bc                      ; BC = len
    ex (sp), hl                 ; HL = src, return address on SP
    call uart_dma_write_block   ; BC = sent (0..64)
    ld h, b
    ld l, c
    ret

_uartzx_im2_enable:
    ld a, l
    jp uart_im2_enable

    SECTION bss_user

    INCLUDE "next_vars.inc"
    INCLUDE "ring256_vars.inc"

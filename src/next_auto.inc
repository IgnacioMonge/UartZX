; ZX Spectrum Next driver that sizes itself. sjasmplus only.
;
;     include "UartZX/src/next_auto.inc"
;
; assembles next_core.inc and, of every optional leaf, only those whose entry
; points the program references: IFUSED sees a reference anywhere in the
; source, before or after this line, and inside a MODULE it sees those of
; that module. The bytes are those of the same leaves included by hand in
; this order; contracts and costs are in each leaf.
;
; State is not included: put next_vars.inc, and ring256_vars.inc when the
; ring is used, in RAM. z88dk-z80asm has no IFUSED: build the library of
; bindings/z88dk, whose linker makes the same selection.
;
; Dependents come before the leaves they call, so a single pass over this
; file sees every reference. Keep that order when adding a leaf.

    include "next_core.inc"

uartzx_auto_im2 = 0
    IFUSED uart_im2_rx_isr
uartzx_auto_im2 = 1
    ENDIF
    IFUSED uart_im2_enable
uartzx_auto_im2 = 1
    ENDIF
    IFUSED uart_im2_disable
uartzx_auto_im2 = 1
    ENDIF
    IF uartzx_auto_im2
        include "next_im2_ring.inc"
    ENDIF
    IFUSED uart_ring_drain_fast
        include "next_ring256_fast.inc"
    ENDIF
    IFUSED uart_dma_read_block
        include "next_dma_block.inc"
    ENDIF
    IFUSED uart_write_block_fast
        include "next_write_block.inc"
    ENDIF

    include "common_auto.inc"

    IFUSED uart_read_block_now
        include "next_read_block_now.inc"
    ENDIF
    IFUSED uart_read_near_full
        include "next_read_near_full.inc"
    ENDIF
    IFUSED uart_read_block
        include "next_read_block.inc"
    ENDIF
    IFUSED uart_ready
        include "next_ready.inc"
    ENDIF
    IFUSED uart_flush
        include "next_flush.inc"
    ENDIF
    IFUSED uart_flush_budget
        include "next_flush_budget.inc"
    ENDIF
    IFUSED uart_try_write
        include "next_try_write.inc"
    ENDIF
    IFUSED uart_tx_idle
        include "next_tx_idle.inc"
    ENDIF
uartzx_auto_flow = 0
    IFUSED uart_flow_enable
uartzx_auto_flow = 1
    ENDIF
    IFUSED uart_flow_disable
uartzx_auto_flow = 1
    ENDIF
    IF uartzx_auto_flow
        include "next_flow.inc"
    ENDIF
; The frame-wait reset contains the two bare controls.
uartzx_auto_reset = 0
    IFUSED uart_esp_reset_assert
uartzx_auto_reset = 1
    ENDIF
    IFUSED uart_esp_reset_release
uartzx_auto_reset = 1
    ENDIF
    IFUSED uart_esp_reset
        include "next_esp_reset.inc"
    ELSE
        IF uartzx_auto_reset
            include "next_reset.inc"
        ENDIF
    ENDIF

    IFUSED uart_baud_9600
        include "next_baud_9600.inc"
    ENDIF
    IFUSED uart_baud_19200
        include "next_baud_19200.inc"
    ENDIF
    IFUSED uart_baud_38400
        include "next_baud_38400.inc"
    ENDIF
    IFUSED uart_baud_57600
        include "next_baud_57600.inc"
    ENDIF
    IFUSED uart_baud_230400
        include "next_baud_230400.inc"
    ENDIF
    IFUSED uart_baud_460800
        include "next_baud_460800.inc"
    ENDIF
    IFUSED uart_baud_576000
        include "next_baud_576000.inc"
    ENDIF
    IFUSED uart_baud_921600
        include "next_baud_921600.inc"
    ENDIF
    IFUSED uart_baud_1152000
        include "next_baud_1152000.inc"
    ENDIF
    IFUSED uart_baud_2000000
        include "next_baud_2000000.inc"
    ENDIF
uartzx_auto_khz = 0
    IFUSED uart_baud_khz_1152000
uartzx_auto_khz = 1
    ENDIF
    IFUSED uart_baud_khz_2000000
uartzx_auto_khz = 1
    ENDIF
    IF uartzx_auto_khz
        include "next_baud_khz.inc"
    ENDIF

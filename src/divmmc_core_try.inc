; divMMC / ZX-Uno core without the blocking writer, for consumers whose
; single-byte TX is uart_try_write_fast (divmmc_try_write_fast.inc). Needs
; uart_tx_failed storage; it never calls uart_tx_fail.
;
; The code is that of divmmc_fast.inc, which documents every contract, minus
; uart_write_fast: only its send epilogue remains, for
; divmmc_try_write_fast.inc. A test holds the shared bytes alike. Leaves that
; call uart_write (divmmc_write.inc, send.inc and its parts) need the blocking
; writer. This file includes no other, so it builds without an include path.
; An interrupt handler using any ZX-Uno indexed register must restore the
; previous 0xFC3B selection before returning.

; ZX-Uno compatible register interface. With C = 0x3B the two ports differ
; only in B: INC B / DEC B switch between them.
UART_DATA_REG       EQU 0xC6
UART_STAT_REG       EQU 0xC7
UART_BYTE_RECEIVED  EQU 0x80
UART_BYTE_SENDING   EQU 0x40
ZXUNO_ADDR          EQU 0xFC3B
ZXUNO_REG           EQU 0xFD3B

; Reads made by uart_flush (15 to 21 ms at 3.5 MHz).
UART_FLUSH_POLLS    EQU 512
; uart_read_block budgets four status samples per unit (32 in total,
; about three byte times at 3.5 MHz and 115200 baud).
; A longer gap ends the block. The caller can resume at the next byte.
UART_IDLE_POLLS     EQU 8

uart_init:
    xor a
    ld (uart_tx_failed), a
; Falls into uart_read: a stale byte is read, which releases RTS.

; This UART reports no receive errors: the raw read is the read.
uart_read_raw:
uart_read:
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b
    in a, (c)
    add a, a                    ; RX-ready -> CF
    ret nc
uart_read_sampled:              ; held byte confirmed, sole RX reader, BC=ZXUNO_REG
    dec b
    ld a, UART_DATA_REG
    out (c), a
    inc b
    in a, (c)                   ; IN, OUT, INC and DEC keep CF
    ret

uart_write_send:
    dec b
    ld a, UART_DATA_REG
    out (c), a
    inc b
    out (c), l
    ret                         ; CF stays clear from the TX-ready check

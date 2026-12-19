; Next UART divisors for 2000000 baud, indexed by NextReg 0x11 (video timing).
; Index 7 (27 MHz) gives 1928571 baud, 3.57 % slow. Use the actual
; NextReg 0x11 readback. HDMI can also use timing 0 or 1.
; VGA timings 4 and 6 are 3.13 % and 2.94 % slow. next_baud_khz.inc gives
; the effective rates for all eight timings when configuring the ESP.
;     ld hl, uart_baud_2000000
;     call uart_set_baud
uart_baud_2000000:
    defw 14, 14, 15, 15, 16, 16, 17, 14

; AY bit-banged UART driver, optional part: switch the ESP to 9600 baud.
; Include after ay.inc, only if the application calls it.
;
;   uart_esp_set_9600  Send CR LF "AT+UART_DEF=9600,8,1,0,2" CR LF at 115200
;                      baud, the rate an ESP has from the factory. Call it
;                      after uart_init, with the ESP already booted. Returns
;                      with interrupts enabled. Destroys A, BC, E, HL.
;
; AT+UART_DEF is the persistent form: the ESP stores it in flash and keeps
; 9600 baud with CTS flow control for everything that uses it afterwards,
; other interfaces included. An ESP already at 9600 receives the burst as
; garbage: wait for its answer and call uart_flush before the first command,
; and expect that command to fail if the garbage is still in its line.
;
; A bit lasts 30 T-states, which is 116,667 baud at 3.5 MHz (1.3 % fast) and
; 118,230 at 3.5469 MHz (2.6 % fast). The loop cannot be a counted one: the
; nine timed bits of each character are written out, and only the stop bit,
; which may be any length, carries the loop. OUTI lowers B, so every bit
; puts it back and all of them use the same port address. INC B leaves Z
; clear, so the two RET Z never return: they are 5 T-states of delay each.
;
; The ten port values of a character are not stored: during the stop bit of
; the previous one they are built on the stack from the command text, and
; the timed OUTIs read them from there. That takes 12 bytes of stack and
; makes the whole call about 22,000 T-states with interrupts off (6.2 ms at
; 3.5 MHz), against 280 bytes of table.

uart_esp_set_9600:
    ld bc, UART_AY_REGISTER
    ld a, UART_AY_PORT_A
    di
    out (c), a
    ld hl, uart_speed_command
uart_esp_set_9600_char:
    ld a, (hl)
    or a
    jr z, uart_esp_set_9600_done
    inc hl
    push hl
    ld c, a                     ; the character: its bits leave from bit 7
    ld b, 5                     ; five pairs of port values, last pair first
    scf                         ; the stop bit
uart_esp_set_9600_pair:
    sbc a, a                    ; CF=1: 0xFF, CF=0: 0x00
    or 0xF7
    dec a                       ; 0xFE = TX high, 0xF6 = TX low; CTS stays high
    ld h, a
    sla c                       ; after the eighth data bit, zeros: the start bit
    sbc a, a
    or 0xF7
    dec a
    ld l, a
    push hl                     ; L is sent before H
    sla c
    djnz uart_esp_set_9600_pair
    ld h, b
    ld l, b
    add hl, sp                  ; HL = start bit, eight data bits, stop bit
    ld bc, UART_AY_DATA
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi
    inc b
    ret z
    ret z
    outi                        ; the stop bit
    ld sp, hl                   ; drop the ten values
    pop hl
    jr uart_esp_set_9600_char
uart_esp_set_9600_done:
    ei
    ret

uart_speed_command:
    defb 13, 10, "AT+UART_DEF=9600,8,1,0,2", 13, 10, 0

; One 48K snapshot, one A/B comparison. Build with tools/divmmc_ab.py.
    DEVICE ZXSPECTRUM48
    ORG 0x8000
entry:
    di
    ld sp, 0xfee0
    ld a, 0xf1
    ld i, a
    im 2
    ei
    ld hl, 0x4000
    ld de, 0x4001
    ld bc, 6143
    ld (hl), 0
    ldir
    ld hl, 0x5800
    ld de, 0x5801
    ld bc, 767
    ld (hl), 7
    ldir
    ld hl, title
    ld de, 0x4000
    call print
    ld hl, label_a
    ld de, 0x4060
    call print
    ld hl, label_b
    ld de, 0x4080
    call print
    ld hl, stage_wifi
    call stage
    call run
    push af
    call cleanup
    jr nc, cleaned
    pop af
    jr c, finish_failed         ; keep the original failing stage on screen
    ld hl, stage_cleanup
    call stage
    scf
    jr finish_failed
cleaned:
    pop af
    ld hl, passed
    ld a, 4
    jr nc, finish
finish_failed:
    ld hl, failed
    ld a, 2
finish:
    out (0xfe), a
    ld de, 0x40e0
    call print
idle:
    halt
    jr idle

run:
    call uart_init
    call uart_flush
    ld hl, at
    call command
    ret c
    ld hl, flow
    call command
    ret c
    ld hl, server_off
    call command                ; ERROR is normal without an inherited listener
    ld hl, close_all
    call command                ; release any remaining multiplexed connections
    ld hl, close_single
    call command                ; or an inherited single connection
    ld hl, mux
    call command
    ret c
    ld hl, active_rx
    call command                ; older firmware without passive mode returns ERROR
    ld hl, stage_pc
    call stage
    ld hl, connect
    call command
    ret c
    ld a, 1
    ld (connected), a
    ld hl, mode_on
    call command
    ret c
    ld hl, send_cmd
    call uart_write_string
    ret c
    call deadline_start
wait_prompt:
    call get
    ret c
    cp '>'
    jr nz, wait_prompt
    ld a, 1
    ld (transparent), a
    ld hl, hello
    call uart_write_string
    ret c
    call deadline_start
sync:
    call get                    ; tolerate a space after the ESP's '>' prompt
    ret c
    cp '!'
    jr nz, sync
    ld hl, sync_tail
    call expect
    ret c
    ld a, 'A'
    call leg
    ret c
    ld a, 'B'
    jp leg

leg:
    ld (phase), a
    cp 'A'
    ld hl, stage_a
    IFDEF AB_SHARED
    ld ix, divmmc_duplex_send
    ENDIF
    jr z, leg_stage
    ld hl, stage_b
    IFDEF AB_SHARED
    ld ix, shared.divmmc_duplex_send
    ENDIF
leg_stage:
    call stage
    ld a, (phase)
    call uart_write             ; request the identical PC payload for this leg
    ret c
    call deadline_start
first_ready:
    call uart_ready
    jr c, aligned
    call expired
    jr nc, first_ready
    ret
aligned:
    halt                        ; start on a frame edge with RX held by CTS
    call deadline_start
    ld hl, tx_data
    ld de, rx_buffer
    ld a, 64
chunk:
    push af
    IFDEF AB_SHARED
    ld bc, 0x8080               ; same 128 TX bytes and 128 RX slots in both legs
    call send_chunk
    ELSE
    ld b, 128
    ld c, 0                     ; A: send everything before reading anything
    ld a, (phase)
    cp 'A'
    jr z, send_chunk
    ld c, 128                   ; B: offer RX room before each TX attempt
send_chunk:
    call divmmc_duplex_send
    ENDIF
    jr c, chunk_failed
    pop af
    dec a
    jr nz, chunk
    ex de, hl
    push hl
    ld de, rx_buffer
    or a
    sbc hl, de
    ld (overlap), hl
    pop hl                      ; next free RX position
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b
wire_idle:
    in a, (c)
    bit 6, a
    jr z, tail
    call expired
    ret c
    jr wire_idle
tail:
    ld a, h
    cp high rx_end
    jr z, timed_end
    xor a
    sub l
    ld b, a                     ; to the next page, 0 means 256
    call uart_read_block
    call expired
    ret c
    jr tail
chunk_failed:
    pop af
    scf
    ret
timed_end:
    ld hl, (ticks)
    ld de, (started)
    or a
    sbc hl, de
    ld (elapsed), hl
    ; All verification and display happen outside the measured interval.
    ld hl, rx_buffer
    ld de, rx_expected
    ld bc, SIZE
compare_rx:
    ld a, (de)
    cp (hl)
    jr nz, mismatch
    inc de
    inc hl
    dec bc
    ld a, b
    or c
    jr nz, compare_rx
    ld hl, 0xffff
    jr checked
mismatch:
    ld de, rx_buffer
    or a
    sbc hl, de
checked:
    ld (bad_offset), hl
    call deadline_start
    ld a, (phase)
    ld (trailer+1), a
    ld hl, trailer
    call expect
    jr nc, report
    ld hl, 0xfffe               ; extra/missing byte or damaged boundary
    ld (bad_offset), hl
report:
    ld hl, record
    ld bc, record_end-record
    call uart_write_block
    ret c
    call deadline_start
    call get
    ret c
    cp 'Y'                      ; peer checked TX bytes, record and overlap
    jr nz, reject
    ld hl, (bad_offset)
    inc hl
    ld a, h
    or l
    jr nz, reject
    ld hl, (elapsed)
    call decimal
    ld hl, digits
    ld de, 0x406d
    ld a, (phase)
    cp 'A'
    jr z, show_ticks
    ld de, 0x408d
show_ticks:
    call print
    or a
    ret
reject:
    scf
    ret

; Absolute budget per operation, including chatter or an empty UART.
deadline_start:
    push hl
    ld hl, (ticks)
    ld (started), hl
    pop hl
    ret
expired:
    push hl
    push de
    ld hl, (ticks)
    ld de, (started)
    or a
    sbc hl, de
    ld de, 1500                 ; nominally 30 s at 50 Hz
    or a
    sbc hl, de
    ccf                         ; carry = expired
    pop de
    pop hl
    ret
get:
    call expired
    ret c
    call uart_read
    jr nc, get
    or a
    ret
expect:
    ld a, (hl)
    or a
    ret z
    call get
    ret c
    cp (hl)
    jr nz, reject
    inc hl
    jr expect

command:
    call uart_write_string
    ret c
    call deadline_start
new_line:
    ld hl, line
    ld d, 0
line_byte:
    call get
    ret c
    cp 13
    jr z, line_byte
    cp 10
    jr z, line_end
    ld e, a
    ld a, d
    cp 16
    jr nc, line_byte
    ld (hl), e
    inc hl
    inc d
    jr line_byte
line_end:
    ld (hl), 0
    ld hl, line
    ld a, (hl)
    cp 'E'
    jr z, reject
    cp 'F'
    jr z, reject
    cp 'O'
    jr nz, new_line
    inc hl
    ld a, (hl)
    cp 'K'
    jr nz, new_line
    inc hl
    ld a, (hl)
    or a
    jr nz, new_line
    ret

cleanup:
    ld a, (connected)
    or a
    ret z
    ld a, (transparent)
    or a
    jr z, close
    call guard
    ld hl, escape
    call uart_write_string
    ret c
    call guard
close:
    ld hl, mode_off
    call command
    push af
    ld hl, close_single
    call command
    jr c, cleanup_error
    pop af
    ret
cleanup_error:
    pop af
    scf
    ret
guard:
    ld b, 65
guard_frame:
    halt
    djnz guard_frame
    ret
isr:
    push hl
    ld hl, (ticks)
    inc hl
    ld (ticks), hl
    pop hl
    ei
    reti

stage:
    ld de, 0x4020
    jp print
; Draw ROM glyphs directly. All display strings fit within the top eight rows.
print:
    ld a, (hl)
    or a
    ret z
    inc hl
    push hl
    push de
    sub 32
    ld l, a
    ld h, 0
    add hl, hl
    add hl, hl
    add hl, hl
    ld bc, 0x3d00
    add hl, bc
    ld b, 8
glyph:
    ld a, (hl)
    ld (de), a
    inc hl
    inc d
    djnz glyph
    pop de
    inc de
    pop hl
    jr print
decimal:
    ld a, '0'
    ld (digits), a
    ld (digits+1), a
    ld (digits+2), a
    ld (digits+3), a
    ld de, digits+4
    ld bc, 10
decimal_place:
    push de
    ld de, 0xffff
decimal_div:
    inc de
    or a
    sbc hl, bc
    jr nc, decimal_div
    add hl, bc
    ld a, l
    add a, '0'
    ex de, hl
    pop de
    ld (de), a
    dec de
    ld a, h
    or l
    jr nz, decimal_place
    ret

    include "../src/divmmc_core.inc"
    include "../src/divmmc_ready.inc"
    include "../src/divmmc_flush.inc"
    include "../src/divmmc_read_block.inc"
    include "../src/divmmc_try_write_fast.inc"
    include "../src/send.inc"
    include "../src/divmmc_vars.inc"
    include "divmmc_duplex.inc"
    IFDEF AB_SHARED
    MODULE shared
    include "divmmc_duplex_shared.inc"
    ENDMODULE
send_chunk:
    jp (ix)                     ; identical dispatch cost, selected before timing
    ENDIF

title: db "UART DIVTIESUS 3.5 MHz",0
    IFDEF AB_SHARED
label_a: db "A ESTANDAR:        FRAMES",0
label_b: db "B COMPART.:        FRAMES",0
    ELSE
label_a: db "A SEPARADO:        FRAMES",0
label_b: db "B INTERCAL.:       FRAMES",0
    ENDIF
stage_wifi: db "ESP / CTS           ",0
stage_pc: db "CONEXION PC         ",0
    IFDEF AB_SHARED
stage_a: db "A: ESTANDAR         ",0
stage_b: db "B: COMPARTIDO       ",0
    ELSE
stage_a: db "A: SEPARADO         ",0
stage_b: db "B: INTERCALADO      ",0
    ENDIF
stage_cleanup: db "CIERRE ESP          ",0
passed: db "PASS - RESULTADO EN EL PC",0
failed: db "FALLO - RESULTADO NO VALIDO",0
ticks: dw 0
started: dw 0
connected: db 0
transparent: db 0
record: db 'R'
phase: db 0
elapsed: dw 0
overlap: dw 0
bad_offset: dw 0
record_end:
line: ds 17
digits: db "00000",0
at: db "AT",13,10,0
flow: db "AT+UART_CUR=115200,8,1,0,2",13,10,0
server_off: db "AT+CIPSERVER=0",13,10,0
close_all: db "AT+CIPCLOSE=5",13,10,0
close_single: db "AT+CIPCLOSE",13,10,0
mux: db "AT+CIPMUX=0",13,10,0
active_rx: db "AT+CIPRECVMODE=0",13,10,0
mode_on: db "AT+CIPMODE=1",13,10,0
mode_off: db "AT+CIPMODE=0",13,10,0
send_cmd: db "AT+CIPSEND",13,10,0
escape: db "+++",0
sync_tail: db "UX1",10,0
trailer: db 0xf1,0,0x6b,0xa5,0
    include "ab_config.inc"
    ASSERT $ < 0x9000
SIZE EQU 8192
    ORG 0x9000
tx_data: incbin "ab_tx.bin"
    ASSERT $ == tx_data+SIZE
rx_expected: incbin "ab_rx.bin"
    ASSERT $ == rx_expected+SIZE
rx_buffer: ds SIZE
rx_end:
    ASSERT rx_end == 0xf000
    ORG 0xf100
    ds 257, 0xf2
    ORG 0xf2f2
    jp isr
    SAVESNA "UARTAB.SNA", entry

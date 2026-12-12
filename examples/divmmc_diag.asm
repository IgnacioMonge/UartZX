; One Classic divTIESUS diagnostic session. See tools/divmmc_diag.py.
    DEVICE ZXSPECTRUM48
    ORG 0x6000
    include "diag_config.inc"

; All display and AT handling runs outside the timed interval.
init:
    ld hl, 0x4000
    ld de, 0x4001
    ld bc, 6143
    xor a
    ld (hl), a
    ldir
    ld hl, 0x5800
    ld de, 0x5801
    ld bc, 767
    ld (hl), 7
    ldir
    ld hl, title
    ld de, 0x4000
    call print
    ld hl, stage_esp
    call stage
    call calibrate
    call uart_init
    call uart_flush
    ld a,1
    ld (error_step),a
    ld hl, at
    call command
    ret c
    ld hl, version
    call command
    ld a,2
    ld (error_step),a
    ld hl, flow
    call command
    ret c
    ld hl, query
    call command
    ld hl, server_off
    call command
    ld hl, close_all
    call command
    ld hl, close_single
    call command
    ld hl, mux
    call command
    ret c
    ld hl, active_rx
    call command
    ld hl, stage_pc
    call stage
    ld a,3
    ld (error_step),a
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
wait_prompt:
    call get
    ret c
    cp '>'
    jr nz, wait_prompt
    ld a, 1
    ld (transparent), a
    ld a,4
    ld (error_step),a
    ld hl, hello
    call uart_write_string
    ret c
    ld hl, calibration
    ld bc, init_end-calibration
    call send_record
    ret c
    ld hl, hello_ack
sync:
    call get
    ret c
    cp (hl)
    jr nz, sync
    inc hl
    call expect
    ret c
    ld hl, calendar
    ld (row), hl
    xor a
    ld (phase), a
window:
    ld hl, (row)
    ld de, descriptor
    ld bc, descriptor_end-descriptor
    ldir
    ld (row), hl
    ld hl, (caption)
    call stage
    ld hl, (routine)
    ld (chosen), hl
    ld hl, record
    ld de, record+1
    ld bc, record_end-record-1
    ld (hl), 0
    ldir
    ld hl, 0x9000
    ld a, (mask)
    ld b, a
    ld a, (previous_mask)
    xor b
    jr z, prepared
    ld c, a
remask:
    ld a,(hl)
    xor c
    ld (hl),a
    inc hl
    ld a,h
    cp 0xd0
    jr nz, remask
    ld a,b
    ld (previous_mask), a
prepared:
    ld hl, 500
    call budget
    ld a,5
    ld (error_step),a
    ld hl, (request)
    call uart_write_string
    ret c
    ld hl, (data_mark)
    call expect
    ret c
    ld a,6
    ld (error_step),a
    call measure
    ret c
    ld hl, (end_mark)
    call expect
    ret c
    ld a,7
    ld (error_step),a
    call verify
    ret c
    ld hl, (report_mark)
    call uart_write_string
    ret c
    ld hl, record
    ld bc, record_end-record
    call send_record
    ret c
    ld bc, (extra_length)
    ld a,b
    or c
    jr z, check_dump
    ld hl, samples
    call send_record
    ret c
check_dump:
    ld hl,(bad_offset)
    inc hl
    ld a,h
    or l
    jr z, wait_ack
    ld hl,rx_buffer
    ld bc,(rx_length)
    call send_record
    ret c
    ld a,1
    ld (damaged),a
wait_ack:
    ld a,8
    ld (error_step),a
    ld hl, 250
    call budget
    ld hl,(ack_mark)
    call expect
    ret c
    ld a,(phase)
    ld (last_ok),a
    inc a
    ld (phase),a
    cp 12
    jp nz, window
    ld a,9
    ld (error_step),a
    ld hl,stage_end
    call stage
    call calibrate
    ld hl, goodbye
    call uart_write_string
    ret c
    ld hl, calibration
    ld bc, cal_end-calibration
    call send_record
    ret c
    ld hl, goodbye_ack
    call expect
    ret c
    call get
    ret c
    cp 'Y'
    jp nz,reject
    ld a,(damaged)
    or a
    ret z
reject:
    scf
    ret

; The peer compares the entire TX stream and a CRC-protected snapshot
; of each record. Never search the payload for a delimiter.
verify:
    ld hl,0xfc00
stack_used:
    ld a,(hl)
    cp 0xa5
    jr nz, stack_end
    inc hl
    ld a,h
    cp 0xff
    jr c, stack_used
    jr reject
stack_end:
    ld a,h
    cp 0xfc
    jr nz, stack_ok
    ld a,l
    cp 32
    jr c,reject
stack_ok:
    ex de,hl
    ld hl,0xfee0
    or a
    sbc hl,de
    ld (depth),hl
    ld hl,(guard_word)
    ld de,0xa55a
    or a
    sbc hl,de
    jr nz,reject
    ld hl,tx_data
    ld bc,0x4000
    call checksum
    ld hl,(expected_crc)
    or a
    sbc hl,de
    jr nz,reject
    ld hl,0xffff
    ld (bad_offset),hl
    ld bc,(rx_length)
    ld a,b
    or c
    ret z
    ld hl,rx_buffer
    ld de,rx_expected
compare:
    ld a,(de)
    cp (hl)
    jr nz,mismatch
    inc de
    inc hl
    dec bc
    ld a,b
    or c
    jr nz,compare
    ret
mismatch:
    ld de,rx_buffer
    or a
    sbc hl,de
    ld (bad_offset),hl
    ret

; CRC-16/CCITT-FALSE. The two aligned tables are generated with the image.
checksum:
    ld de,0xffff
crc_byte:
    ld a,(hl)
    xor d
    push hl
    ld l,a
    ld h,high crc_table
    ld a,(hl)
    xor e
    ld d,a
    inc h
    ld e,(hl)
    pop hl
    inc hl
    dec bc
    ld a,b
    or c
    jr nz,crc_byte
    ret
send_record:
    push hl
    push bc
    call checksum
    pop bc
    pop hl
hex_loop:
    ld a,(hl)
    call put_hex
    ret c
    inc hl
    dec bc
    ld a,b
    or c
    jr nz,hex_loop
    ld a,e
    call put_hex
    ret c
    ld a,d
    call put_hex
    ret c
    ld a,10
    jp uart_write
put_hex:
    push af
    rrca
    rrca
    rrca
    rrca
    call nibble
    jr c,hex_failed
    pop af
nibble:
    and 15
    add a,'0'
    cp '9'+1
    jr c, digit
    add a,7
digit:
    jp uart_write
hex_failed:
    pop af
    scf
    ret

expect:
    ld a,(hl)
    or a
    ret z
    call get
    ret c
    cp (hl)
    jp nz,reject
    inc hl
    jr expect
get:
    call expired
    ret c
    call uart_read
    jr nc,get
    or a
    ret

; Record the actual AT transcript, ignoring unsupported informational
; commands but requiring an exact OK for AT, flow, mux and the connection.
command:
    call uart_write_string
    ret c
new_line:
    ld de,line
line_byte:
    call get
    ret c
    ld hl,(at_next)
    push af
    ld a,h
    cp high at_end
    jr nc, logged
    pop af
    ld (hl),a
    inc hl
    ld (at_next),hl
    push af
logged:
    pop af
    cp 13
    jr z,line_byte
    cp 10
    jr z,line_end
    ld (de),a
    ld a,e
    cp low (line+15)
    jr z,line_byte
    inc de
    jr line_byte
line_end:
    xor a
    ld (de),a
    ld hl,line
    ld a,(hl)
    cp 'E'
    jr nz,check_fail
    inc hl
    ld a,(hl)
    cp 'R'
    jp z,reject
    jr new_line
check_fail:
    cp 'F'
    jr nz,check_ok
    inc hl
    ld a,(hl)
    cp 'A'
    jp z,reject
    jr new_line
check_ok:
    cp 'O'
    jr nz,new_line
    inc hl
    ld a,(hl)
    cp 'K'
    jr nz,new_line
    inc hl
    ld a,(hl)
    or a
    jr nz,new_line
    ret

cleanup:
    ld a,(connected)
    or a
    ret z
    ld hl,400
    call budget
    ld hl,(ticks)
    ld (epoch),hl
    ld a,(transparent)
    or a
    jr z,close
    call guard
    ld hl,escape
    call uart_write_string
    ret c
    call guard
close:
    ld hl,mode_off
    call command
    push af
    ld hl,close_single
    call command
    jr c,close_error
    pop af
    ret
close_error:
    pop af
    scf
    ret
guard:
    ld b,65
guard_frame:
    halt
    djnz guard_frame
    ret

stage:
    ld de,0x4020
print:
    ld a,(hl)
    or a
    ret z
    inc hl
    push hl
    push de
    sub 32
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld bc,0x3d00
    add hl,bc
    ld b,8
glyph:
    ld a,(hl)
    ld (de),a
    inc hl
    inc d
    djnz glyph
    pop de
    inc de
    pop hl
    jr print

at: db "AT",13,10,0
version: db "AT+GMR",13,10,0
query: db "AT+UART_CUR?",13,10,0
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
stage_esp: db "ESP / CTS                 ",0
stage_pc: db "CONEXION PC               ",0
stage_end: db "FIN / CIERRE ESP          ",0
passed: db "PASS - INFORME EN EL PC",0
failed: db "FALLO - VER ETAPA E INFORME",0
    align 16
line: ds 16
at_next: dw at_log
    align 256
calibration: ds 12
cal_end:
at_log: ds 500
at_end:
init_end:
    ASSERT $ <= 0x8000

    ORG 0x8000
entry:
    di
    ld sp,0xfee0
    ld hl,0xfc00
    ld de,0xfc01
    ld bc,0x2df
    ld (hl),0xa5
    ldir
    ld a,0xf1
    ld i,a
    im 2
    ei
    ld hl,1500
    call budget
    call init
    push af
    call cleanup
    jr nc,cleaned
    pop af
    scf
    jr finish
cleaned:
    pop af
finish:
    ld hl,passed
    ld a,4
    jr nc,show_result
    ld hl,failed
    ld a,2
show_result:
    out (0xfe),a
    ld de,0x4060
    call print
    ld a,(last_ok)
    ld hl,last_text+5
    call show_hex
    call uart_ready
    rra
    ld hl,last_text+12
    call show_hex
    ld a,(error_step)
    ld hl,last_text+19
    call show_hex
    ld hl,last_text
    ld de,0x4080
    call print
idle:
    halt
    jr idle
show_hex:
    push af
    rrca
    rrca
    rrca
    rrca
    call show_digit
    inc hl
    pop af
show_digit:
    and 15
    add a,'0'
    cp '9'+1
    jr c,show_store
    add a,7
show_store:
    ld (hl),a
    ret

budget:
    ld (limit),hl
    ld hl,(ticks)
    ld (since),hl
    ret
expired:
    push hl
    push de
    ld hl,(ticks)
    ld de,(epoch)
    or a
    sbc hl,de
    ld de,6000
    or a
    sbc hl,de
    jr nc,timeout
    ld hl,(ticks)
    ld de,(since)
    or a
    sbc hl,de
    ld de,(limit)
    or a
    sbc hl,de
timeout:
    ccf
    pop de
    pop hl
    ret
isr:
    push hl
    ld hl,(ticks)
    inc hl
    ld (ticks),hl
    pop hl
    ei
    reti

; Count the remaining part of a frame with no probes in the payload.
; The interrupt handler preserves BC, DE, HL and AF.
residual_count:
    ld hl,(ticks)
    ld d,l
    ld bc,0
residual_loop:
    inc bc
    bit 4,b
    jr nz,no_tick
    ld a,(ticks)
    cp d
    jr z,residual_loop
    ret
no_tick:
    ld bc,0
    ret

calibrate:
    halt
    ld a,(ticks)
    add a,16
    ld d,a
    ld bc,0
cal_loop:
    inc bc
    ld a,(ticks)
    cp d
    jr nz,cal_loop
    ld (calibration),bc
    halt
    call residual_count
    ld (calibration+2),bc
    MACRO cal_delay turns, dest
    halt
    ld bc,turns
.loop:
    dec bc
    ld a,b
    or c
    jr nz,.loop
    call residual_count
    ld (calibration+dest),bc
    ENDM
    cal_delay 672,4
    cal_delay 1344,6
    cal_delay 2016,8
    cal_delay 2670,10
    ret

measure:
    ld ix,(chosen)
    ld a,(phase)
    cp 11
    jp z,only_tx
    call await_rx
    ret c
    call await_tx
    ret c
    ld a,(phase)
    or a
    jp z,only_rx
    cp 9
    jp nc,pressure
    halt
duplex_begin:
    call start_time
    ld hl,tx_data
    ld de,rx_buffer
    ld a,64
chunk:
    push af
    ld bc,0x8080
    call send_chunk
    jr c,recover
accepted:
    pop af
    dec a
    jr nz,chunk
after_send:
    ex de,hl
    push hl
    ld de,rx_buffer
    or a
    sbc hl,de
    ld (overlap),hl
    pop hl
    call await_tx
    ret c
tail:
    ld a,(rx_limit)
    cp h
    jr z,timed_end
    jp c,reject
    call rx_page
    ret c
    jr tail
timed_end:
    call stop_time
    ret

recover:
    call resume
    jr nc,accepted
    pop af
    scf
    ret
resume:
    ld a,(uart_tx_failed)
    or a
    jp nz,reject
    ld a,(retries)
    or a
    jp nz,reject
    inc a
    ld (retries),a
    ld (unsent),hl
    ld (unsent+2),bc
    ld (unsent+4),de
send_chunk:
    jp (ix)

start_time:
    push hl
    ld hl,(ticks)
    ld (started),hl
    pop hl
    ret
stop_time:
    call residual_count
    ld (residual),bc
    ld de,(started)
    or a
    sbc hl,de
    ld (elapsed),hl
    jp expired

await_tx:
    ld bc,ZXUNO_ADDR
    ld a,UART_STAT_REG
    out (c),a
    inc b
wire_idle:
    in a,(c)
    and UART_BYTE_SENDING     ; also clear stale carry on successful completion
    ret z
    call expired
    jr nc,wire_idle
    ret
await_rx:
    call uart_ready
    ccf
    ret nc
    call expired
    jr nc,await_rx
    ret

rx_page:
    xor a
    sub l
    ld b,a
    call uart_read_block
    ld a,l
    or a
    jr z,page_done
    ld de,(partial_reads)
    inc de
    ld (partial_reads),de
page_done:
    jp expired

only_rx:
    halt
    call start_time
    ld hl,rx_buffer
rx_bulk:
    call rx_page
    ret c
    ld a,h
    cp 0xee
    jr c,rx_bulk
    call stop_time
    ret c
    ld hl,0xee00
    ld iy,samples
rx_sample:
    call await_rx
    ret c
    call setup_sample
    in a,(c)
    ld (hl),a
    inc hl
    ld a,h
    cp 0xf0
    ret z                     ; 512 bytes, 511 intervals
    ; A 14 T phase increment spreads RX samples across the 33 T polling cycle.
    dec b
    ld a,UART_STAT_REG
    out (c),a
    inc b
rx_dither:
    dec d
    jp nz,rx_dither
    in e,(c)
    ld a,e
    jp m,sample_ready_rx
rx_poll:
    dec d
    jr z,sample_limit_rx
    in a,(c)
    jp p,rx_poll
sample_ready_rx:
    call save_sample
    jr rx_sample
sample_limit_rx:
    call limited
    jr rx_sample

only_tx:
    call await_tx
    ret c
    halt
    call start_time
    ld hl,tx_data
    ld bc,7680
    call uart_write_block
    ret c
    call await_tx
    ret c
    call stop_time
    ret c
    ld hl,0xae00
    ld iy,samples
tx_sample:
    call await_tx
    ret c
    call setup_sample
    ld e,(hl)
    out (c),e
    call tx_select_status
    in e,(c)
    ld a,e
    bit 6,a
    jr z,sample_ready_tx
tx_poll:
    dec d
    jr z,sample_limit_tx
    in a,(c)
    bit 6,a
    jr nz,tx_poll
sample_ready_tx:
    call save_sample
    jr tx_advance
sample_limit_tx:
    call limited
tx_advance:
    inc hl
    ld a,h
    cp 0xb0
    jr c,tx_sample
    jp await_tx

setup_sample:
    ld a,l
    and 7
    inc a
    ld d,a
    ld a,(ticks)
    ld (sample_tick),a
    ld bc,ZXUNO_ADDR
    ld a,UART_DATA_REG
    out (c),a
    inc b
    ret
tx_select_status:
    dec b
    ld a,UART_STAT_REG
    out (c),a
    inc b
dither:
    dec d
    jr nz,dither              ; phase offset steps of 16 T
    ret
limited:
    ld d,1                    ; encoded poll count 256
    call save_sample
    set 1,(iy-1)
    ret
save_sample:
    ld (iy+0),e
    ld (iy+1),a
    ld a,d
    neg
    ld (iy+2),a               ; count minus one
    ld a,(sample_tick)
    ld d,a
    ld a,(ticks)
    sub d
    jr z,no_irq
    ld a,1
no_irq:
    ld (iy+3),a
    ld de,4
    add iy,de
    ret

pressure:
    halt
pressure_begin:
    call start_time
    ld hl,tx_data
    ld de,rx_buffer
    ld iy,samples
    ld bc,pressure_table
press_loop:
    ld a,(bc)
    inc bc
    ld (iy+4),a
    ld a,(bc)
    inc bc
    ld (press_ptr),bc
    ld c,a
    ld b,(iy+4)
    or a
    call snapshot
    call send_chunk
    call snapshot
    jr nc,press_ok
    call resume
    jr nc,press_ok
    scf
    ret
press_ok:
    ld bc,(press_ptr)
    ld a,c
    cp low pressure_end
    jr nz,press_loop
    jp after_send

snapshot:
    ld (iy+0),l
    ld (iy+1),h
    ld (iy+2),e
    ld (iy+3),d
    ld (iy+4),b
    ld (iy+5),c
    push af
    push bc
    push hl
    ld a,0
    adc a,0
    ld (iy+6),a
    ld a,(uart_tx_failed)
    ld (iy+7),a
    ld hl,(ticks)
    ld (iy+8),l
    ld (iy+9),h
    ld bc,ZXUNO_ADDR
    ld a,UART_STAT_REG
    out (c),a
    inc b
    in a,(c)
    ld (iy+10),a
    ld (iy+11),0
    ld bc,12
    add iy,bc
    pop hl
    pop bc
    pop af
    ret

    include "../src/divmmc_core.inc"
    include "../src/divmmc_ready.inc"
    include "../src/divmmc_flush.inc"
    include "../src/divmmc_read_block.inc"
    include "../src/divmmc_try_write_fast.inc"
    include "../src/send.inc"
    include "../src/divmmc_vars.inc"
    include "divmmc_duplex.inc"
    MODULE shared
    include "divmmc_duplex_shared.inc"
    ENDMODULE

last_text: db "ACK  --  C7 --  OP --",0
ticks: dw 0
started: dw 0
since: dw 0
limit: dw 0
epoch: dw 0
connected: db 0
transparent: db 0
previous_mask: db 0
last_ok: db 255
error_step: db 0
damaged: db 0
sample_tick: db 0
phase: db 0
row: dw 0
press_ptr: dw 0
chosen: dw 0
descriptor:
caption: dw 0
request: dw 0
data_mark: dw 0
end_mark: dw 0
report_mark: dw 0
ack_mark: dw 0
routine: dw 0
rx_length: dw 0
extra_length: dw 0
expected_crc: dw 0
rx_limit: db 0
mask: db 0
descriptor_end:
record:
elapsed: dw 0
residual: dw 0
overlap: dw 0
retries: dw 0
partial_reads: dw 0
depth: dw 0
bad_offset: dw 0
unsent: ds 6
record_end:
    ASSERT $ <= 0x8e00
    ORG 0x8e00
crc_table: incbin "crc.bin"
    ASSERT $ == 0x9000
tx_data: incbin "tx.bin"
rx_expected: incbin "rx.bin"
rx_buffer: ds 8192
    ASSERT $ == 0xf000
guard_word: dw 0xa55a
    ORG 0xf100
    ds 257, 0xf2
    ORG 0xf2f2
    jp isr
    ORG 0xf300
samples: ds 2048
    ASSERT $ <= 0xfc00
    SAVESNA "DIAG.SNA", entry

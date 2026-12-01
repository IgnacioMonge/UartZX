; Paired block benchmark. Only headers and AT replies use scalar reads.
; Bank 0 is scratch: SAVENEX BANK 2 never loads the 0xC000..0xFFFF buffer.
probe_blocks_test:
    call probe_metrics_reset
    call probe_step_next
    xor a
    ld (probe_batch_blocks), a
    ld (probe_blocks_pending), a
    call probe_blocks_start
    ld a, (ix+6)
    cp 2
    jp nc, probe_blocks_failed
    ld hl, uart_read_block
    ld de, uart_write_block_fast
    or a
    jr nz, probe_blocks_select
    ld hl, ab_old_uart_read_block
    ld de, ab_old_uart_write_block_fast
probe_blocks_select:
    ld (probe_blocks_read+1), hl
    ld (probe_blocks_write+1), de
    call probe_blocks_prepare
    ld hl, 16384
    ld (probe_count), hl
    ld a, (probe_batch_kind)
    cp 7
    jr nz, probe_blocks_tx_ready
    ld a, 1
    call probe_emit_send          ; do not await SEND OK: +IPD may arrive first
    ret c
    call probe_metrics_reset
    ld hl, 0xC000
    ld (probe_blocks_pointer), hl
    call probe_blocks_start
    jp probe_blocks_rx_header
probe_blocks_tx_ready:
    ld a, 3
    call probe_emit
    ret c
    call probe_metrics_reset
    ld a, 8
    ld (probe_blocks_chunks), a
    ld hl, 0xC000
    ld (probe_blocks_pointer), hl
    call probe_blocks_start
probe_blocks_tx_chunk:
    call probe_expired
    jp nc, probe_blocks_failed
    ld a, 1
    ld (probe_blocks_pending), a  ; conservatively stop if the prompt is lost
    ld hl, probe_send_payload
    call probe_string
    jp c, probe_blocks_failed
    call probe_prompt
    jp c, probe_blocks_failed
    ld hl, (probe_blocks_pointer)
    ld bc, 2048
    call probe_blocks_write
    push af
    ld (probe_blocks_pointer), hl
    ld hl, 2048
    or a
    sbc hl, bc
    ld de, (probe_count)
    add hl, de
    ld (probe_count), hl
    pop af
    jp c, probe_blocks_failed
    ld a, b
    or c
    jp nz, probe_blocks_failed
    xor a
    ld (probe_blocks_pending), a
    call probe_blocks_wait_send
    jp c, probe_blocks_failed
    ld a, (uart_rx_errors)
    or a
    jp nz, probe_blocks_failed
    ld hl, probe_blocks_chunks
    dec (hl)
    jr nz, probe_blocks_tx_chunk
    call probe_blocks_finish
    jp probe_blocks_verify

probe_blocks_start:
    ld hl, (probe_ticks)
    ld (probe_blocks_started), hl
    jp probe_deadline
probe_blocks_finish:
    ld hl, (probe_ticks)
    ld de, (probe_blocks_started)
    or a
    sbc hl, de
    ld (probe_duration), hl
    ret

; Dispatch overhead and all surrounding work are identical for both leaves.
probe_blocks_read:
    jp uart_read_block
probe_blocks_write:
    jp uart_write_block_fast

probe_blocks_get:
    ld a, (uart_rx_errors)
    or a
    ret nz
    call probe_get
    ret nc
    push af
    ld a, (uart_rx_errors)
    or a
    jr nz, probe_blocks_get_error
    pop af
    ret
probe_blocks_get_error:
    pop af
    or a
    ret

probe_blocks_rx_header:
    call probe_blocks_get
    jp nc, probe_blocks_failed
    cp '+'
    jr nz, probe_blocks_rx_header
    ld hl, probe_ipd_prefix
probe_blocks_rx_prefix:
    call probe_blocks_get
    jp nc, probe_blocks_failed
    cp (hl)
    jp nz, probe_blocks_failed
    inc hl
    ld a, (hl)
    or a
    jr nz, probe_blocks_rx_prefix
    ld hl, 0
    ld d, 0
probe_blocks_rx_length:
    call probe_blocks_get
    jp nc, probe_blocks_failed
    cp ':'
    jr z, probe_blocks_rx_body_start
    sub '0'
    cp 10
    jp nc, probe_blocks_failed
    ld e, a
    inc d
    ld a, d
    cp 6
    jp nc, probe_blocks_failed
    ; Reject decimal overflow before multiply; legal total is at most 16384.
    push de
    ld de, 1639
    or a
    sbc hl, de
    push af
    add hl, de
    pop af
    pop de
    jp nc, probe_blocks_failed
    push de
    ld b, h
    ld c, l
    add hl, hl
    add hl, hl
    add hl, bc
    add hl, hl
    ld d, 0
    add hl, de
    pop de
    jr probe_blocks_rx_length
probe_blocks_rx_body_start:
    ld a, d
    or a
    jp z, probe_blocks_failed
    ld a, h
    or l
    jp z, probe_blocks_failed
    ld (probe_packet_left), hl
    ld de, (probe_count)
    add hl, de
    ld de, 16385
    or a
    sbc hl, de
    jp nc, probe_blocks_failed  ; never offer a leaf room beyond scratch end
probe_blocks_rx_body:
    call probe_expired
    jp nc, probe_blocks_failed
    ld a, (uart_rx_errors)
    or a
    jp nz, probe_blocks_failed
    ld hl, (probe_packet_left)
    ld b, l
    ld a, h
    or a
    jr z, probe_blocks_rx_room
    ld hl, 256
    ld b, 0                    ; zero room means 256 to both leaves
probe_blocks_rx_room:
    ld (probe_blocks_room), hl
    ld hl, (probe_blocks_pointer)
    call probe_blocks_read
    ld (probe_blocks_pointer), hl
    ld a, d
    jr nc, probe_blocks_rx_partial
    or a
    jp nz, probe_blocks_failed  ; full always returns D=0
    ld de, (probe_blocks_room)
    jr probe_blocks_rx_progress
probe_blocks_rx_partial:
    ld e, a
    ld d, 0
    ld hl, (probe_blocks_room)
    or a
    sbc hl, de                 ; requested minus D, including partial returns
    jp c, probe_blocks_failed
    ld a, h
    or a
    jr z, probe_blocks_rx_delta
    ld hl, 0                   ; room=256, D=0, CF=0 means no bytes waiting
probe_blocks_rx_delta:
    ex de, hl
probe_blocks_rx_progress:
    ld hl, (probe_count)
    add hl, de
    ld (probe_count), hl
    ld hl, (probe_packet_left)
    or a
    sbc hl, de
    ld (probe_packet_left), hl
    ld a, (uart_rx_errors)
    or a
    jp nz, probe_blocks_failed
    ld a, h
    or l
    jp nz, probe_blocks_rx_body
    ld hl, (probe_count)
    ld de, 16384
    or a
    sbc hl, de
    jp nz, probe_blocks_rx_header
    call probe_blocks_finish   ; validation and trailing-input check are untimed
    call probe_blocks_rx_quiet
    jr nc, probe_blocks_verify
    ld a, 1
    ld (probe_result), a
    jr probe_blocks_verify

probe_blocks_failed:
    call probe_blocks_finish
    ld a, 1
    ld (probe_result), a
probe_blocks_verify:
    ld hl, 0xACE1
    ld (probe_blocks_lfsr), hl
    ld hl, 0xC000
    ld bc, (probe_count)
    ld a, b
    or c
    jr z, probe_blocks_report
probe_blocks_verify_byte:
    ld a, (hl)
    push hl
    push bc
    ld e, a
    ld d, 0
    ld hl, (probe_sum)
    add hl, de
    ld (probe_sum), hl
    ld a, (probe_batch_kind)
    cp 7
    jr nz, probe_blocks_verify_next
    ld a, (probe_blocks_lfsr)
    cp e
    jr z, probe_blocks_verify_next
    ld hl, (probe_bad)
    inc hl
    ld (probe_bad), hl
probe_blocks_verify_next:
    call probe_blocks_lfsr_next
    pop bc
    pop hl
    inc hl
    dec bc
    ld a, b
    or c
    jr nz, probe_blocks_verify_byte
probe_blocks_report:
    ld a, (uart_rx_errors)
    ld (probe_errors), a
    ld hl, (probe_bad)
    or h
    or l
    jr z, probe_blocks_report_event
    ld a, 1
    ld (probe_result), a
probe_blocks_report_event:
    ld a, (probe_blocks_pending)
    or a
    jr z, probe_blocks_report_safe
    ld a, 1
    ld (probe_batch_stop_after_case), a
    scf                        ; ESP still expects body: no framed report is safe
    ret
probe_blocks_report_safe:
    ld a, (probe_batch_kind)
    cp 7
    jr nz, probe_blocks_report_tx
    ld a, (probe_result)
    or a
    jr z, probe_blocks_report_rx
    ld de, 32768
    call uart_flush_budget
    jr nc, probe_blocks_report_rx
    ld a, 1
    ld (probe_batch_stop_after_case), a
probe_blocks_report_rx:
    ld a, 2
    jr probe_blocks_report_emit
probe_blocks_report_tx:
    ld a, 4
probe_blocks_report_emit:
    call probe_emit
    ret c
    ld a, (probe_result)
    or a
    ret z
    scf
    ret

probe_blocks_prepare:
    ld d, 0
    ld a, (probe_batch_kind)
    cp 7
    jr nz, probe_blocks_prepare_mask
    dec d                      ; RX must overwrite every byte, including repeats
probe_blocks_prepare_mask:
    ld hl, 0xACE1
    ld (probe_blocks_lfsr), hl
    ld hl, 0xC000
    ld bc, 16384
probe_blocks_prepare_byte:
    ld a, (probe_blocks_lfsr)
    xor d
    ld (hl), a
    push hl
    call probe_blocks_lfsr_next
    pop hl
    inc hl
    dec bc
    ld a, b
    or c
    jr nz, probe_blocks_prepare_byte
    ret
probe_blocks_lfsr_next:
    ld hl, (probe_blocks_lfsr)
    srl h
    rr l
    jr nc, probe_blocks_lfsr_store
    ld a, h
    xor 0xB4
    ld h, a
probe_blocks_lfsr_store:
    ld (probe_blocks_lfsr), hl
    ret

; Accept only the actual SEND OK; the command's earlier OK is insufficient.
probe_blocks_wait_send:
    call probe_line
    ret c
    ld a, (uart_rx_errors)
    or a
    jr nz, probe_blocks_wait_failed
    ld hl, probe_line_buffer
    ld de, probe_send_ok
    call probe_equal
    ret z
    ld hl, probe_line_buffer
    ld de, probe_error
    call probe_equal
    jr z, probe_blocks_wait_failed
    ld hl, probe_line_buffer
    ld de, probe_batch_closed
    call probe_equal
    jr nz, probe_blocks_wait_send
probe_blocks_wait_failed:
    scf
    ret

; Two quiet frames expose an extra +IPD without inflating the measured time.
; A deferred ready SEND OK is permitted; every other nonempty line fails.
probe_blocks_rx_quiet:
    call probe_deadline
    ld hl, (probe_ticks)
    ld (probe_blocks_quiet_started), hl
    ld hl, probe_line_buffer
    ld d, 0
probe_blocks_rx_quiet_poll:
    call probe_expired
    jp nc, probe_blocks_wait_failed
    call uart_read
    jr nc, probe_blocks_rx_quiet_time
    cp 13
    jr z, probe_blocks_rx_quiet_poll
    cp 10
    jr z, probe_blocks_rx_quiet_line
    cp '+'
    jr z, probe_blocks_wait_failed
    ld (hl), a
    inc hl
    inc d
    ld a, d
    cp 94
    jr nc, probe_blocks_wait_failed
    jr probe_blocks_rx_quiet_poll
probe_blocks_rx_quiet_line:
    ld a, d
    or a
    jr z, probe_blocks_rx_quiet_poll
    ld (hl), 0
    ld hl, probe_line_buffer
    ld de, probe_send_ok
    call probe_equal
    jr nz, probe_blocks_wait_failed
    ld hl, probe_line_buffer
    ld d, 0
probe_blocks_rx_quiet_time:
    ld a, (uart_rx_errors)
    or a
    jr nz, probe_blocks_wait_failed
    push hl
    push de
    ld hl, (probe_ticks)
    ld de, (probe_blocks_quiet_started)
    or a
    sbc hl, de
    ld de, 2
    or a
    sbc hl, de
    pop de
    pop hl
    jr c, probe_blocks_rx_quiet_poll
    ld a, d
    or a
    jr nz, probe_blocks_wait_failed
    ret

probe_blocks_started: dw 0
probe_blocks_quiet_started: dw 0
probe_blocks_pointer: dw 0
probe_blocks_room: dw 0
probe_blocks_lfsr: dw 0
probe_blocks_chunks: db 0
probe_blocks_pending: db 0

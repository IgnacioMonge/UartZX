; UartZX z88dk library: the names its modules share. GLOBAL exports a name
; from the module that defines it and imports it everywhere else; a name a
; module neither defines nor uses costs nothing and links nothing.
; Every module includes this file first.

; Entry points and shared code, all backends
    GLOBAL uart_init, uart_read, uart_read_raw, uart_write, uart_write_send
    GLOBAL uart_ready, uart_flush, uart_read_block
    GLOBAL uart_write_string, uart_write_block
    GLOBAL uart_ring_init, uart_ring_clear, uart_ring_used, uart_ring_free
    GLOBAL uart_ring_push, uart_ring_pop, uart_ring_drain, uart_ring_read
    GLOBAL uart_ring_head, uart_ring_tail, uart_ring_page
    GLOBAL uart_tx_failed, uart_rx_errors

; ZX Spectrum Next
    GLOBAL uart_timing_cache, uart_set_baud, uart_set_divisor, uart_latch_rx_error, uart_write_failed
    GLOBAL uart_try_write, uart_tx_idle, uart_flush_budget
    GLOBAL uart_esp_reset, uart_esp_reset_assert, uart_esp_reset_release
    GLOBAL uart_flow_enable, uart_flow_disable
    GLOBAL uart_read_block_now, uart_read_near_full
    GLOBAL uart_write_block_fast, uart_dma_read_block
    GLOBAL uart_im2_enable, uart_im2_disable, uart_im2_rx_isr, uart_ring_drain_fast
    GLOBAL uart_baud_9600, uart_baud_19200, uart_baud_38400, uart_baud_57600
    GLOBAL uart_baud_115200, uart_baud_230400, uart_baud_460800, uart_baud_576000
    GLOBAL uart_baud_921600, uart_baud_1152000, uart_baud_2000000
    GLOBAL uart_baud_khz_1152000, uart_baud_khz_2000000
    GLOBAL UART_TX, UART_RX, UART_SELECT, UART_FRAME
    GLOBAL UART_RX_READY, UART_TX_FULL, UART_RX_OVERFLOW, UART_RX_NEAR_FULL
    GLOBAL UART_RX_FRAMING
    GLOBAL UART_ERROR_MASK, UART_STATUS_MASK, UART_SELECT_ESP
    GLOBAL UART_FRAME_RESET, UART_FRAME_8N1
    GLOBAL NEXTREG_SELECT, NEXTREG_DATA, NEXTREG_RESET, NEXTREG_VIDEO_TIMING
    GLOBAL NEXTREG_INT_EN_2, NEXTREG_INT_STAT_2
    GLOBAL UART_IM2_RX_AVAIL, UART_IM2_RX_NEAR_FULL, UART_IM2_RX_MASK, UART_DMA_RX_MAX
    GLOBAL UART_TX_POLLS, UART_FLUSH_QUIET, UART_FLUSH_MAX, UART_IDLE_POLLS
    GLOBAL UART_RESET_FRAMES

; divMMC / ZX-Uno
    GLOBAL uart_read_sampled, uart_write_fast, uart_tx_fail, uart_try_write_fast
    GLOBAL UART_DATA_REG, UART_STAT_REG, UART_BYTE_RECEIVED, UART_BYTE_SENDING
    GLOBAL ZXUNO_ADDR, ZXUNO_REG, UART_FLUSH_POLLS

; AY-3-8912
    GLOBAL uart_init_keep_mixer, uart_esp_set_9600
    GLOBAL uart_second_avail, uart_second_byte
    GLOBAL UART_AY_REGISTER, UART_AY_DATA, UART_AY_MIXER, UART_AY_PORT_A
    GLOBAL UART_MIXER_VALUE, UART_LINE_IDLE, UART_LINE_LISTEN, UART_BIT_DELAY
    GLOBAL UART_START_POLLS, UART_LATE_POLLS, UART_RX_RECOVERY

; C names (uartzx.h)
    GLOBAL _uartzx_init, _uartzx_read, _uartzx_read_raw, _uartzx_ready
    GLOBAL _uartzx_write, _uartzx_try_write, _uartzx_flush, _uartzx_read_block
    GLOBAL _uartzx_write_block, _uartzx_write_string
    GLOBAL _uartzx_tx_failed, _uartzx_rx_errors
    GLOBAL _uartzx_ring_init, _uartzx_ring_clear, _uartzx_ring_used
    GLOBAL _uartzx_ring_free, _uartzx_ring_push, _uartzx_ring_pop
    GLOBAL _uartzx_ring_drain, _uartzx_ring_read
    GLOBAL _uartzx_read_block_now, _uartzx_dma_read_block, _uartzx_flush_budget
    GLOBAL _uartzx_tx_idle, _uartzx_flow_enable, _uartzx_flow_disable
    GLOBAL _uartzx_im2_enable, _uartzx_im2_disable, _uartzx_im2_rx_isr
    GLOBAL _uartzx_esp_reset, _uartzx_esp_reset_assert, _uartzx_esp_reset_release
    GLOBAL _uartzx_set_baud, _uartzx_set_divisor
    GLOBAL _uartzx_baud_9600, _uartzx_baud_19200, _uartzx_baud_38400
    GLOBAL _uartzx_baud_57600, _uartzx_baud_115200, _uartzx_baud_230400
    GLOBAL _uartzx_baud_460800, _uartzx_baud_576000, _uartzx_baud_921600
    GLOBAL _uartzx_baud_1152000, _uartzx_baud_2000000
    GLOBAL _uartzx_baud_khz_1152000, _uartzx_baud_khz_2000000
    GLOBAL _uartzx_init_keep_mixer, _uartzx_esp_set_9600

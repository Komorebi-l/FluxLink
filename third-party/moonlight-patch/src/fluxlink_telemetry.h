/**
 * @file fluxlink_telemetry.h
 * @brief Lightweight client-side telemetry accumulator for FluxLink Protocol v2.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "fluxlink_proto.h"

#ifdef __cplusplus
extern "C" {
#endif

uint32_t flux_now_us32(void);

void flux_telemetry_reset(void);

void flux_telemetry_set_window(void *native_hwnd);

void flux_telemetry_set_minimized_override(bool minimized);

void flux_telemetry_on_video_packet(
    uint32_t frame_index,
    uint32_t tx_time_us,
    int packet_bytes,
    bool is_parity
);

void flux_telemetry_on_fec_block(
    uint16_t total_data,
    uint16_t total_parity,
    uint16_t recv_data,
    uint16_t recv_parity,
    uint16_t observed_missing,
    bool unrecovered
);

void flux_telemetry_build_feedback(
    flux_net_feedback_t *out,
    uint32_t rtt_ms,
    uint32_t rtt_var_ms
);

void flux_telemetry_build_feedback_at(
    flux_net_feedback_t *out,
    uint32_t rtt_ms,
    uint32_t rtt_var_ms,
    uint32_t now_us
);

#ifdef __cplusplus
}
#endif

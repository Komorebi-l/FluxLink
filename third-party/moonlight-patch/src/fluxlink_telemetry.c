/**
 * @file fluxlink_telemetry.c
 * @brief Client-side pre-FEC loss, active-burst delay-gradient, and throughput telemetry.
 */
#include "fluxlink_telemetry.h"

#include "PlatformThreads.h"

#include <string.h>

#ifndef _WIN32
  #include <time.h>
#endif

typedef struct flux_tel_state_s {
    PLT_MUTEX lock;
    bool initialized;
    uint32_t seq;

    uint32_t window_start_us;
    uint64_t window_bytes;
    uint32_t expected_packets;
    uint32_t missing_packets;
    uint16_t unrecovered_frames;

    bool has_last_frame;
    uint32_t last_frame_index;
    uint32_t last_tx_us;
    uint32_t last_rx_us;

    int64_t delay_grad_sum_us;
    uint16_t active_sample_cnt;
    uint32_t last_motion_us;

    void *native_hwnd;
    bool minimized_override;
    bool minimized_active;
    uint32_t minimized_since_us;
} flux_tel_state_t;

static flux_tel_state_t g_tel;

uint32_t flux_now_us32(void) {
#ifdef _WIN32
    static LARGE_INTEGER freq;
    LARGE_INTEGER counter;
    if (freq.QuadPart == 0) {
        QueryPerformanceFrequency(&freq);
    }
    QueryPerformanceCounter(&counter);
    if (freq.QuadPart > 0) {
        uint64_t us = (uint64_t)((counter.QuadPart * 1000000ULL) / (uint64_t)freq.QuadPart);
        uint32_t wrapped = (uint32_t)us;
        return wrapped == 0 ? 1u : wrapped;
    }
    return 1u;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    uint64_t us = (uint64_t)ts.tv_sec * 1000000ULL + (uint64_t)(ts.tv_nsec / 1000L);
    uint32_t wrapped = (uint32_t)us;
    return wrapped == 0 ? 1u : wrapped;
#endif
}

static void ensure_init(void) {
    if (!g_tel.initialized) {
        PltCreateMutex(&g_tel.lock);
        g_tel.initialized = true;
    }
}

void flux_telemetry_reset(void) {
    ensure_init();
    PltLockMutex(&g_tel.lock);
    uint32_t now_us = flux_now_us32();
    g_tel.seq = 0;
    g_tel.window_start_us = now_us;
    g_tel.window_bytes = 0;
    g_tel.expected_packets = 0;
    g_tel.missing_packets = 0;
    g_tel.unrecovered_frames = 0;
    g_tel.has_last_frame = false;
    g_tel.last_frame_index = 0;
    g_tel.last_tx_us = 0;
    g_tel.last_rx_us = 0;
    g_tel.delay_grad_sum_us = 0;
    g_tel.active_sample_cnt = 0;
    g_tel.last_motion_us = now_us;
    g_tel.minimized_active = false;
    g_tel.minimized_since_us = 0;
    PltUnlockMutex(&g_tel.lock);
}

void flux_telemetry_set_window(void *native_hwnd) {
    ensure_init();
    PltLockMutex(&g_tel.lock);
    g_tel.native_hwnd = native_hwnd;
    if (native_hwnd == NULL) {
        g_tel.minimized_active = false;
        g_tel.minimized_since_us = 0;
    }
    PltUnlockMutex(&g_tel.lock);
}

void flux_telemetry_set_minimized_override(bool minimized) {
    ensure_init();
    PltLockMutex(&g_tel.lock);
    g_tel.minimized_override = minimized;
    if (!minimized) {
        g_tel.minimized_active = false;
        g_tel.minimized_since_us = 0;
    }
    PltUnlockMutex(&g_tel.lock);
}

void flux_telemetry_on_video_packet(
    uint32_t frame_index,
    uint32_t tx_time_us,
    int packet_bytes,
    bool is_parity
) {
    ensure_init();
    uint32_t now_us = flux_now_us32();
    PltLockMutex(&g_tel.lock);

    if (packet_bytes > 0) {
        g_tel.window_bytes += (uint64_t)packet_bytes;
    }

    if (!is_parity && tx_time_us != 0) {
        if (!g_tel.has_last_frame || frame_index != g_tel.last_frame_index) {
            if (g_tel.has_last_frame && (int32_t)(frame_index - g_tel.last_frame_index) > 0) {
                int32_t tx_delta_us = (int32_t)(tx_time_us - g_tel.last_tx_us);
                int32_t rx_delta_us = (int32_t)(now_us - g_tel.last_rx_us);
                // Active video burst filter: ignore static desktop gaps (>= 80ms) and non-monotonic deltas.
                if (tx_delta_us > 0 && tx_delta_us < 80000 && rx_delta_us > -200000 && rx_delta_us < 500000) {
                    int32_t grad_us = rx_delta_us - tx_delta_us;
                    if (grad_us > -50000 && grad_us < 200000) {
                        g_tel.delay_grad_sum_us += grad_us;
                        g_tel.active_sample_cnt++;
                        g_tel.last_motion_us = now_us;
                    }
                }
            }
            g_tel.has_last_frame = true;
            g_tel.last_frame_index = frame_index;
            g_tel.last_tx_us = tx_time_us;
            g_tel.last_rx_us = now_us;
        }
    }

    PltUnlockMutex(&g_tel.lock);
}

void flux_telemetry_on_fec_block(
    uint16_t total_data,
    uint16_t total_parity,
    uint16_t recv_data,
    uint16_t recv_parity,
    uint16_t observed_missing,
    bool unrecovered
) {
    ensure_init();
    PltLockMutex(&g_tel.lock);

    uint32_t total = (uint32_t)total_data + (uint32_t)total_parity;
    uint32_t got = (uint32_t)recv_data + (uint32_t)recv_parity;
    if (got > total) {
        got = total;
    }

    if (unrecovered) {
        /* Entire FEC block was abandoned when a newer block/frame arrived. */
        g_tel.expected_packets += total;
        g_tel.missing_packets += (total - got);
        if (g_tel.unrecovered_frames < UINT16_MAX) {
            g_tel.unrecovered_frames++;
        }
    } else {
        /* Block completed/reconstructed early: trailing unarrived parity shards
           are NOT lost. Use exact observed sequence gaps up to highest seqnum. */
        uint32_t lost = (uint32_t)observed_missing;
        uint32_t max_lost = total - got;
        if (lost > max_lost) {
            lost = max_lost;
        }
        g_tel.expected_packets += (got + lost);
        g_tel.missing_packets += lost;
    }

    PltUnlockMutex(&g_tel.lock);
}

void flux_telemetry_build_feedback(
    flux_net_feedback_t *out,
    uint32_t rtt_ms,
    uint32_t rtt_var_ms
) {
    flux_telemetry_build_feedback_at(out, rtt_ms, rtt_var_ms, flux_now_us32());
}

void flux_telemetry_build_feedback_at(
    flux_net_feedback_t *out,
    uint32_t rtt_ms,
    uint32_t rtt_var_ms,
    uint32_t now_us
) {
    ensure_init();
    memset(out, 0, sizeof(*out));

    PltLockMutex(&g_tel.lock);

    uint32_t elapsed_us = now_us - g_tel.window_start_us;
    if (elapsed_us < 1000u) {
        elapsed_us = 200000u;
    }

    uint32_t loss_pm = 0;
    if (g_tel.expected_packets > 0) {
        loss_pm = (uint32_t)(((uint64_t)g_tel.missing_packets * 1000ULL) / (uint64_t)g_tel.expected_packets);
        if (loss_pm > 1000u) {
            loss_pm = 1000u;
        }
    }

    int32_t avg_grad_ms = 0;
    if (g_tel.active_sample_cnt > 0) {
        int64_t avg_us = g_tel.delay_grad_sum_us / (int64_t)g_tel.active_sample_cnt;
        avg_grad_ms = (int32_t)(avg_us / 1000);
        if (avg_grad_ms < -500) avg_grad_ms = -500;
        if (avg_grad_ms > 500) avg_grad_ms = 500;
    }

    uint64_t kbps = (g_tel.window_bytes * 8000ULL) / (uint64_t)elapsed_us;
    if (kbps > UINT32_MAX) {
        kbps = UINT32_MAX;
    }

    uint8_t flags = 0;
    if ((uint32_t)(now_us - g_tel.last_motion_us) > 300000u) {
        flags |= FLUX_FB_FLAG_STILL;
    }

    bool is_min = g_tel.minimized_override;
#ifdef _WIN32
    if (!is_min && g_tel.native_hwnd != NULL) {
        HWND hwnd = (HWND)g_tel.native_hwnd;
        if (IsWindow(hwnd)) {
            HWND root = GetAncestor(hwnd, GA_ROOT);
            if (IsIconic(hwnd) || (root != NULL && IsIconic(root))) {
                is_min = true;
            }
        }
    }
#endif
    if (is_min) {
        if (!g_tel.minimized_active) {
            g_tel.minimized_active = true;
            g_tel.minimized_since_us = now_us;
        }
        if ((uint32_t)(now_us - g_tel.minimized_since_us) >= 1000000u) {
            flags |= FLUX_FB_FLAG_MINIMIZED;
        }
    } else {
        g_tel.minimized_active = false;
        g_tel.minimized_since_us = 0;
    }

    out->magic = FLUX_PROTO_MAGIC;
    out->proto_ver = FLUX_PROTO_V2;
    out->flags = flags;
    out->seq = ++g_tel.seq;
    out->rtt_ms = (uint16_t)(rtt_ms > UINT16_MAX ? UINT16_MAX : rtt_ms);
    out->rtt_var_ms = (uint16_t)(rtt_var_ms > UINT16_MAX ? UINT16_MAX : rtt_var_ms);
    out->raw_loss_permille = (uint16_t)loss_pm;
    out->unrecovered_frames = g_tel.unrecovered_frames;
    out->delay_grad_ms = (int16_t)avg_grad_ms;
    out->active_sample_cnt = g_tel.active_sample_cnt;
    out->recv_kbps = (uint32_t)kbps;

    /* Reset per-window accumulators */
    g_tel.window_start_us = now_us;
    g_tel.window_bytes = 0;
    g_tel.expected_packets = 0;
    g_tel.missing_packets = 0;
    g_tel.unrecovered_frames = 0;
    g_tel.delay_grad_sum_us = 0;
    g_tel.active_sample_cnt = 0;

    PltUnlockMutex(&g_tel.lock);
}

/**
 * @file fluxlink_abr.h
 * @brief Zero-reconnect closed-loop ABR, budget-coupled dynamic FEC, IDR debounce,
 * low-bitrate smooth FPS throttle, and Still-Frame Refinement controller for Apollo.
 */
#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <mutex>

#include "fluxlink_proto.h"

namespace fluxlink {

  class AbrController {
  public:
    static AbrController &instance();

    /**
     * @brief Runtime kill-switch: FLUXLINK_DISABLE_ABR=1 disables FluxLink ABR.
     */
    bool disabled() const;

    void on_session_start(uint32_t ceiling_kbps, uint32_t ceiling_fps);
    void on_feedback(const flux_net_feedback_t &fb);

    /**
     * @brief Current total wire budget (video + FEC) in kbps.
     */
    uint32_t target_total_kbps() const;

    /**
     * @brief Current target video FPS (throttled smoothly under severe low-bitrate WAN).
     */
    uint32_t target_fps() const;

    /**
     * @brief Compute dynamic FEC percentage for a frame, strictly enforcing GF(2^8)
     * 255 total shard limit: data_shards + ceil(data_shards * fec / 100) <= 255.
     */
    uint32_t compute_frame_fec_pct(size_t data_shards, uint32_t fallback_pct) const;

    /**
     * @brief Debounce IDR requests (100ms during 5s startup grace, 450ms steady-state)
     * to avoid stalling initial renderer recreation while still stopping IDR storms.
     */
    bool should_allow_idr_request();
    bool should_allow_idr_request_at(std::chrono::steady_clock::time_point now);

    /**
     * @brief Smooth capture/encode frame pacing gate when FPS is throttled.
     */
    bool should_encode_frame(std::chrono::steady_clock::time_point now);

    /**
     * @brief Record whether a newly encoded frame represented motion or a quiet interval
     * (used to trigger 1-2 frame Still-Frame Refinement after 200ms of stillness).
     */
    void notify_encoded_frame(size_t encoded_bytes, bool had_new_image);

    /**
     * @brief Consume pending encoder bitrate/VBV update if change is material.
     * Returns true when the encoder should invoke reconfigure_bitrate().
     */
    bool consume_encoder_update(uint32_t &out_bitrate_kbps, uint32_t &out_vbv_increase_pct);

    /**
     * @brief Mark that the control client completed a v2 FLUX_HELLO handshake.
     */
    void set_proto_v2_active(bool active);
    bool proto_v2_active() const;

  private:
    AbrController();

    void recompute_video_bitrate_locked();

    mutable std::mutex mutex_;
    bool disabled_ = false;
    bool active_ = false;
    bool proto_v2_ = false;

    uint32_t ceiling_kbps_ = 50000;
    uint32_t ceiling_fps_ = 60;
    uint32_t target_total_kbps_ = 12000;
    uint32_t target_video_kbps_ = 10900;
    uint32_t last_applied_kbps_ = 0;
    uint32_t last_applied_vbv_pct_ = 0;
    uint32_t target_fec_pct_ = 10;
    uint32_t target_fps_ = 60;

    uint32_t last_seq_ = 0;
    bool has_seq_ = false;
    uint32_t clean_ticks_ = 0;
    uint32_t high_rate_ticks_ = 0;
    uint32_t queue_rise_streak_ = 0;
    uint32_t last_rtt_ms_ = 0;
    bool first_fb_logged_ = false;

    std::chrono::steady_clock::time_point session_start_time_{};
    std::chrono::steady_clock::time_point last_cut_time_{};
    std::chrono::steady_clock::time_point last_idr_time_{};
    std::chrono::steady_clock::time_point last_encode_time_{};
    std::chrono::steady_clock::time_point last_motion_time_{};
    std::chrono::steady_clock::time_point last_log_time_{};

    bool still_refine_pending_ = false;
    bool still_refine_applied_ = false;
    int still_refine_frames_left_ = 0;
    bool pending_reconfig_ = false;
    uint32_t pending_vbv_pct_ = 0;

    bool minimized_ = false;
    uint32_t pre_min_total_kbps_ = 0;
    uint32_t pre_min_fps_ = 0;
  };

}  // namespace fluxlink

/**
 * @file fluxlink_abr.cpp
 * @brief Zero-reconnect closed-loop ABR & budget-coupled dynamic FEC implementation.
 */
#include "fluxlink_abr.h"
#include "fluxlink_cursor.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>

#include "src/logging.h"

namespace fluxlink {

  namespace {
    constexpr uint32_t kBaseVbvIncreasePct = 30u;
    constexpr uint32_t kStillRefineVbvIncreasePct = 55u;
  }

  AbrController &AbrController::instance() {
    static AbrController inst;
    return inst;
  }

  AbrController::AbrController() {
    const char *val = std::getenv("FLUXLINK_DISABLE_ABR");
    disabled_ = (val != nullptr && std::strcmp(val, "1") == 0);
  }

  bool AbrController::disabled() const {
    return disabled_;
  }

  void AbrController::set_proto_v2_active(bool active) {
    std::lock_guard<std::mutex> lock(mutex_);
    proto_v2_ = active;
  }

  bool AbrController::proto_v2_active() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return proto_v2_;
  }

  void AbrController::on_session_start(uint32_t ceiling_kbps, uint32_t ceiling_fps) {
    std::lock_guard<std::mutex> lock(mutex_);
    const auto now = std::chrono::steady_clock::now();

    ceiling_kbps_ = std::max<uint32_t>(ceiling_kbps, 1500u);
    ceiling_fps_ = std::clamp<uint32_t>(ceiling_fps, 15u, 480u);
    // Slow Start: cap initial WAN burst to 12 Mbps; LAN fast-ramps immediately on first clean feedback.
    target_total_kbps_ = std::min<uint32_t>(ceiling_kbps_, 12000u);
    target_fec_pct_ = 10u;
    target_fps_ = ceiling_fps_;
    recompute_video_bitrate_locked();

    last_applied_kbps_ = ceiling_kbps_;
    last_applied_vbv_pct_ = kBaseVbvIncreasePct;
    pending_reconfig_ = (target_video_kbps_ + 250u < ceiling_kbps_);
    pending_vbv_pct_ = kBaseVbvIncreasePct;

    has_seq_ = false;
    last_seq_ = 0;
    clean_ticks_ = 0;
    high_rate_ticks_ = 0;
    queue_rise_streak_ = 0;
    last_rtt_ms_ = 0;
    first_fb_logged_ = false;
    last_cut_time_ = {};
    session_start_time_ = now;
    last_idr_time_ = {};
    last_encode_time_ = {};
    last_log_time_ = {};
    last_motion_time_ = now;
    still_refine_pending_ = false;
    still_refine_applied_ = false;
    still_refine_frames_left_ = 0;
    minimized_ = false;
    pre_min_total_kbps_ = 0;
    pre_min_fps_ = 0;
    active_ = true;

    BOOST_LOG(info) << "FluxLink ABR start: ceiling=" << ceiling_kbps_
                    << "kbps slow_start=" << target_video_kbps_
                    << "kbps fps=" << ceiling_fps_
                    << (disabled_ ? " (DISABLED by env)" : "");
  }

  void AbrController::recompute_video_bitrate_locked() {
    const uint64_t video = (static_cast<uint64_t>(target_total_kbps_) * 100ull) / (100ull + target_fec_pct_);
    const uint32_t floor_kbps = std::min<uint32_t>(1200u, ceiling_kbps_);
    target_video_kbps_ = static_cast<uint32_t>(std::clamp<uint64_t>(video, floor_kbps, ceiling_kbps_));
  }

  void AbrController::on_feedback(const flux_net_feedback_t &fb) {
    if (disabled_) {
      return;
    }
    if (fb.magic != FLUX_PROTO_MAGIC || fb.proto_ver != FLUX_PROTO_V2) {
      return;
    }

    std::lock_guard<std::mutex> lock(mutex_);
    if (!active_) {
      return;
    }
    if (has_seq_ && static_cast<int32_t>(fb.seq - last_seq_) <= 0) {
      return;
    }
    has_seq_ = true;
    last_seq_ = fb.seq;
    proto_v2_ = true;
    last_rtt_ms_ = fb.rtt_ms;

    const bool is_minimized = (fb.flags & FLUX_FB_FLAG_MINIMIZED) != 0u;
    if (is_minimized) {
      if (!minimized_) {
        pre_min_total_kbps_ = target_total_kbps_;
        pre_min_fps_ = target_fps_;
        minimized_ = true;
        BOOST_LOG(info) << "FluxLink ABR: entering minimized power-save mode (3fps / 2000kbps)";
      }
      target_fps_ = std::min<uint32_t>(ceiling_fps_, 3u);
      target_total_kbps_ = std::min<uint32_t>(ceiling_kbps_, 2000u);
      target_fec_pct_ = 10u;
      still_refine_pending_ = false;
      still_refine_frames_left_ = 0;
      recompute_video_bitrate_locked();
      if (target_video_kbps_ != last_applied_kbps_) {
        pending_reconfig_ = true;
        pending_vbv_pct_ = kBaseVbvIncreasePct;
      }
      return;
    } else if (minimized_) {
      minimized_ = false;
      const uint32_t restored = std::clamp<uint32_t>(pre_min_total_kbps_, 1500u, ceiling_kbps_);
      // Slow Start on resume from minimized power-save mode to avoid overflowing a cold TCP window.
      target_total_kbps_ = std::min<uint32_t>(restored, 12000u);
      target_fps_ = std::clamp<uint32_t>(pre_min_fps_, 15u, ceiling_fps_);
      clean_ticks_ = 0;
      queue_rise_streak_ = 0;
      recompute_video_bitrate_locked();
      pending_reconfig_ = true;
      pending_vbv_pct_ = kBaseVbvIncreasePct;
      CursorSync::instance().note_resume_from_idle();
      BOOST_LOG(info) << "FluxLink ABR: slow-start resume from minimized mode -> total="
                      << target_total_kbps_ << "kbps (ceiling_prev=" << restored << "kbps) fps=" << target_fps_;
    }

    const auto now = std::chrono::steady_clock::now();
    // Jitter-adaptive sustained queue-growth detection so scrolling bursts or
    // normal WAN variance (e.g. 78ms UDP) do not trigger false 28% rate cuts.
    const int32_t grad_thresh = std::clamp<int32_t>(static_cast<int32_t>(fb.rtt_var_ms) + 10, 12, 25);
    const bool sample_queue_up = (fb.active_sample_cnt >= 4u && fb.delay_grad_ms >= grad_thresh);
    if (sample_queue_up) {
      queue_rise_streak_++;
    } else {
      queue_rise_streak_ = 0;
    }
    const bool sustained_queue_rising = (queue_rise_streak_ >= 3u);
    const bool severe_congestion = fb.unrecovered_frames > 0
                                   || (fb.raw_loss_permille >= 15u && fb.delay_grad_ms > 4);
    const bool mild_congestion = !severe_congestion && sustained_queue_rising;
    const bool random_loss = !severe_congestion && !mild_congestion && fb.raw_loss_permille >= 5u;
    const bool lan_clean = fb.rtt_ms < 15u && fb.raw_loss_permille == 0u && fb.unrecovered_frames == 0u;
    const bool clean_link = fb.raw_loss_permille < 2u && fb.unrecovered_frames == 0u && !sample_queue_up;

    const uint32_t prev_video = target_video_kbps_;
    const uint32_t prev_fec = target_fec_pct_;

    const uint32_t wan_fec_floor = (fb.rtt_ms >= 45u) ? 18u : (fb.rtt_ms >= 35u ? 15u : 8u);
    if (severe_congestion) {
      clean_ticks_ = 0;
      high_rate_ticks_ = 0;
      queue_rise_streak_ = 0;
      if (last_cut_time_.time_since_epoch().count() == 0
          || now - last_cut_time_ >= std::chrono::milliseconds(250)) {
        target_total_kbps_ = std::max<uint32_t>(1500u, (target_total_kbps_ * 75u) / 100u);
        last_cut_time_ = now;
      }
      // Moderate FEC on congestion so total wire rate truly drops instead of amplifying congestion.
      if (fb.raw_loss_permille >= 30u || fb.unrecovered_frames > 0) {
        target_fec_pct_ = 30u;
      } else {
        target_fec_pct_ = 22u;
      }
    } else if (mild_congestion) {
      clean_ticks_ = 0;
      high_rate_ticks_ = 0;
      if (last_cut_time_.time_since_epoch().count() == 0
          || now - last_cut_time_ >= std::chrono::milliseconds(400)) {
        target_total_kbps_ = std::max<uint32_t>(1500u, (target_total_kbps_ * 88u) / 100u);
        last_cut_time_ = now;
      }
      target_fec_pct_ = std::clamp<uint32_t>(target_fec_pct_, std::max<uint32_t>(10u, wan_fec_floor), 20u);
    } else if (random_loss) {
      clean_ticks_ = 0;
      high_rate_ticks_ = 0;
      // Raise FEC up to 35% cap while deducting its share from video bitrate.
      target_fec_pct_ = std::clamp<uint32_t>((fb.raw_loss_permille * 2u) / 1u + 15u, std::max<uint32_t>(22u, wan_fec_floor), 35u);
      const uint32_t cut_loss_thresh = (fb.rtt_ms >= 35u) ? 30u : 20u;
      if (fb.raw_loss_permille >= cut_loss_thresh) {
        target_total_kbps_ = std::max<uint32_t>(1500u, (target_total_kbps_ * 92u) / 100u);
      }
    } else if (lan_clean) {
      clean_ticks_++;
      target_fec_pct_ = 8u;
      if (target_total_kbps_ < ceiling_kbps_) {
        const uint32_t bump = std::max<uint32_t>(2000u, (target_total_kbps_ * 35u) / 100u);
        target_total_kbps_ = std::min<uint32_t>(ceiling_kbps_, target_total_kbps_ + bump);
      }
    } else if (clean_link) {
      clean_ticks_++;
      const uint32_t floor_fec = (fb.rtt_ms >= 35u) ? wan_fec_floor : 8u;
      target_fec_pct_ = (target_fec_pct_ > floor_fec) ? std::max<uint32_t>(floor_fec, target_fec_pct_ - 5u) : floor_fec;
      if (clean_ticks_ >= 6u && target_total_kbps_ < ceiling_kbps_) {
        const uint32_t bump = std::max<uint32_t>(1000u, (target_total_kbps_ * 12u) / 100u);
        target_total_kbps_ = std::min<uint32_t>(ceiling_kbps_, target_total_kbps_ + bump);
        clean_ticks_ = 3u;
      }
    } else {
      // Mild jitter (2-4‰ loss, no sustained queue growth)
      clean_ticks_ = 0;
      target_fec_pct_ = std::clamp<uint32_t>(target_fec_pct_, std::max<uint32_t>(12u, wan_fec_floor), 22u);
    }

    recompute_video_bitrate_locked();

    // Smooth low-bitrate FPS throttle to preserve per-frame sharpness under severe WAN.
    if (target_video_kbps_ < 3000u && fb.rtt_ms > 80u) {
      high_rate_ticks_ = 0;
      target_fps_ = std::min<uint32_t>(ceiling_fps_, 30u);
    } else if (target_video_kbps_ < 4000u && fb.rtt_ms > 80u) {
      high_rate_ticks_ = 0;
      target_fps_ = std::min<uint32_t>(ceiling_fps_, 45u);
    } else if (target_video_kbps_ >= 6000u) {
      high_rate_ticks_++;
      if (high_rate_ticks_ >= 15u) {  // ~3s steady
        target_fps_ = ceiling_fps_;
      }
    }

    const uint32_t diff = target_video_kbps_ > last_applied_kbps_
                            ? (target_video_kbps_ - last_applied_kbps_)
                            : (last_applied_kbps_ - target_video_kbps_);
    if (diff >= 250u || (last_applied_kbps_ > 0 && diff * 20u >= last_applied_kbps_)) {
      pending_reconfig_ = true;
      pending_vbv_pct_ = kBaseVbvIncreasePct;
    }

    const bool log_first = !first_fb_logged_;
    const bool changed = (prev_video != target_video_kbps_ || prev_fec != target_fec_pct_);
    const bool log_interval_ok = (last_log_time_.time_since_epoch().count() == 0
                                  || now - last_log_time_ >= std::chrono::milliseconds(1000));
    if (log_first || (changed && log_interval_ok)) {
      first_fb_logged_ = true;
      last_log_time_ = now;
      BOOST_LOG(info) << "FluxLink ABR: rtt=" << fb.rtt_ms
                      << "ms var=" << fb.rtt_var_ms
                      << "ms grad=" << fb.delay_grad_ms
                      << "ms loss=" << fb.raw_loss_permille
                      << "pm unrec=" << fb.unrecovered_frames
                      << " recv=" << fb.recv_kbps
                      << "kbps total=" << target_total_kbps_
                      << "kbps video=" << target_video_kbps_
                      << "kbps fec=" << target_fec_pct_
                      << "% fps=" << target_fps_
                      << " streak=" << queue_rise_streak_;
    } else if (changed) {
      BOOST_LOG(debug) << "FluxLink ABR: rtt=" << fb.rtt_ms
                       << "ms var=" << fb.rtt_var_ms
                       << "ms grad=" << fb.delay_grad_ms
                       << "ms loss=" << fb.raw_loss_permille
                       << "pm unrec=" << fb.unrecovered_frames
                       << " total=" << target_total_kbps_
                       << "kbps video=" << target_video_kbps_
                       << "kbps fec=" << target_fec_pct_
                       << "% fps=" << target_fps_;
    }
  }

  uint32_t AbrController::target_total_kbps() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return disabled_ ? ceiling_kbps_ : target_total_kbps_;
  }

  uint32_t AbrController::target_fps() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return disabled_ ? ceiling_fps_ : target_fps_;
  }

  uint32_t AbrController::compute_frame_fec_pct(size_t data_shards, uint32_t fallback_pct) const {
    std::lock_guard<std::mutex> lock(mutex_);
    if (disabled_ || !proto_v2_) {
      return fallback_pct;
    }
    uint32_t pct = std::clamp<uint32_t>(target_fec_pct_, 8u, 35u);
    if (data_shards > 0 && data_shards < 255u) {
      const size_t max_parity = 255u - data_shards;
      const uint32_t max_pct = static_cast<uint32_t>((max_parity * 100u) / data_shards);
      pct = std::min<uint32_t>(pct, max_pct);
    }
    return pct;
  }

  bool AbrController::should_allow_idr_request() {
    return should_allow_idr_request_at(std::chrono::steady_clock::now());
  }

  bool AbrController::should_allow_idr_request_at(std::chrono::steady_clock::time_point now) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (disabled_) {
      return true;
    }
    const bool in_startup_grace =
        (session_start_time_.time_since_epoch().count() != 0
         && now - session_start_time_ < std::chrono::seconds(5));
    const auto min_interval = in_startup_grace
                                ? std::chrono::milliseconds(100)
                                : std::chrono::milliseconds(450);
    if (last_idr_time_.time_since_epoch().count() == 0
        || now - last_idr_time_ >= min_interval) {
      last_idr_time_ = now;
      return true;
    }
    return false;
  }

  bool AbrController::should_encode_frame(std::chrono::steady_clock::time_point now) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (disabled_ || target_fps_ >= ceiling_fps_) {
      last_encode_time_ = now;
      return true;
    }
    const auto min_interval = std::chrono::microseconds(1'000'000u / std::max<uint32_t>(target_fps_, minimized_ ? 1u : 15u));
    if (last_encode_time_.time_since_epoch().count() == 0 || now - last_encode_time_ >= min_interval) {
      last_encode_time_ = now;
      return true;
    }
    return false;
  }

  void AbrController::notify_encoded_frame(size_t encoded_bytes, bool had_new_image) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (disabled_ || !active_) {
      return;
    }
    const auto now = std::chrono::steady_clock::now();
    // Heuristic: new frame larger than ~12KB indicates active window/scroll motion.
    if (had_new_image && encoded_bytes >= 12288u) {
      last_motion_time_ = now;
      still_refine_applied_ = false;
      still_refine_pending_ = false;
      still_refine_frames_left_ = 0;
      return;
    }
    if (!still_refine_applied_
        && target_video_kbps_ < 10000u
        && now - last_motion_time_ >= std::chrono::milliseconds(200)) {
      still_refine_pending_ = true;
      still_refine_applied_ = true;
      still_refine_frames_left_ = 2;
    }
  }

  bool AbrController::consume_encoder_update(uint32_t &out_bitrate_kbps, uint32_t &out_vbv_increase_pct) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (disabled_ || !active_) {
      return false;
    }
    if (still_refine_pending_) {
      still_refine_pending_ = false;
      out_bitrate_kbps = target_video_kbps_;
      out_vbv_increase_pct = kStillRefineVbvIncreasePct;  // Brief VBV relaxation to snap text edges crisp
      last_applied_vbv_pct_ = kStillRefineVbvIncreasePct;
      return true;
    }
    if (still_refine_frames_left_ > 0) {
      still_refine_frames_left_--;
      if (still_refine_frames_left_ == 0 && last_applied_vbv_pct_ != kBaseVbvIncreasePct) {
        out_bitrate_kbps = target_video_kbps_;
        out_vbv_increase_pct = kBaseVbvIncreasePct;
        last_applied_vbv_pct_ = kBaseVbvIncreasePct;
        return true;
      }
    }
    if (!pending_reconfig_) {
      return false;
    }
    pending_reconfig_ = false;
    out_bitrate_kbps = target_video_kbps_;
    out_vbv_increase_pct = pending_vbv_pct_;
    last_applied_kbps_ = target_video_kbps_;
    last_applied_vbv_pct_ = pending_vbv_pct_;
    return true;
  }

}  // namespace fluxlink

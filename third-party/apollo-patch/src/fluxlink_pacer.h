/**
 * @file fluxlink_pacer.h
 * @brief High-precision UDP packet pacer helpers for Apollo videoBroadcastThread.
 */
#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>

namespace platf {
  struct high_precision_timer;
}

namespace fluxlink {

  /**
   * @brief Monotonic 32-bit wrapped microsecond timestamp for delay-gradient telemetry.
   * Never returns 0 (0 means "unset").
   */
  uint32_t now_us32();

  /**
   * @brief Runtime kill-switch: FLUXLINK_DISABLE_PACING=1 disables FluxLink pacing.
   */
  bool pacing_disabled();

  struct PacingPlan {
    bool enabled = false;
    size_t batch_size = 64;
    uint64_t packet_interval_ns = 0;
    uint64_t max_window_ns = 0;
  };

  /**
   * @brief Compute pacing parameters for a frame's shard burst.
   * Caps total pacing window strictly to min(4ms, 0.4 * frame_interval) so pacing
   * never overruns 60/120/144fps frame deadlines.
   */
  PacingPlan compute_pacing_plan(
    size_t frame_packets,
    size_t blocksize,
    uint32_t target_total_kbps,
    uint32_t fps
  );

  /**
   * @brief Sleep coarse interval via platform high-precision timer, then short
   * bounded spin (<= 600us) until `due`.
   */
  void wait_until_precise(
    platf::high_precision_timer *timer,
    std::chrono::steady_clock::time_point due
  );

}  // namespace fluxlink

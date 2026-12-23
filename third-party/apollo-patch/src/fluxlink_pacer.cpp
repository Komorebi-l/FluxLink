/**
 * @file fluxlink_pacer.cpp
 * @brief High-precision UDP packet pacer implementation.
 */
#include "fluxlink_pacer.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <thread>

#include "platform/common.h"

#ifdef _WIN32
  #ifndef WIN32_LEAN_AND_MEAN
    #define WIN32_LEAN_AND_MEAN
  #endif
  #include <windows.h>
#endif

namespace fluxlink {

  uint32_t now_us32() {
    auto us = std::chrono::duration_cast<std::chrono::microseconds>(
      std::chrono::steady_clock::now().time_since_epoch()
    ).count();
    uint32_t wrapped = static_cast<uint32_t>(us);
    return wrapped == 0 ? 1u : wrapped;
  }

  bool pacing_disabled() {
    static const bool disabled = []() {
      const char *val = std::getenv("FLUXLINK_DISABLE_PACING");
      return val != nullptr && std::strcmp(val, "1") == 0;
    }();
    return disabled;
  }

  PacingPlan compute_pacing_plan(
    size_t frame_packets,
    size_t blocksize,
    uint32_t target_total_kbps,
    uint32_t fps
  ) {
    PacingPlan plan;
    if (pacing_disabled() || frame_packets <= 8 || blocksize == 0) {
      return plan;
    }

    const uint32_t safe_fps = std::clamp<uint32_t>(fps, 15u, 480u);
    const uint64_t frame_interval_ns = 1'000'000'000ull / safe_fps;
    const uint64_t max_window_ns = std::min<uint64_t>(4'000'000ull, (frame_interval_ns * 4ull) / 10ull);

    const uint64_t pacing_kbps = std::max<uint64_t>(
      (static_cast<uint64_t>(target_total_kbps) * 135ull) / 100ull,
      6'000ull
    );
    const uint64_t bytes_per_sec = (pacing_kbps * 1000ull) / 8ull;
    if (bytes_per_sec == 0) {
      return plan;
    }

    uint64_t per_pkt_ns = (static_cast<uint64_t>(blocksize) * 1'000'000'000ull) / bytes_per_sec;
    const uint64_t max_per_pkt_ns = max_window_ns / std::max<size_t>(frame_packets, 1);
    per_pkt_ns = std::min<uint64_t>(per_pkt_ns, max_per_pkt_ns);

    if (per_pkt_ns < 15'000ull) {
      // Very high bitrate link: micro-burst is already negligible.
      return plan;
    }

    plan.enabled = true;
    plan.batch_size = 5;  // 4-6 packet bursts
    plan.packet_interval_ns = per_pkt_ns;
    plan.max_window_ns = max_window_ns;
    return plan;
  }

  void wait_until_precise(
    platf::high_precision_timer *timer,
    std::chrono::steady_clock::time_point due
  ) {
    using namespace std::chrono;
    constexpr auto kSpinThreshold = microseconds(600);

    auto now = steady_clock::now();
    if (now >= due) {
      return;
    }

    auto remaining = due - now;
    if (remaining > kSpinThreshold && timer && *timer) {
      timer->sleep_for(remaining - kSpinThreshold);
    }

    // Short bounded tail-spin for sub-millisecond accuracy on Windows.
    const auto spin_cap = steady_clock::now() + kSpinThreshold;
    while (steady_clock::now() < due && steady_clock::now() < spin_cap) {
#ifdef _WIN32
      YieldProcessor();
#else
      std::this_thread::yield();
#endif
    }
  }

}  // namespace fluxlink

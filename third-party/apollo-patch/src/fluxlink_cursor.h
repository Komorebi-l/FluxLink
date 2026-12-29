/**
 * @file fluxlink_cursor.h
 * @brief Host-side local hardware cursor extraction, caching, RLE encoding, and warp detection.
 */
#pragma once

#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <deque>
#include <list>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <vector>

#include "fluxlink_proto.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <dxgi1_2.h>
#endif

namespace fluxlink {

struct CursorOutboundMsg {
  uint16_t ptype = 0;
  std::vector<uint8_t> body;
};

class CursorSync {
public:
  static CursorSync &instance();

  bool is_supported() const;
  bool is_local_cursor_active() const;
  bool is_session_local_cursor_enabled() const;

  void on_hello(bool proto_v2_ok);
  void on_session_stop();
  void set_client_local_cursor(bool enabled);

  void note_client_mouse_input(float x, float y, int width, int height);
  void note_client_relative_input();
  void note_resume_from_idle();

#ifdef _WIN32
  void on_dxgi_shape(const uint8_t *data, size_t size, const DXGI_OUTDUPL_POINTER_SHAPE_INFO &info, bool visible);
  void on_dxgi_position(int x, int y, int display_w, int display_h, bool visible);
  void on_dxgi_frame(int offset_x, int offset_y, int display_w, int display_h, bool had_mouse_update, bool hw_pointer_visible);
  void poll_win32_cursor(int offset_x, int offset_y, int display_w, int display_h);
#endif

  bool pop_outbound(CursorOutboundMsg &out);

private:
  CursorSync();

  struct CachedShape {
    std::vector<uint8_t> rgba;
    uint16_t width = 0;
    uint16_t height = 0;
    int16_t hot_x = 0;
    int16_t hot_y = 0;
    bool visible = true;
    uint16_t flags = 0;
    uint64_t hash = 0;
  };

  void enqueue_locked(uint16_t ptype, std::vector<uint8_t> body);
  void submit_rgba_shape(std::vector<uint8_t> rgba,
                         uint16_t w,
                         uint16_t h,
                         int16_t hot_x,
                         int16_t hot_y,
                         bool visible,
                         uint16_t flags);
  void handle_position_update(int x, int y, int display_w, int display_h, bool visible);
  void touch_lru_locked(uint64_t hash);
  void send_shape_or_set_locked(const CachedShape &shape);

  bool kill_switch_ = false;
  std::atomic<bool> proto_v2_active_ {false};
  std::atomic<bool> client_local_cursor_ {false};

  std::mutex mutex_;

  // 64-entry LRU of cursor hashes already sent to the current client
  std::list<uint64_t> sent_lru_;
  std::unordered_map<uint64_t, std::list<uint64_t>::iterator> sent_lru_map_;

  CachedShape last_shape_;
  bool has_last_shape_ = false;
  uint64_t last_sent_hash_ = 0;
  bool last_sent_visible_ = true;

  std::deque<CursorOutboundMsg> outbound_;

  // Position & warp detection
  bool has_last_pos_ = false;
  int last_pos_x_ = 0;
  int last_pos_y_ = 0;
  uint32_t warp_seq_ = 0;
  std::chrono::steady_clock::time_point last_client_input_tp_ {};
  std::chrono::steady_clock::time_point last_warp_tp_ {};

#ifdef _WIN32
  HCURSOR last_hcursor_ = nullptr;
  std::chrono::steady_clock::time_point last_wgc_poll_tp_ {};
  std::atomic<bool> sw_cursor_fallback_ {false};
  std::chrono::steady_clock::time_point last_dxgi_hw_cursor_tp_ {};
  std::chrono::steady_clock::time_point last_sw_check_tp_ {};
  std::chrono::steady_clock::time_point sw_cursor_grace_until_tp_ {};
  bool has_last_dxgi_screen_pos_ = false;
  int last_dxgi_screen_x_ = 0;
  int last_dxgi_screen_y_ = 0;
  uint8_t sw_cursor_confirm_hits_ = 0;
#endif
};

}  // namespace fluxlink

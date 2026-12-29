/**
 * @file fluxlink_cursor.cpp
 * @brief Host-side local hardware cursor extraction, caching, RLE encoding, and warp detection.
 */
#include "fluxlink_cursor.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "src/logging.h"

namespace fluxlink {
namespace {

constexpr size_t kMaxOutboundQueue = 32;
constexpr auto kClientInputWarpSuppress = std::chrono::milliseconds(120);
constexpr auto kWarpCooldown = std::chrono::milliseconds(80);
constexpr auto kWgcPollInterval = std::chrono::milliseconds(8);
constexpr auto kSwCursorCheckInterval = std::chrono::milliseconds(100);
constexpr auto kSwCursorInputWindow = std::chrono::milliseconds(600);
constexpr auto kSwCursorNoHwThreshold = std::chrono::milliseconds(450);
constexpr int kSwCursorMoveDeltaPx = 3;
constexpr int kWarpJumpThresholdPx = 12;

uint64_t fnv1a_hash(uint16_t w, uint16_t h, int16_t hot_x, int16_t hot_y, const std::vector<uint8_t> &rgba) {
  uint64_t hash = 14695981039346656037ULL;
  auto mix_bytes = [&hash](const void *ptr, size_t len) {
    const auto *p = static_cast<const uint8_t *>(ptr);
    for (size_t i = 0; i < len; ++i) {
      hash ^= static_cast<uint64_t>(p[i]);
      hash *= 1099511628211ULL;
    }
  };
  mix_bytes(&w, sizeof(w));
  mix_bytes(&h, sizeof(h));
  mix_bytes(&hot_x, sizeof(hot_x));
  mix_bytes(&hot_y, sizeof(hot_y));
  if (!rgba.empty()) {
    mix_bytes(rgba.data(), rgba.size());
  }
  return hash == 0 ? 1ULL : hash;
}

void apply_white_outline_1px(std::vector<uint8_t> &rgba, const std::vector<uint8_t> &xor_core, int w, int h) {
  if (w <= 0 || h <= 0 || xor_core.size() != static_cast<size_t>(w) * static_cast<size_t>(h)) {
    return;
  }
  for (int y = 0; y < h; ++y) {
    for (int x = 0; x < w; ++x) {
      const size_t idx = static_cast<size_t>(y) * static_cast<size_t>(w) + static_cast<size_t>(x);
      if (rgba[idx * 4u + 3u] != 0) {
        continue;
      }
      bool adj_xor = false;
      for (int dy = -1; dy <= 1 && !adj_xor; ++dy) {
        const int ny = y + dy;
        if (ny < 0 || ny >= h) {
          continue;
        }
        for (int dx = -1; dx <= 1; ++dx) {
          if (dx == 0 && dy == 0) {
            continue;
          }
          const int nx = x + dx;
          if (nx < 0 || nx >= w) {
            continue;
          }
          if (xor_core[static_cast<size_t>(ny) * static_cast<size_t>(w) + static_cast<size_t>(nx)]) {
            adj_xor = true;
            break;
          }
        }
      }
      if (adj_xor) {
        rgba[idx * 4u + 0u] = 255;
        rgba[idx * 4u + 1u] = 255;
        rgba[idx * 4u + 2u] = 255;
        rgba[idx * 4u + 3u] = 255;
      }
    }
  }
}

void downscale_rgba_if_needed(std::vector<uint8_t> &rgba,
                              uint16_t &w,
                              uint16_t &h,
                              int16_t &hot_x,
                              int16_t &hot_y) {
  if (w == 0 || h == 0 || (w <= FLUX_CURSOR_MAX_DIM && h <= FLUX_CURSOR_MAX_DIM)) {
    return;
  }
  const double sx = static_cast<double>(FLUX_CURSOR_MAX_DIM) / static_cast<double>(w);
  const double sy = static_cast<double>(FLUX_CURSOR_MAX_DIM) / static_cast<double>(h);
  const double scale = std::min(sx, sy);
  const uint16_t nw = static_cast<uint16_t>(std::clamp<int>(static_cast<int>(std::lround(w * scale)), 1, FLUX_CURSOR_MAX_DIM));
  const uint16_t nh = static_cast<uint16_t>(std::clamp<int>(static_cast<int>(std::lround(h * scale)), 1, FLUX_CURSOR_MAX_DIM));

  std::vector<uint8_t> out(static_cast<size_t>(nw) * static_cast<size_t>(nh) * 4u, 0);
  for (uint16_t y = 0; y < nh; ++y) {
    const uint16_t src_y = std::min<uint16_t>(h - 1, static_cast<uint16_t>((static_cast<uint32_t>(y) * h) / nh));
    for (uint16_t x = 0; x < nw; ++x) {
      const uint16_t src_x = std::min<uint16_t>(w - 1, static_cast<uint16_t>((static_cast<uint32_t>(x) * w) / nw));
      const size_t sidx = (static_cast<size_t>(src_y) * w + src_x) * 4u;
      const size_t didx = (static_cast<size_t>(y) * nw + x) * 4u;
      std::memcpy(out.data() + didx, rgba.data() + sidx, 4u);
    }
  }

  hot_x = static_cast<int16_t>(std::clamp<int>(static_cast<int>(std::lround(hot_x * static_cast<double>(nw) / w)), 0, nw - 1));
  hot_y = static_cast<int16_t>(std::clamp<int>(static_cast<int>(std::lround(hot_y * static_cast<double>(nh) / h)), 0, nh - 1));
  w = nw;
  h = nh;
  rgba.swap(out);
}

#ifdef _WIN32
bool convert_mono_mask_to_rgba(const uint8_t *and_plane,
                               const uint8_t *xor_plane,
                               int w,
                               int h,
                               size_t pitch,
                               std::vector<uint8_t> &rgba_out,
                               bool &had_xor_out) {
  if (w <= 0 || h <= 0 || pitch == 0 || !and_plane || !xor_plane) {
    return false;
  }
  rgba_out.assign(static_cast<size_t>(w) * static_cast<size_t>(h) * 4u, 0);
  std::vector<uint8_t> xor_core(static_cast<size_t>(w) * static_cast<size_t>(h), 0);
  had_xor_out = false;

  for (int y = 0; y < h; ++y) {
    const uint8_t *and_row = and_plane + static_cast<size_t>(y) * pitch;
    const uint8_t *xor_row = xor_plane + static_cast<size_t>(y) * pitch;
    for (int x = 0; x < w; ++x) {
      const uint8_t mask = static_cast<uint8_t>(0x80u >> (x & 7));
      const bool and_bit = (and_row[x >> 3] & mask) != 0;
      const bool xor_bit = (xor_row[x >> 3] & mask) != 0;
      const size_t px_idx = static_cast<size_t>(y) * static_cast<size_t>(w) + static_cast<size_t>(x);
      uint8_t *dst = rgba_out.data() + px_idx * 4u;

      if (and_bit && !xor_bit) {
        // Transparent
        dst[0] = dst[1] = dst[2] = dst[3] = 0;
      } else if (!and_bit && !xor_bit) {
        // Opaque black
        dst[0] = dst[1] = dst[2] = 0;
        dst[3] = 255;
      } else if (!and_bit && xor_bit) {
        // Opaque white
        dst[0] = dst[1] = dst[2] = dst[3] = 255;
      } else {
        // AND=1, XOR=1: invert -> convert to black core + 1px white outline for dark IDE visibility
        dst[0] = dst[1] = dst[2] = 0;
        dst[3] = 255;
        xor_core[px_idx] = 1;
        had_xor_out = true;
      }
    }
  }

  if (had_xor_out) {
    apply_white_outline_1px(rgba_out, xor_core, w, h);
  }
  return true;
}

bool read_bitmap_1bpp_topdown(HDC hdc, HBITMAP hbm, int w, int total_h, size_t &pitch_out, std::vector<uint8_t> &bits_out) {
  if (!hbm || w <= 0 || total_h <= 0) {
    return false;
  }
  const size_t pitch = ((static_cast<size_t>(w) + 31u) / 32u) * 4u;
  bits_out.assign(pitch * static_cast<size_t>(total_h), 0);

  struct MonoBitmapInfo {
    BITMAPINFOHEADER bmiHeader;
    RGBQUAD bmiColors[2];
  } bi {};
  bi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
  bi.bmiHeader.biWidth = w;
  bi.bmiHeader.biHeight = -total_h;  // top-down
  bi.bmiHeader.biPlanes = 1;
  bi.bmiHeader.biBitCount = 1;
  bi.bmiHeader.biCompression = BI_RGB;
  bi.bmiColors[0] = {0, 0, 0, 0};
  bi.bmiColors[1] = {255, 255, 255, 0};

  if (GetDIBits(hdc, hbm, 0, static_cast<UINT>(total_h), bits_out.data(), reinterpret_cast<BITMAPINFO *>(&bi), DIB_RGB_COLORS) == 0) {
    return false;
  }
  pitch_out = pitch;
  return true;
}
#endif

}  // namespace

CursorSync &CursorSync::instance() {
  static CursorSync s_instance;
  return s_instance;
}

CursorSync::CursorSync() {
  const char *disable = std::getenv("FLUXLINK_DISABLE_LOCAL_CURSOR");
  if (disable && std::strcmp(disable, "1") == 0) {
    kill_switch_ = true;
    BOOST_LOG(info) << "FluxLink local cursor disabled via FLUXLINK_DISABLE_LOCAL_CURSOR=1";
  }
}

bool CursorSync::is_supported() const {
  return !kill_switch_;
}

bool CursorSync::is_session_local_cursor_enabled() const {
  return !kill_switch_ &&
         proto_v2_active_.load(std::memory_order_acquire) &&
         client_local_cursor_.load(std::memory_order_acquire);
}

bool CursorSync::is_local_cursor_active() const {
  if (!is_session_local_cursor_enabled()) {
    return false;
  }
#ifdef _WIN32
  // CRITICAL: when falling back to DWM software cursor, immediately return false
  // so DXGI capture resumes blending the cursor into the video stream and both ends
  // can never hide the cursor simultaneously.
  if (sw_cursor_fallback_.load(std::memory_order_acquire)) {
    return false;
  }
#endif
  return true;
}

void CursorSync::on_hello(bool proto_v2_ok) {
  std::lock_guard<std::mutex> lock(mutex_);
  proto_v2_active_.store(proto_v2_ok && !kill_switch_, std::memory_order_release);
  sent_lru_.clear();
  sent_lru_map_.clear();
  last_sent_hash_ = 0;
  outbound_.clear();
#ifdef _WIN32
  last_hcursor_ = nullptr;
  sw_cursor_fallback_.store(false, std::memory_order_release);
  last_dxgi_hw_cursor_tp_ = {};
  last_sw_check_tp_ = {};
  sw_cursor_grace_until_tp_ = std::chrono::steady_clock::now() + std::chrono::milliseconds(1800);
  has_last_dxgi_screen_pos_ = false;
  sw_cursor_confirm_hits_ = 0;
#endif
}

void CursorSync::on_session_stop() {
  std::lock_guard<std::mutex> lock(mutex_);
  proto_v2_active_.store(false, std::memory_order_release);
  client_local_cursor_.store(false, std::memory_order_release);
  sent_lru_.clear();
  sent_lru_map_.clear();
  outbound_.clear();
  last_sent_hash_ = 0;
  last_sent_visible_ = true;
  has_last_pos_ = false;
#ifdef _WIN32
  last_hcursor_ = nullptr;
  sw_cursor_fallback_.store(false, std::memory_order_release);
  last_dxgi_hw_cursor_tp_ = {};
  last_sw_check_tp_ = {};
  sw_cursor_grace_until_tp_ = {};
  has_last_dxgi_screen_pos_ = false;
  sw_cursor_confirm_hits_ = 0;
#endif
}

void CursorSync::set_client_local_cursor(bool enabled) {
  std::lock_guard<std::mutex> lock(mutex_);
  const bool next = enabled && !kill_switch_;
  const bool prev = client_local_cursor_.exchange(next, std::memory_order_acq_rel);
  if (next && !prev) {
    BOOST_LOG(info) << "FluxLink local cursor enabled by client";
    sent_lru_.clear();
    sent_lru_map_.clear();
    last_sent_hash_ = 0;
#ifdef _WIN32
    last_hcursor_ = nullptr;
    sw_cursor_fallback_.store(false, std::memory_order_release);
    last_dxgi_hw_cursor_tp_ = {};
    last_sw_check_tp_ = {};
    sw_cursor_grace_until_tp_ = std::chrono::steady_clock::now() + std::chrono::milliseconds(1800);
    has_last_dxgi_screen_pos_ = false;
    sw_cursor_confirm_hits_ = 0;
#endif
    if (has_last_shape_ && proto_v2_active_.load(std::memory_order_acquire)) {
      send_shape_or_set_locked(last_shape_);
    }
  } else if (!next && prev) {
    BOOST_LOG(info) << "FluxLink local cursor paused by client (e.g. relative/3D mode)";
    outbound_.clear();
  }
}

void CursorSync::note_resume_from_idle() {
  std::lock_guard<std::mutex> lock(mutex_);
#ifdef _WIN32
  sw_cursor_grace_until_tp_ = std::chrono::steady_clock::now() + std::chrono::milliseconds(1800);
  sw_cursor_confirm_hits_ = 0;
#endif
}

void CursorSync::note_client_mouse_input(float x, float y, int width, int height) {
  (void) x;
  (void) y;
  (void) width;
  (void) height;
  const auto now = std::chrono::steady_clock::now();
  std::lock_guard<std::mutex> lock(mutex_);
#ifdef _WIN32
  if (last_client_input_tp_.time_since_epoch().count() != 0 &&
      (now - last_client_input_tp_) >= std::chrono::seconds(5)) {
    sw_cursor_grace_until_tp_ = now + std::chrono::milliseconds(1800);
    sw_cursor_confirm_hits_ = 0;
  }
#endif
  last_client_input_tp_ = now;
}

void CursorSync::note_client_relative_input() {
  const auto now = std::chrono::steady_clock::now();
  std::lock_guard<std::mutex> lock(mutex_);
#ifdef _WIN32
  if (last_client_input_tp_.time_since_epoch().count() != 0 &&
      (now - last_client_input_tp_) >= std::chrono::seconds(5)) {
    sw_cursor_grace_until_tp_ = now + std::chrono::milliseconds(1800);
    sw_cursor_confirm_hits_ = 0;
  }
#endif
  last_client_input_tp_ = now;
}

void CursorSync::enqueue_locked(uint16_t ptype, std::vector<uint8_t> body) {
  if (outbound_.size() >= kMaxOutboundQueue) {
    outbound_.pop_front();
  }
  outbound_.push_back(CursorOutboundMsg {ptype, std::move(body)});
}

void CursorSync::touch_lru_locked(uint64_t hash) {
  auto it = sent_lru_map_.find(hash);
  if (it != sent_lru_map_.end()) {
    sent_lru_.erase(it->second);
    sent_lru_.push_front(hash);
    it->second = sent_lru_.begin();
    return;
  }
  if (sent_lru_.size() >= FLUX_CURSOR_LRU_CAPACITY) {
    const uint64_t evicted = sent_lru_.back();
    sent_lru_.pop_back();
    sent_lru_map_.erase(evicted);
  }
  sent_lru_.push_front(hash);
  sent_lru_map_.emplace(hash, sent_lru_.begin());
}

void CursorSync::send_shape_or_set_locked(const CachedShape &shape) {
  if (shape.hash == 0 || shape.width == 0 || shape.height == 0 || shape.rgba.empty()) {
    return;
  }

  if (sent_lru_map_.find(shape.hash) != sent_lru_map_.end()) {
    touch_lru_locked(shape.hash);
    if (shape.hash != last_sent_hash_ || shape.visible != last_sent_visible_) {
      flux_cursor_set_t set_msg {};
      set_msg.hash = shape.hash;
      set_msg.visible = shape.visible ? 1u : 0u;
      std::vector<uint8_t> body(sizeof(set_msg));
      std::memcpy(body.data(), &set_msg, sizeof(set_msg));
      enqueue_locked(FLUX_PTYPE_CURSOR_SET, std::move(body));
      last_sent_hash_ = shape.hash;
      last_sent_visible_ = shape.visible;
    }
    return;
  }

  const size_t pixel_count = static_cast<size_t>(shape.width) * static_cast<size_t>(shape.height);
  const size_t raw_bytes = shape.rgba.size();
  std::vector<uint8_t> rle_buf(raw_bytes + raw_bytes / 16u + 64u);
  const size_t rle_len = flux_cursor_rle_encode(shape.rgba.data(), pixel_count, rle_buf.data(), rle_buf.size());

  const bool use_rle = (rle_len > 0 && rle_len < raw_bytes);
  const uint8_t *payload_ptr = use_rle ? rle_buf.data() : shape.rgba.data();
  const size_t payload_len = use_rle ? rle_len : raw_bytes;
  if (payload_len > FLUX_CURSOR_MAX_PAYLOAD) {
    return;
  }

  flux_cursor_shape_hdr_t hdr {};
  hdr.hash = shape.hash;
  hdr.width = shape.width;
  hdr.height = shape.height;
  hdr.hot_x = shape.hot_x;
  hdr.hot_y = shape.hot_y;
  hdr.visible = shape.visible ? 1u : 0u;
  hdr.encoding = use_rle ? FLUX_CURSOR_ENC_RLE_RGBA : FLUX_CURSOR_ENC_RAW_RGBA;
  hdr.flags = shape.flags;
  hdr.payload_len = static_cast<uint32_t>(payload_len);

  std::vector<uint8_t> body(sizeof(hdr) + payload_len);
  std::memcpy(body.data(), &hdr, sizeof(hdr));
  std::memcpy(body.data() + sizeof(hdr), payload_ptr, payload_len);
  enqueue_locked(FLUX_PTYPE_CURSOR_SHAPE, std::move(body));

  touch_lru_locked(shape.hash);
  last_sent_hash_ = shape.hash;
  last_sent_visible_ = shape.visible;
}

void CursorSync::submit_rgba_shape(std::vector<uint8_t> rgba,
                                   uint16_t w,
                                   uint16_t h,
                                   int16_t hot_x,
                                   int16_t hot_y,
                                   bool visible,
                                   uint16_t flags) {
  if (kill_switch_ || w == 0 || h == 0 || rgba.size() != static_cast<size_t>(w) * static_cast<size_t>(h) * 4u) {
    return;
  }

  downscale_rgba_if_needed(rgba, w, h, hot_x, hot_y);
  const uint64_t hash = fnv1a_hash(w, h, hot_x, hot_y, rgba);

  std::lock_guard<std::mutex> lock(mutex_);
  last_shape_.rgba = std::move(rgba);
  last_shape_.width = w;
  last_shape_.height = h;
  last_shape_.hot_x = hot_x;
  last_shape_.hot_y = hot_y;
  last_shape_.visible = visible;
  last_shape_.flags = flags;
  last_shape_.hash = hash;
  has_last_shape_ = true;

  if (!is_session_local_cursor_enabled()) {
    return;
  }
#ifdef _WIN32
  if (visible && sw_cursor_fallback_.exchange(false, std::memory_order_acq_rel)) {
    sw_cursor_confirm_hits_ = 0;
    BOOST_LOG(info) << "FluxLink DXGI cursor shape received; re-enabling client local cursor";
  }
#endif
  send_shape_or_set_locked(last_shape_);
}

void CursorSync::handle_position_update(int x, int y, int display_w, int display_h, bool visible) {
  std::lock_guard<std::mutex> lock(mutex_);
  const bool active = is_local_cursor_active();
  if (active && visible != last_sent_visible_ && (last_sent_hash_ != 0 || !visible)) {
    flux_cursor_set_t set_msg {};
    set_msg.hash = last_sent_hash_;
    set_msg.visible = visible ? 1u : 0u;
    std::vector<uint8_t> body(sizeof(set_msg));
    std::memcpy(body.data(), &set_msg, sizeof(set_msg));
    enqueue_locked(FLUX_PTYPE_CURSOR_SET, std::move(body));
    last_sent_visible_ = visible;
  }

  if (active && visible && display_w > 1 && display_h > 1 && x >= 0 && x < display_w && y >= 0 && y < display_h) {
    const auto now = std::chrono::steady_clock::now();
    const bool outside_client_window =
      last_client_input_tp_.time_since_epoch().count() == 0 ||
      (now - last_client_input_tp_) >= kClientInputWarpSuppress;
    const bool cooldown_ok =
      last_warp_tp_.time_since_epoch().count() == 0 ||
      (now - last_warp_tp_) >= kWarpCooldown;

    if (has_last_pos_ && outside_client_window && cooldown_ok &&
        (std::abs(x - last_pos_x_) > kWarpJumpThresholdPx || std::abs(y - last_pos_y_) > kWarpJumpThresholdPx)) {
      flux_cursor_warp_t warp {};
      warp.norm_x = static_cast<uint16_t>(std::clamp<int>(
        static_cast<int>(std::lround(static_cast<double>(x) * 65535.0 / static_cast<double>(display_w - 1))),
        0,
        65535));
      warp.norm_y = static_cast<uint16_t>(std::clamp<int>(
        static_cast<int>(std::lround(static_cast<double>(y) * 65535.0 / static_cast<double>(display_h - 1))),
        0,
        65535));
      warp.seq = ++warp_seq_;
      std::vector<uint8_t> body(sizeof(warp));
      std::memcpy(body.data(), &warp, sizeof(warp));
      enqueue_locked(FLUX_PTYPE_CURSOR_WARP, std::move(body));
      last_warp_tp_ = now;
    }

    last_pos_x_ = x;
    last_pos_y_ = y;
    has_last_pos_ = true;
  }
}

bool CursorSync::pop_outbound(CursorOutboundMsg &out) {
  std::lock_guard<std::mutex> lock(mutex_);
  if (outbound_.empty()) {
    return false;
  }
  out = std::move(outbound_.front());
  outbound_.pop_front();
  return true;
}

#ifdef _WIN32
void CursorSync::on_dxgi_shape(const uint8_t *data, size_t size, const DXGI_OUTDUPL_POINTER_SHAPE_INFO &info, bool visible) {
  if (kill_switch_ || !data || size == 0 || info.Width == 0 || info.Height == 0) {
    return;
  }

  const int w = static_cast<int>(info.Width);
  int h = static_cast<int>(info.Height);
  const int16_t hot_x = static_cast<int16_t>(std::clamp<LONG>(info.HotSpot.x, 0, w > 0 ? w - 1 : 0));
  int16_t hot_y = 0;
  std::vector<uint8_t> rgba;
  uint16_t flags = 0;

  if (info.Type == DXGI_OUTDUPL_POINTER_SHAPE_TYPE_COLOR) {
    hot_y = static_cast<int16_t>(std::clamp<LONG>(info.HotSpot.y, 0, h > 0 ? h - 1 : 0));
    if (size < static_cast<size_t>(h) * static_cast<size_t>(info.Pitch)) {
      return;
    }
    rgba.assign(static_cast<size_t>(w) * static_cast<size_t>(h) * 4u, 0);
    for (int y = 0; y < h; ++y) {
      const uint8_t *src = data + static_cast<size_t>(y) * info.Pitch;
      uint8_t *dst = rgba.data() + static_cast<size_t>(y) * static_cast<size_t>(w) * 4u;
      for (int x = 0; x < w; ++x) {
        // DXGI color cursor is BGRA -> convert to RGBA
        dst[x * 4u + 0u] = src[x * 4u + 2u];
        dst[x * 4u + 1u] = src[x * 4u + 1u];
        dst[x * 4u + 2u] = src[x * 4u + 0u];
        dst[x * 4u + 3u] = src[x * 4u + 3u];
      }
    }
  } else if (info.Type == DXGI_OUTDUPL_POINTER_SHAPE_TYPE_MASKED_COLOR) {
    hot_y = static_cast<int16_t>(std::clamp<LONG>(info.HotSpot.y, 0, h > 0 ? h - 1 : 0));
    if (size < static_cast<size_t>(h) * static_cast<size_t>(info.Pitch)) {
      return;
    }
    rgba.assign(static_cast<size_t>(w) * static_cast<size_t>(h) * 4u, 0);
    std::vector<uint8_t> xor_core(static_cast<size_t>(w) * static_cast<size_t>(h), 0);
    bool had_xor = false;
    for (int y = 0; y < h; ++y) {
      const uint8_t *src = data + static_cast<size_t>(y) * info.Pitch;
      for (int x = 0; x < w; ++x) {
        const size_t px_idx = static_cast<size_t>(y) * static_cast<size_t>(w) + static_cast<size_t>(x);
        const uint8_t b = src[x * 4u + 0u];
        const uint8_t g = src[x * 4u + 1u];
        const uint8_t r = src[x * 4u + 2u];
        const uint8_t m = src[x * 4u + 3u];
        uint8_t *dst = rgba.data() + px_idx * 4u;
        if (m == 0x00) {
          dst[0] = r;
          dst[1] = g;
          dst[2] = b;
          dst[3] = 255;
        } else if (r == 0 && g == 0 && b == 0) {
          dst[0] = dst[1] = dst[2] = dst[3] = 0;
        } else {
          // Masked XOR pixel -> black core + white outline
          dst[0] = dst[1] = dst[2] = 0;
          dst[3] = 255;
          xor_core[px_idx] = 1;
          had_xor = true;
        }
      }
    }
    if (had_xor) {
      apply_white_outline_1px(rgba, xor_core, w, h);
      flags |= FLUX_CURSOR_FLAG_MONO_XOR;
    }
  } else if (info.Type == DXGI_OUTDUPL_POINTER_SHAPE_TYPE_MONOCHROME) {
    h = static_cast<int>(info.Height / 2u);
    if (h <= 0 || size < static_cast<size_t>(info.Height) * static_cast<size_t>(info.Pitch)) {
      return;
    }
    hot_y = static_cast<int16_t>(std::clamp<LONG>(info.HotSpot.y, 0, h - 1));
    const uint8_t *and_plane = data;
    const uint8_t *xor_plane = data + static_cast<size_t>(h) * static_cast<size_t>(info.Pitch);
    bool had_xor = false;
    if (!convert_mono_mask_to_rgba(and_plane, xor_plane, w, h, info.Pitch, rgba, had_xor)) {
      return;
    }
    if (had_xor) {
      flags |= FLUX_CURSOR_FLAG_MONO_XOR;
    }
  } else {
    return;
  }

  submit_rgba_shape(std::move(rgba), static_cast<uint16_t>(w), static_cast<uint16_t>(h), hot_x, hot_y, visible, flags);
}

void CursorSync::on_dxgi_position(int x, int y, int display_w, int display_h, bool visible) {
  handle_position_update(x, y, display_w, display_h, visible);
}

void CursorSync::on_dxgi_frame(int offset_x,
                               int offset_y,
                               int display_w,
                               int display_h,
                               bool had_mouse_update,
                               bool hw_pointer_visible) {
  if (kill_switch_ || !is_session_local_cursor_enabled()) {
    return;
  }

  const auto now = std::chrono::steady_clock::now();
  if (had_mouse_update && hw_pointer_visible) {
    CURSORINFO ci {};
    ci.cbSize = sizeof(ci);
    const bool has_ci = GetCursorInfo(&ci) != 0;

    std::lock_guard<std::mutex> lock(mutex_);
    last_dxgi_hw_cursor_tp_ = now;
    sw_cursor_confirm_hits_ = 0;
    if (has_ci) {
      last_dxgi_screen_x_ = ci.ptScreenPos.x;
      last_dxgi_screen_y_ = ci.ptScreenPos.y;
      has_last_dxgi_screen_pos_ = true;
    } else if (has_last_pos_) {
      last_dxgi_screen_x_ = last_pos_x_ + offset_x;
      last_dxgi_screen_y_ = last_pos_y_ + offset_y;
      has_last_dxgi_screen_pos_ = true;
    }
    if (sw_cursor_fallback_.exchange(false, std::memory_order_acq_rel)) {
      BOOST_LOG(info) << "FluxLink DXGI hardware cursor restored; re-enabling client local cursor";
      if (has_last_shape_) {
        last_shape_.visible = true;
        send_shape_or_set_locked(last_shape_);
      } else {
        flux_cursor_set_t set_msg {};
        set_msg.hash = last_sent_hash_;
        set_msg.visible = 1u;
        std::vector<uint8_t> body(sizeof(set_msg));
        std::memcpy(body.data(), &set_msg, sizeof(set_msg));
        enqueue_locked(FLUX_PTYPE_CURSOR_SET, std::move(body));
        last_sent_visible_ = true;
      }
    }
    return;
  }

  if (had_mouse_update && !hw_pointer_visible) {
    CURSORINFO ci {};
    ci.cbSize = sizeof(ci);
    if (GetCursorInfo(&ci) && (ci.flags & CURSOR_SHOWING) != 0 &&
        ci.ptScreenPos.x >= offset_x && ci.ptScreenPos.x < offset_x + display_w &&
        ci.ptScreenPos.y >= offset_y && ci.ptScreenPos.y < offset_y + display_h) {
      std::lock_guard<std::mutex> lock(mutex_);
      sw_cursor_confirm_hits_ = 0;
      if (!sw_cursor_fallback_.exchange(true, std::memory_order_acq_rel)) {
        BOOST_LOG(info) << "FluxLink detected DWM software cursor (HW pointer hidden); falling back to video cursor";
      }
      if (last_sent_visible_) {
        flux_cursor_set_t set_msg {};
        set_msg.hash = last_sent_hash_;
        set_msg.visible = 0u;
        std::vector<uint8_t> body(sizeof(set_msg));
        std::memcpy(body.data(), &set_msg, sizeof(set_msg));
        enqueue_locked(FLUX_PTYPE_CURSOR_SET, std::move(body));
        last_sent_visible_ = false;
      }
    }
    return;
  }

  // !had_mouse_update: detect Windows DWM falling back to software cursor (e.g. 150% DPI on IddCx).
  // Require both real Windows cursor movement away from last DXGI HW position AND two consecutive hits
  // so stationary clicks or transient WAN jitter never falsely hide the local cursor.
  {
    std::lock_guard<std::mutex> lock(mutex_);
    if (sw_cursor_fallback_.load(std::memory_order_acquire)) {
      return;
    }
    if (sw_cursor_grace_until_tp_.time_since_epoch().count() != 0 && now < sw_cursor_grace_until_tp_) {
      sw_cursor_confirm_hits_ = 0;
      return;
    }
    if (last_sw_check_tp_.time_since_epoch().count() != 0 && (now - last_sw_check_tp_) < kSwCursorCheckInterval) {
      return;
    }
    last_sw_check_tp_ = now;
    const bool input_recent =
      last_client_input_tp_.time_since_epoch().count() != 0 &&
      (now - last_client_input_tp_) <= kSwCursorInputWindow;
    if (!input_recent) {
      sw_cursor_confirm_hits_ = 0;
      return;
    }
    const bool hw_stale =
      last_dxgi_hw_cursor_tp_.time_since_epoch().count() == 0 ||
      (now - last_dxgi_hw_cursor_tp_) >= kSwCursorNoHwThreshold;
    if (!hw_stale) {
      sw_cursor_confirm_hits_ = 0;
      return;
    }
  }

  CURSORINFO ci {};
  ci.cbSize = sizeof(ci);
  if (!GetCursorInfo(&ci) || (ci.flags & CURSOR_SHOWING) == 0) {
    return;
  }
  if (ci.ptScreenPos.x < offset_x || ci.ptScreenPos.x >= offset_x + display_w ||
      ci.ptScreenPos.y < offset_y || ci.ptScreenPos.y >= offset_y + display_h) {
    return;
  }

  std::lock_guard<std::mutex> lock(mutex_);
  if (!is_session_local_cursor_enabled() || sw_cursor_fallback_.load(std::memory_order_acquire)) {
    return;
  }
  if (last_dxgi_hw_cursor_tp_.time_since_epoch().count() != 0 &&
      (std::chrono::steady_clock::now() - last_dxgi_hw_cursor_tp_) < kSwCursorNoHwThreshold) {
    sw_cursor_confirm_hits_ = 0;
    return;
  }
  const bool moved_away =
    !has_last_dxgi_screen_pos_ ||
    std::abs(ci.ptScreenPos.x - last_dxgi_screen_x_) >= kSwCursorMoveDeltaPx ||
    std::abs(ci.ptScreenPos.y - last_dxgi_screen_y_) >= kSwCursorMoveDeltaPx;
  if (!moved_away) {
    sw_cursor_confirm_hits_ = 0;
    return;
  }
  if (++sw_cursor_confirm_hits_ < 2) {
    return;
  }
  sw_cursor_confirm_hits_ = 0;
  sw_cursor_fallback_.store(true, std::memory_order_release);
  if (last_sent_visible_) {
    flux_cursor_set_t set_msg {};
    set_msg.hash = last_sent_hash_;
    set_msg.visible = 0u;
    std::vector<uint8_t> body(sizeof(set_msg));
    std::memcpy(body.data(), &set_msg, sizeof(set_msg));
    enqueue_locked(FLUX_PTYPE_CURSOR_SET, std::move(body));
    last_sent_visible_ = false;
  }
  BOOST_LOG(info) << "FluxLink detected DWM software cursor; falling back to video cursor";
}

void CursorSync::poll_win32_cursor(int offset_x, int offset_y, int display_w, int display_h) {
  if (kill_switch_ || !is_session_local_cursor_enabled()) {
    return;
  }

  const auto now = std::chrono::steady_clock::now();
  {
    std::lock_guard<std::mutex> lock(mutex_);
    if (last_wgc_poll_tp_.time_since_epoch().count() != 0 && (now - last_wgc_poll_tp_) < kWgcPollInterval) {
      return;
    }
    last_wgc_poll_tp_ = now;
  }

  CURSORINFO ci {};
  ci.cbSize = sizeof(ci);
  if (!GetCursorInfo(&ci)) {
    return;
  }

  const bool visible = (ci.flags & CURSOR_SHOWING) != 0;
  handle_position_update(ci.ptScreenPos.x - offset_x, ci.ptScreenPos.y - offset_y, display_w, display_h, visible);

  if (!visible || !ci.hCursor) {
    return;
  }

  {
    std::lock_guard<std::mutex> lock(mutex_);
    if (ci.hCursor == last_hcursor_) {
      return;
    }
  }

  ICONINFO ii {};
  if (!GetIconInfo(ci.hCursor, &ii)) {
    return;
  }
  struct IconGuard {
    ICONINFO &info;
    ~IconGuard() {
      if (info.hbmColor) {
        DeleteObject(info.hbmColor);
      }
      if (info.hbmMask) {
        DeleteObject(info.hbmMask);
      }
    }
  } icon_guard {ii};

  HDC hdc = GetDC(nullptr);
  if (!hdc) {
    return;
  }
  struct DcGuard {
    HDC dc;
    ~DcGuard() { ReleaseDC(nullptr, dc); }
  } dc_guard {hdc};

  std::vector<uint8_t> rgba;
  uint16_t w = 0;
  uint16_t h = 0;
  uint16_t flags = 0;

  if (ii.hbmColor) {
    BITMAP bm {};
    if (!GetObject(ii.hbmColor, sizeof(bm), &bm) || bm.bmWidth <= 0 || bm.bmHeight <= 0) {
      return;
    }
    w = static_cast<uint16_t>(bm.bmWidth);
    h = static_cast<uint16_t>(bm.bmHeight);

    BITMAPINFO bmi {};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = bm.bmWidth;
    bmi.bmiHeader.biHeight = -bm.bmHeight;  // top-down
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    bmi.bmiHeader.biCompression = BI_RGB;

    std::vector<uint8_t> bgra(static_cast<size_t>(bm.bmWidth) * static_cast<size_t>(bm.bmHeight) * 4u, 0);
    if (GetDIBits(hdc, ii.hbmColor, 0, static_cast<UINT>(bm.bmHeight), bgra.data(), &bmi, DIB_RGB_COLORS) == 0) {
      return;
    }

    bool has_alpha = false;
    for (size_t i = 3; i < bgra.size(); i += 4u) {
      if (bgra[i] != 0) {
        has_alpha = true;
        break;
      }
    }

    rgba.assign(bgra.size(), 0);
    bool applied_mask = false;
    if (!has_alpha && ii.hbmMask) {
      size_t mask_pitch = 0;
      std::vector<uint8_t> mask_bits;
      if (read_bitmap_1bpp_topdown(hdc, ii.hbmMask, bm.bmWidth, bm.bmHeight, mask_pitch, mask_bits)) {
        std::vector<uint8_t> xor_core(static_cast<size_t>(bm.bmWidth) * static_cast<size_t>(bm.bmHeight), 0);
        bool had_xor = false;
        for (int y = 0; y < bm.bmHeight; ++y) {
          const uint8_t *mrow = mask_bits.data() + static_cast<size_t>(y) * mask_pitch;
          for (int x = 0; x < bm.bmWidth; ++x) {
            const size_t px_idx = static_cast<size_t>(y) * static_cast<size_t>(bm.bmWidth) + static_cast<size_t>(x);
            const bool and_bit = (mrow[x >> 3] & static_cast<uint8_t>(0x80u >> (x & 7))) != 0;
            const uint8_t b = bgra[px_idx * 4u + 0u];
            const uint8_t g = bgra[px_idx * 4u + 1u];
            const uint8_t r = bgra[px_idx * 4u + 2u];
            uint8_t *dst = rgba.data() + px_idx * 4u;
            if (!and_bit) {
              dst[0] = r;
              dst[1] = g;
              dst[2] = b;
              dst[3] = 255;
            } else if (r == 0 && g == 0 && b == 0) {
              dst[0] = dst[1] = dst[2] = dst[3] = 0;
            } else {
              dst[0] = dst[1] = dst[2] = 0;
              dst[3] = 255;
              xor_core[px_idx] = 1;
              had_xor = true;
            }
          }
        }
        if (had_xor) {
          apply_white_outline_1px(rgba, xor_core, bm.bmWidth, bm.bmHeight);
          flags |= FLUX_CURSOR_FLAG_MONO_XOR;
        }
        applied_mask = true;
      }
    }

    if (!applied_mask) {
      for (size_t i = 0; i < bgra.size(); i += 4u) {
        rgba[i + 0u] = bgra[i + 2u];
        rgba[i + 1u] = bgra[i + 1u];
        rgba[i + 2u] = bgra[i + 0u];
        rgba[i + 3u] = has_alpha ? bgra[i + 3u] : 255u;
      }
    }
  } else if (ii.hbmMask) {
    BITMAP bm {};
    if (!GetObject(ii.hbmMask, sizeof(bm), &bm) || bm.bmWidth <= 0 || bm.bmHeight <= 1) {
      return;
    }
    const int cw = bm.bmWidth;
    const int ch = bm.bmHeight / 2;
    if (ch <= 0) {
      return;
    }
    size_t mask_pitch = 0;
    std::vector<uint8_t> mask_bits;
    if (!read_bitmap_1bpp_topdown(hdc, ii.hbmMask, cw, ch * 2, mask_pitch, mask_bits)) {
      return;
    }
    const uint8_t *and_plane = mask_bits.data();
    const uint8_t *xor_plane = mask_bits.data() + static_cast<size_t>(ch) * mask_pitch;
    bool had_xor = false;
    if (!convert_mono_mask_to_rgba(and_plane, xor_plane, cw, ch, mask_pitch, rgba, had_xor)) {
      return;
    }
    if (had_xor) {
      flags |= FLUX_CURSOR_FLAG_MONO_XOR;
    }
    w = static_cast<uint16_t>(cw);
    h = static_cast<uint16_t>(ch);
  } else {
    return;
  }

  const int16_t hot_x = static_cast<int16_t>(std::clamp<DWORD>(ii.xHotspot, 0, w > 0 ? w - 1 : 0));
  const int16_t hot_y = static_cast<int16_t>(std::clamp<DWORD>(ii.yHotspot, 0, h > 0 ? h - 1 : 0));

  {
    std::lock_guard<std::mutex> lock(mutex_);
    last_hcursor_ = ci.hCursor;
  }
  submit_rgba_shape(std::move(rgba), w, h, hot_x, hot_y, true, flags);
}
#endif

}  // namespace fluxlink

/**
 * @file fluxlink_cursor_client.cpp
 * @brief Client-side local hardware cursor renderer (0ms latency).
 */
#include "fluxlink_cursor_client.h"
#include "fluxlink_zoom_client.h"

#include <Limelight.h>
#include <fluxlink_proto.h>
#include "streaming/streamutils.h"

#include <QtGlobal>

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

#ifdef Q_OS_WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <SDL_syswm.h>
#include <Windows.h>
#endif

namespace {

constexpr size_t kMaxPendingEvents = 64;
constexpr Uint64 kWarpEchoWindowMs = 25;
constexpr Uint64 kGeomCursorGraceMs = 1500;

Uint64 fluxCursorTicksMs() {
#if SDL_VERSION_ATLEAST(2, 0, 18)
    return SDL_GetTicks64();
#else
    return static_cast<Uint64>(SDL_GetTicks());
#endif
}

#ifdef Q_OS_WIN32
static const wchar_t* kCursorOrigProcProp = L"FluxLinkCursorOrigProc";

static LRESULT CALLBACK FluxLinkCursorWndProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    WNDPROC origProc = reinterpret_cast<WNDPROC>(GetPropW(hwnd, kCursorOrigProcProp));
    if (msg == WM_SETCURSOR && LOWORD(lParam) == HTCLIENT) {
        if (FluxLinkCursorClient::instance().handleWin32SetCursor()) {
            return TRUE;
        }
    }
    if (msg == FLUXLINK_WM_SET_ZOOM) {
        FluxLinkZoomClient::instance().setTargetPercent(
            static_cast<int>(wParam),
            lParam != 0,
            false
        );
        return 0;
    }
    if (origProc) {
        return CallWindowProcW(origProc, hwnd, msg, wParam, lParam);
    }
    return DefWindowProcW(hwnd, msg, wParam, lParam);
}
#endif

std::vector<uint8_t> resizeRgbaPremultiplied(const std::vector<uint8_t>& src,
                                             int sw,
                                             int sh,
                                             int dw,
                                             int dh) {
    std::vector<uint8_t> dst(static_cast<size_t>(dw) * static_cast<size_t>(dh) * 4u, 0);
    if (sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0) {
        return dst;
    }
    if (sw == dw && sh == dh) {
        return src;
    }

    for (int y = 0; y < dh; ++y) {
        const float gy = ((y + 0.5f) * sh) / dh - 0.5f;
        const int y0 = std::clamp(static_cast<int>(std::floor(gy)), 0, sh - 1);
        const int y1 = std::clamp(y0 + 1, 0, sh - 1);
        const float fy = std::clamp(gy - y0, 0.0f, 1.0f);

        for (int x = 0; x < dw; ++x) {
            const float gx = ((x + 0.5f) * sw) / dw - 0.5f;
            const int x0 = std::clamp(static_cast<int>(std::floor(gx)), 0, sw - 1);
            const int x1 = std::clamp(x0 + 1, 0, sw - 1);
            const float fx = std::clamp(gx - x0, 0.0f, 1.0f);

            const uint8_t* p00 = src.data() + (static_cast<size_t>(y0) * sw + x0) * 4u;
            const uint8_t* p10 = src.data() + (static_cast<size_t>(y0) * sw + x1) * 4u;
            const uint8_t* p01 = src.data() + (static_cast<size_t>(y1) * sw + x0) * 4u;
            const uint8_t* p11 = src.data() + (static_cast<size_t>(y1) * sw + x1) * 4u;

            const float w00 = (1.0f - fx) * (1.0f - fy);
            const float w10 = fx * (1.0f - fy);
            const float w01 = (1.0f - fx) * fy;
            const float w11 = fx * fy;

            const float a = (p00[3] * w00 + p10[3] * w10 + p01[3] * w01 + p11[3] * w11) / 255.0f;
            float r = 0.0f, g = 0.0f, b = 0.0f;
            if (a > 0.001f) {
                r = (p00[0] * (p00[3] / 255.0f) * w00 +
                     p10[0] * (p10[3] / 255.0f) * w10 +
                     p01[0] * (p01[3] / 255.0f) * w01 +
                     p11[0] * (p11[3] / 255.0f) * w11) / a;
                g = (p00[1] * (p00[3] / 255.0f) * w00 +
                     p10[1] * (p10[3] / 255.0f) * w10 +
                     p01[1] * (p01[3] / 255.0f) * w01 +
                     p11[1] * (p11[3] / 255.0f) * w11) / a;
                b = (p00[2] * (p00[3] / 255.0f) * w00 +
                     p10[2] * (p10[3] / 255.0f) * w10 +
                     p01[2] * (p01[3] / 255.0f) * w01 +
                     p11[2] * (p11[3] / 255.0f) * w11) / a;
            }

            uint8_t* out = dst.data() + (static_cast<size_t>(y) * dw + x) * 4u;
            out[0] = static_cast<uint8_t>(std::clamp(std::lround(r), 0L, 255L));
            out[1] = static_cast<uint8_t>(std::clamp(std::lround(g), 0L, 255L));
            out[2] = static_cast<uint8_t>(std::clamp(std::lround(b), 0L, 255L));
            out[3] = static_cast<uint8_t>(std::clamp(std::lround(a * 255.0f), 0L, 255L));
        }
    }
    return dst;
}

}  // namespace

FluxLinkCursorClient& FluxLinkCursorClient::instance() {
    static FluxLinkCursorClient s_instance;
    return s_instance;
}

FluxLinkCursorClient::FluxLinkCursorClient() {
    m_KillSwitch = (qEnvironmentVariableIntValue("FLUXLINK_DISABLE_LOCAL_CURSOR") == 1);
    if (m_KillSwitch) {
        SDL_LogInfo(SDL_LOG_CATEGORY_APPLICATION,
                    "FluxLink local cursor disabled via FLUXLINK_DISABLE_LOCAL_CURSOR=1");
    }
}

FluxLinkCursorClient::~FluxLinkCursorClient() {
    detachWindow();
}

void FluxLinkCursorClient::attachWindow(SDL_Window* window, int streamWidth, int streamHeight) {
    detachWindow();

    m_Window = window;
    m_StreamWidth = streamWidth;
    m_StreamHeight = streamHeight;
    m_HostSupportsLocalCursor = false;
    m_SentHostLocalMode = false;
    m_HostCursorVisible = true;
    m_CurrentHash = 0;
    m_LastScale = computeCursorScale();
    m_HasWarpGuard = false;
    m_GeomGraceUntilMs = fluxCursorTicksMs() + kGeomCursorGraceMs;
    m_LocalCursorActive.store(false, std::memory_order_release);

    if (!m_Window) {
        return;
    }

    installWin32Subclass();

    if (m_KillSwitch) {
        return;
    }

    FLUX_CURSOR_CALLBACKS cbs = {};
    cbs.onProtoReady = &FluxLinkCursorClient::onProtoReadyCb;
    cbs.onCursorShape = &FluxLinkCursorClient::onCursorShapeCb;
    cbs.onCursorSet = &FluxLinkCursorClient::onCursorSetCb;
    cbs.onCursorWarp = &FluxLinkCursorClient::onCursorWarpCb;
    LiSetFluxCursorCallbacks(&cbs);
    processPendingEvents();
}

void FluxLinkCursorClient::detachWindow() {
    LiSetFluxCursorCallbacks(nullptr);
    removeWin32Subclass();

    if (m_Window) {
        SDL_SetCursor(SDL_GetDefaultCursor());
        SDL_ShowCursor(SDL_ENABLE);
    }

    m_LocalCursorActive.store(false, std::memory_order_release);
    m_SentHostLocalMode = false;
    m_HostSupportsLocalCursor = false;
    m_CurrentHash = 0;
    m_HasWarpGuard = false;
    m_GeomGraceUntilMs = 0;
    m_Window = nullptr;

    clearCache();

    std::lock_guard<std::mutex> lock(m_QueueMutex);
    m_Pending.clear();
}

bool FluxLinkCursorClient::isLocalCursorActive() const {
    return m_LocalCursorActive.load(std::memory_order_acquire);
}

void FluxLinkCursorClient::installWin32Subclass() {
#ifdef Q_OS_WIN32
    if (!m_Window) {
        return;
    }
    SDL_SysWMinfo wmInfo;
    SDL_VERSION(&wmInfo.version);
    if (!SDL_GetWindowWMInfo(m_Window, &wmInfo) || wmInfo.subsystem != SDL_SYSWM_WINDOWS) {
        return;
    }
    HWND hwnd = wmInfo.info.win.window;
    if (!hwnd) {
        return;
    }
    LONG_PTR prev = SetWindowLongPtrW(hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(&FluxLinkCursorWndProc));
    if (prev != 0) {
        SetPropW(hwnd, kCursorOrigProcProp, reinterpret_cast<HANDLE>(prev));
        m_SubclassedHwnd = hwnd;
        m_OrigWndProc = reinterpret_cast<void*>(prev);
    }
#endif
}

void FluxLinkCursorClient::removeWin32Subclass() {
#ifdef Q_OS_WIN32
    if (m_SubclassedHwnd && m_OrigWndProc) {
        HWND hwnd = reinterpret_cast<HWND>(m_SubclassedHwnd);
        if (IsWindow(hwnd)) {
            SetWindowLongPtrW(hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(m_OrigWndProc));
            RemovePropW(hwnd, kCursorOrigProcProp);
        }
    }
    m_SubclassedHwnd = nullptr;
    m_OrigWndProc = nullptr;
#endif
}

#ifdef Q_OS_WIN32
bool FluxLinkCursorClient::handleWin32SetCursor() {
    if (!isLocalCursorActive() || !m_InVideoRegion || !m_Window) {
        return false;
    }
    if (!m_HostCursorVisible && !isInGeomGrace()) {
        ::SetCursor(nullptr);
        return true;
    }
    SDL_Cursor* cur = getOrBuildCursor(m_CurrentHash);
    if (cur) {
        SDL_SetCursor(cur);
        return true;
    }
    if (!m_HostCursorVisible && isInGeomGrace()) {
        SDL_SetCursor(SDL_GetDefaultCursor());
        return true;
    }
    return false;
}
#endif

void FluxLinkCursorClient::enqueueEvent(PendingEvent ev) {
    bool shouldWake = false;
    {
        std::lock_guard<std::mutex> lock(m_QueueMutex);
        if (m_Pending.size() >= kMaxPendingEvents) {
            m_Pending.pop_front();
        }
        shouldWake = m_Pending.empty();
        m_Pending.push_back(std::move(ev));
    }
    if (shouldWake) {
        pushWakeEvent();
    }
}

void FluxLinkCursorClient::pushWakeEvent() {
    SDL_Event ev;
    SDL_zero(ev);
    ev.type = SDL_USEREVENT;
    ev.user.code = SDL_CODE_FLUXLINK_CURSOR;
    SDL_PushEvent(&ev);
}

void FluxLinkCursorClient::onProtoReadyCb(uint32_t caps) {
    PendingEvent ev;
    ev.kind = PendingKind::ProtoReady;
    ev.caps = caps;
    instance().enqueueEvent(std::move(ev));
}

void FluxLinkCursorClient::onCursorShapeCb(uint64_t hash,
                                           uint16_t width,
                                           uint16_t height,
                                           int16_t hotX,
                                           int16_t hotY,
                                           uint8_t visible,
                                           uint8_t encoding,
                                           uint16_t flags,
                                           const uint8_t* payload,
                                           uint32_t payloadLen) {
    if (!payload || payloadLen == 0 || payloadLen > FLUX_CURSOR_MAX_PAYLOAD ||
        width == 0 || height == 0 || width > FLUX_CURSOR_MAX_DIM || height > FLUX_CURSOR_MAX_DIM) {
        return;
    }
    PendingEvent ev;
    ev.kind = PendingKind::Shape;
    ev.hash = hash;
    ev.width = width;
    ev.height = height;
    ev.hotX = hotX;
    ev.hotY = hotY;
    ev.visible = visible;
    ev.encoding = encoding;
    ev.flags = flags;
    ev.payload.assign(payload, payload + payloadLen);
    instance().enqueueEvent(std::move(ev));
}

void FluxLinkCursorClient::onCursorSetCb(uint64_t hash, uint8_t visible) {
    PendingEvent ev;
    ev.kind = PendingKind::Set;
    ev.hash = hash;
    ev.visible = visible;
    instance().enqueueEvent(std::move(ev));
}

void FluxLinkCursorClient::onCursorWarpCb(uint16_t normX, uint16_t normY, uint32_t seq) {
    PendingEvent ev;
    ev.kind = PendingKind::Warp;
    ev.normX = normX;
    ev.normY = normY;
    ev.seq = seq;
    instance().enqueueEvent(std::move(ev));
}

bool FluxLinkCursorClient::isInGeomGrace() const {
    return m_GeomGraceUntilMs != 0 && fluxCursorTicksMs() < m_GeomGraceUntilMs;
}

float FluxLinkCursorClient::computeCursorScale() const {
    if (!m_Window || m_StreamWidth <= 0 || m_StreamHeight <= 0) {
        return 1.0f;
    }
    int winW = 0, winH = 0;
#if SDL_VERSION_ATLEAST(2, 26, 0)
    SDL_GetWindowSizeInPixels(m_Window, &winW, &winH);
#else
    SDL_GetWindowSize(m_Window, &winW, &winH);
#endif
    if (winW <= 0 || winH <= 0) {
        return 1.0f;
    }
    SDL_Rect src = {0, 0, m_StreamWidth, m_StreamHeight};
    SDL_Rect dst = {0, 0, winW, winH};
    StreamUtils::scaleSourceToDestinationSurface(&src, &dst);
    const float sx = static_cast<float>(dst.w) / static_cast<float>(m_StreamWidth);
    const float sy = static_cast<float>(dst.h) / static_cast<float>(m_StreamHeight);
    const float scale = (std::min)(sx, sy) * FluxLinkZoomClient::instance().getZoom();
    return std::clamp(scale, 0.25f, 4.0f);
}

SDL_Cursor* FluxLinkCursorClient::buildScaledCursor(const CacheEntry& entry, float scale) const {
    if (entry.rgba.empty() || entry.width == 0 || entry.height == 0) {
        return nullptr;
    }

    const bool needScale = std::fabs(scale - 1.0f) > 0.08f;
    const int targetW = needScale ? std::clamp(static_cast<int>(std::lround(entry.width * scale)), 4, 256) : entry.width;
    const int targetH = needScale ? std::clamp(static_cast<int>(std::lround(entry.height * scale)), 4, 256) : entry.height;
    const int hotX = std::clamp(static_cast<int>(std::lround(entry.hotX * (static_cast<float>(targetW) / entry.width))), 0, targetW - 1);
    const int hotY = std::clamp(static_cast<int>(std::lround(entry.hotY * (static_cast<float>(targetH) / entry.height))), 0, targetH - 1);

    std::vector<uint8_t> scaled;
    const uint8_t* pixels = entry.rgba.data();
    if (needScale) {
        scaled = resizeRgbaPremultiplied(entry.rgba, entry.width, entry.height, targetW, targetH);
        pixels = scaled.data();
    }

    SDL_Surface* surface = SDL_CreateRGBSurfaceWithFormatFrom(
        const_cast<uint8_t*>(pixels),
        targetW,
        targetH,
        32,
        targetW * 4,
        SDL_PIXELFORMAT_RGBA32
    );
    if (!surface) {
        return nullptr;
    }
    SDL_Cursor* cursor = SDL_CreateColorCursor(surface, hotX, hotY);
    SDL_FreeSurface(surface);
    return cursor;
}

SDL_Cursor* FluxLinkCursorClient::getOrBuildCursor(uint64_t hash) {
    if (hash == 0) {
        return nullptr;
    }
    auto it = m_Cache.find(hash);
    if (it == m_Cache.end()) {
        return nullptr;
    }
    touchLru(hash);
    const float scale = m_LastScale;
    if (!it->second.cursor || std::fabs(it->second.builtScale - scale) > 0.12f) {
        if (it->second.cursor) {
            SDL_FreeCursor(it->second.cursor);
            it->second.cursor = nullptr;
        }
        it->second.cursor = buildScaledCursor(it->second, scale);
        it->second.builtScale = scale;
    }
    return it->second.cursor;
}

void FluxLinkCursorClient::touchLru(uint64_t hash) {
    auto it = m_Cache.find(hash);
    if (it == m_Cache.end()) {
        return;
    }
    m_Lru.splice(m_Lru.begin(), m_Lru, it->second.lruIt);
    it->second.lruIt = m_Lru.begin();
}

void FluxLinkCursorClient::evictIfNeeded() {
    while (m_Cache.size() > FLUX_CURSOR_LRU_CAPACITY && !m_Lru.empty()) {
        const uint64_t victim = m_Lru.back();
        m_Lru.pop_back();
        auto it = m_Cache.find(victim);
        if (it != m_Cache.end()) {
            if (it->second.cursor) {
                if (m_Window && SDL_GetCursor() == it->second.cursor) {
                    SDL_SetCursor(SDL_GetDefaultCursor());
                }
                SDL_FreeCursor(it->second.cursor);
            }
            m_Cache.erase(it);
        }
    }
}

void FluxLinkCursorClient::clearCache() {
    for (auto& kv : m_Cache) {
        if (kv.second.cursor) {
            SDL_FreeCursor(kv.second.cursor);
            kv.second.cursor = nullptr;
        }
    }
    m_Cache.clear();
    m_Lru.clear();
}

void FluxLinkCursorClient::applyCursorToSdl(bool inVideoRegion) {
    if (!m_Window) {
        return;
    }
    const bool active = isLocalCursorActive();
    if (!active || !inVideoRegion) {
        SDL_SetCursor(SDL_GetDefaultCursor());
        SDL_ShowCursor(SDL_ENABLE);
        return;
    }

    if (!m_HostCursorVisible && !isInGeomGrace()) {
        SDL_ShowCursor(SDL_DISABLE);
#ifdef Q_OS_WIN32
        ::SetCursor(nullptr);
#endif
        return;
    }

    SDL_Cursor* cur = getOrBuildCursor(m_CurrentHash);
    if (cur) {
        SDL_SetCursor(cur);
    } else {
        SDL_SetCursor(SDL_GetDefaultCursor());
    }
    SDL_ShowCursor(SDL_ENABLE);
}

void FluxLinkCursorClient::processPendingEvents() {
    std::deque<PendingEvent> batch;
    {
        std::lock_guard<std::mutex> lock(m_QueueMutex);
        batch.swap(m_Pending);
    }

    for (auto& ev : batch) {
        switch (ev.kind) {
        case PendingKind::ProtoReady:
            m_HostSupportsLocalCursor = !m_KillSwitch && ((ev.caps & FLUX_CAP_LOCAL_CURSOR) != 0);
            SDL_LogInfo(SDL_LOG_CATEGORY_APPLICATION,
                        "FluxLink local cursor capability from host: %d",
                        m_HostSupportsLocalCursor ? 1 : 0);
            syncMode(m_AbsoluteMode, m_CaptureActive, m_RelativeActive, m_InVideoRegion);
            break;

        case PendingKind::Shape: {
            const size_t pixelCount = static_cast<size_t>(ev.width) * static_cast<size_t>(ev.height);
            std::vector<uint8_t> rgba(pixelCount * 4u, 0);
            bool ok = false;
            if (ev.encoding == FLUX_CURSOR_ENC_RLE_RGBA) {
                ok = flux_cursor_rle_decode(ev.payload.data(), ev.payload.size(), rgba.data(), pixelCount) == 1;
            } else if (ev.encoding == FLUX_CURSOR_ENC_RAW_RGBA && ev.payload.size() == pixelCount * 4u) {
                std::memcpy(rgba.data(), ev.payload.data(), pixelCount * 4u);
                ok = true;
            }
            if (!ok) {
                break;
            }

            auto existing = m_Cache.find(ev.hash);
            if (existing != m_Cache.end()) {
                if (existing->second.cursor) {
                    if (m_Window && SDL_GetCursor() == existing->second.cursor) {
                        SDL_SetCursor(SDL_GetDefaultCursor());
                    }
                    SDL_FreeCursor(existing->second.cursor);
                    existing->second.cursor = nullptr;
                }
                existing->second.rgba = std::move(rgba);
                existing->second.width = ev.width;
                existing->second.height = ev.height;
                existing->second.hotX = ev.hotX;
                existing->second.hotY = ev.hotY;
                existing->second.builtScale = 0.0f;
                touchLru(ev.hash);
            } else {
                m_Lru.push_front(ev.hash);
                CacheEntry entry;
                entry.rgba = std::move(rgba);
                entry.width = ev.width;
                entry.height = ev.height;
                entry.hotX = ev.hotX;
                entry.hotY = ev.hotY;
                entry.cursor = nullptr;
                entry.builtScale = 0.0f;
                entry.lruIt = m_Lru.begin();
                m_Cache.emplace(ev.hash, std::move(entry));
                evictIfNeeded();
            }

            m_CurrentHash = ev.hash;
            m_HostCursorVisible = (ev.visible != 0);
            applyCursorToSdl(m_InVideoRegion);
            break;
        }

        case PendingKind::Set:
            if (ev.hash != 0) {
                m_CurrentHash = ev.hash;
                touchLru(ev.hash);
            }
            m_HostCursorVisible = (ev.visible != 0);
            applyCursorToSdl(m_InVideoRegion);
            break;

        case PendingKind::Warp:
            if (m_Window && isLocalCursorActive() && m_AbsoluteMode &&
                (SDL_GetWindowFlags(m_Window) & SDL_WINDOW_INPUT_FOCUS)) {
                int winW = 0, winH = 0;
                SDL_GetWindowSize(m_Window, &winW, &winH);
                SDL_Rect src = {0, 0, m_StreamWidth, m_StreamHeight};
                SDL_Rect dst = {0, 0, winW, winH};
                StreamUtils::scaleSourceToDestinationSurface(&src, &dst);
                if (dst.w > 1 && dst.h > 1) {
                    double lx = ev.normX / 65535.0;
                    double ly = ev.normY / 65535.0;
                    FluxLinkZoomClient::instance().mapRemoteNormToLocal(
                        ev.normX / 65535.0,
                        ev.normY / 65535.0,
                        lx,
                        ly
                    );
                    const int wx = dst.x + static_cast<int>(std::lround(lx * (dst.w - 1)));
                    const int wy = dst.y + static_cast<int>(std::lround(ly * (dst.h - 1)));
                    m_HasWarpGuard = true;
                    m_WarpGuardX = wx;
                    m_WarpGuardY = wy;
                    m_WarpGuardUntilMs = fluxCursorTicksMs() + kWarpEchoWindowMs;
                    SDL_WarpMouseInWindow(m_Window, wx, wy);
                }
            }
            break;
        }
    }
}

void FluxLinkCursorClient::syncMode(bool absoluteMode, bool captureActive, bool relativeActive, bool inVideoRegion) {
    m_AbsoluteMode = absoluteMode;
    m_CaptureActive = captureActive;
    m_RelativeActive = relativeActive;
    m_InVideoRegion = inVideoRegion;

    const bool wantHostLocal = !m_KillSwitch && m_HostSupportsLocalCursor &&
                               absoluteMode && captureActive && !relativeActive;
    m_LocalCursorActive.store(wantHostLocal, std::memory_order_release);

    if (wantHostLocal != m_SentHostLocalMode) {
        if (LiSendFluxCursorMode(wantHostLocal) == 0) {
            m_SentHostLocalMode = wantHostLocal;
        }
    }

    if (wantHostLocal || !captureActive || !inVideoRegion) {
        applyCursorToSdl(inVideoRegion);
    }
}

void FluxLinkCursorClient::onWindowGeometryChanged() {
    m_GeomGraceUntilMs = fluxCursorTicksMs() + kGeomCursorGraceMs;
    const float nextScale = computeCursorScale();
    if (std::fabs(nextScale - m_LastScale) > 0.12f) {
        m_LastScale = nextScale;
        if (isLocalCursorActive()) {
            applyCursorToSdl(m_InVideoRegion);
        }
    }
}

bool FluxLinkCursorClient::consumeWarpEcho(int windowX, int windowY) {
    if (!m_HasWarpGuard) {
        return false;
    }
    const Uint64 now = fluxCursorTicksMs();
    if (now > m_WarpGuardUntilMs) {
        m_HasWarpGuard = false;
        return false;
    }
    if (std::abs(windowX - m_WarpGuardX) <= 3 && std::abs(windowY - m_WarpGuardY) <= 3) {
        m_HasWarpGuard = false;
        return true;
    }
    return false;
}

/**
 * @file fluxlink_zoom_client.cpp
 * @brief Client-side GPU viewport zoom (100%-300%) implementation.
 */
#include "fluxlink_zoom_client.h"

#include <algorithm>
#include <array>
#include <cmath>

namespace {

constexpr double kMinZoom = 1.0;
constexpr double kMaxZoom = 3.0;
constexpr double kZoomTauSec = 0.055;       // 55ms exponential smoothing
constexpr double kEdgeBand = 0.16;          // Outer 16% edge-follow band (68% deadzone)
constexpr double kEdgeMaxSpeed = 0.85;      // Normalized frame units / sec at edge / Z
constexpr double kEdgeExponent = 1.6;
constexpr std::array<int, 7> kZoomPresets = {100, 125, 150, 175, 200, 250, 300};

double clampDouble(double v, double lo, double hi) {
    return (std::max)(lo, (std::min)(v, hi));
}

bool computeEdgeVelocity(double norm, double zoom, double& outVel) {
    if (norm < kEdgeBand) {
        const double depth = clampDouble(kEdgeBand - norm, 0.0, kEdgeBand);
        const double t = depth / kEdgeBand;
        outVel = -kEdgeMaxSpeed * std::pow(t, kEdgeExponent) / zoom;
        return true;
    }
    if (norm > 1.0 - kEdgeBand) {
        const double depth = clampDouble(norm - (1.0 - kEdgeBand), 0.0, kEdgeBand);
        const double t = depth / kEdgeBand;
        outVel = kEdgeMaxSpeed * std::pow(t, kEdgeExponent) / zoom;
        return true;
    }
    outVel = 0.0;
    return false;
}

}  // namespace

FluxLinkZoomClient& FluxLinkZoomClient::instance() {
    static FluxLinkZoomClient s_instance;
    return s_instance;
}

FluxLinkZoomClient::FluxLinkZoomClient() {
    m_LastTickUs = nowUs();
}

Uint64 FluxLinkZoomClient::nowUs() {
    static const Uint64 freq = SDL_GetPerformanceFrequency();
    return freq > 0 ? (SDL_GetPerformanceCounter() * 1000000ULL) / freq : 0ULL;
}

void FluxLinkZoomClient::clampCenterLocked(double zoom, double& cx, double& cy) const {
    if (zoom <= 1.0001) {
        cx = 0.5;
        cy = 0.5;
        return;
    }
    const double half = 0.5 / zoom;
    cx = clampDouble(cx, half, 1.0 - half);
    cy = clampDouble(cy, half, 1.0 - half);
}

void FluxLinkZoomClient::notifyWake() {
    WakeCallback cb = nullptr;
    void* ctx = nullptr;
    {
        std::lock_guard<std::mutex> lock(m_WakeMutex);
        cb = m_WakeCb;
        ctx = m_WakeCtx;
    }
    if (cb) {
        cb(ctx);
    }
    SDL_Event ev;
    SDL_zero(ev);
    ev.type = SDL_USEREVENT;
    ev.user.code = SDL_CODE_FLUXLINK_ZOOM;
    SDL_PushEvent(&ev);
}

void FluxLinkZoomClient::setWakeCallback(WakeCallback cb, void* ctx) {
    std::lock_guard<std::mutex> lock(m_WakeMutex);
    m_WakeCb = cb;
    m_WakeCtx = ctx;
}

void FluxLinkZoomClient::reset(bool immediate) {
    {
        std::lock_guard<std::mutex> lock(m_Mutex);
        m_TargetZoom = 1.0;
        m_TargetCenterX = 0.5;
        m_TargetCenterY = 0.5;
        m_HasCustomAnchor = false;
        m_EdgePanActive = false;
        if (immediate) {
            m_CurrentZoom = 1.0;
            m_CenterX = 0.5;
            m_CenterY = 0.5;
            m_ZoomFast.store(1.0f, std::memory_order_release);
            m_ZoomActiveFast.store(false, std::memory_order_release);
        } else {
            m_ZoomActiveFast.store(m_CurrentZoom > 1.001, std::memory_order_release);
        }
        m_LastTickUs = nowUs();
        m_Revision.fetch_add(1, std::memory_order_release);
    }
    notifyWake();
}

void FluxLinkZoomClient::setTargetPercent(int percent, bool resetCenter, bool immediate) {
    const double target = clampDouble(static_cast<double>(percent) / 100.0, kMinZoom, kMaxZoom);
    {
        std::lock_guard<std::mutex> lock(m_Mutex);
        m_TargetZoom = target;
        if (resetCenter || target <= 1.001) {
            m_TargetCenterX = 0.5;
            m_TargetCenterY = 0.5;
            m_HasCustomAnchor = true;
            if (immediate || target <= 1.001) {
                m_CenterX = 0.5;
                m_CenterY = 0.5;
            }
        } else {
            m_HasCustomAnchor = false;
        }
        if (immediate) {
            m_CurrentZoom = target;
            clampCenterLocked(m_CurrentZoom, m_CenterX, m_CenterY);
            m_TargetCenterX = m_CenterX;
            m_TargetCenterY = m_CenterY;
            m_ZoomFast.store(static_cast<float>(m_CurrentZoom), std::memory_order_release);
        }
        m_ZoomActiveFast.store(m_TargetZoom > 1.001 || m_CurrentZoom > 1.001, std::memory_order_release);
        m_LastTickUs = nowUs();
        m_Revision.fetch_add(1, std::memory_order_release);
    }
    notifyWake();
}

void FluxLinkZoomClient::stepZoom(int dir, double anchorLocalNormX, double anchorLocalNormY) {
    if (dir == 0) {
        return;
    }
    const double ax = clampDouble(anchorLocalNormX, 0.0, 1.0);
    const double ay = clampDouble(anchorLocalNormY, 0.0, 1.0);
    {
        std::lock_guard<std::mutex> lock(m_Mutex);
        const int curPct = static_cast<int>(std::lround(m_TargetZoom * 100.0));
        int nextPct = curPct;
        if (dir > 0) {
            nextPct = kZoomPresets.back();
            for (int p : kZoomPresets) {
                if (p > curPct + 2) {
                    nextPct = p;
                    break;
                }
            }
        } else {
            nextPct = kZoomPresets.front();
            for (auto it = kZoomPresets.rbegin(); it != kZoomPresets.rend(); ++it) {
                if (*it < curPct - 2) {
                    nextPct = *it;
                    break;
                }
            }
        }
        const double nextZoom = clampDouble(static_cast<double>(nextPct) / 100.0, kMinZoom, kMaxZoom);
        if (nextZoom > 1.001) {
            const double curW = 1.0 / m_CurrentZoom;
            const double curH = 1.0 / m_CurrentZoom;
            const double remoteX = clampDouble(m_CenterX + (ax - 0.5) * curW, 0.0, 1.0);
            const double remoteY = clampDouble(m_CenterY + (ay - 0.5) * curH, 0.0, 1.0);
            double newCx = remoteX - (ax - 0.5) / nextZoom;
            double newCy = remoteY - (ay - 0.5) / nextZoom;
            clampCenterLocked(nextZoom, newCx, newCy);
            m_TargetCenterX = newCx;
            m_TargetCenterY = newCy;
            m_HasCustomAnchor = true;
        } else {
            m_TargetCenterX = 0.5;
            m_TargetCenterY = 0.5;
            m_HasCustomAnchor = true;
        }
        m_TargetZoom = nextZoom;
        m_ZoomActiveFast.store(m_TargetZoom > 1.001 || m_CurrentZoom > 1.001, std::memory_order_release);
        m_LastTickUs = nowUs();
        m_Revision.fetch_add(1, std::memory_order_release);
    }
    notifyWake();
}

void FluxLinkZoomClient::zoomWheel(float deltaSteps, double anchorLocalNormX, double anchorLocalNormY) {
    if (std::fabs(deltaSteps) < 0.001f) {
        return;
    }
    const double ax = clampDouble(anchorLocalNormX, 0.0, 1.0);
    const double ay = clampDouble(anchorLocalNormY, 0.0, 1.0);
    {
        std::lock_guard<std::mutex> lock(m_Mutex);
        const double factor = std::pow(1.15, static_cast<double>(deltaSteps));
        double nextZoom = clampDouble(m_TargetZoom * factor, kMinZoom, kMaxZoom);
        if (nextZoom < 1.02) {
            nextZoom = 1.0;
        }
        if (nextZoom > 1.001) {
            const double curW = 1.0 / m_CurrentZoom;
            const double curH = 1.0 / m_CurrentZoom;
            const double remoteX = clampDouble(m_CenterX + (ax - 0.5) * curW, 0.0, 1.0);
            const double remoteY = clampDouble(m_CenterY + (ay - 0.5) * curH, 0.0, 1.0);
            double newCx = remoteX - (ax - 0.5) / nextZoom;
            double newCy = remoteY - (ay - 0.5) / nextZoom;
            clampCenterLocked(nextZoom, newCx, newCy);
            m_TargetCenterX = newCx;
            m_TargetCenterY = newCy;
            m_HasCustomAnchor = true;
        } else {
            m_TargetCenterX = 0.5;
            m_TargetCenterY = 0.5;
            m_HasCustomAnchor = true;
        }
        m_TargetZoom = nextZoom;
        m_ZoomActiveFast.store(m_TargetZoom > 1.001 || m_CurrentZoom > 1.001, std::memory_order_release);
        m_LastTickUs = nowUs();
        m_Revision.fetch_add(1, std::memory_order_release);
    }
    notifyWake();
}

void FluxLinkZoomClient::panByVisibleFraction(double dx, double dy) {
    bool changed = false;
    {
        std::lock_guard<std::mutex> lock(m_Mutex);
        if (m_CurrentZoom <= 1.001 && m_TargetZoom <= 1.001) {
            return;
        }
        const double z = (std::max)(m_CurrentZoom, 1.001);
        double newCx = m_CenterX + dx / z;
        double newCy = m_CenterY + dy / z;
        clampCenterLocked(z, newCx, newCy);
        if (std::fabs(newCx - m_CenterX) > 1e-5 || std::fabs(newCy - m_CenterY) > 1e-5) {
            m_CenterX = newCx;
            m_CenterY = newCy;
            m_TargetCenterX = newCx;
            m_TargetCenterY = newCy;
            m_HasCustomAnchor = false;
            m_Revision.fetch_add(1, std::memory_order_release);
            changed = true;
        }
    }
    if (changed) {
        notifyWake();
    }
}

void FluxLinkZoomClient::onPointerMove(double localNormX, double localNormY, bool inVideoRegion) {
    bool wake = false;
    {
        std::lock_guard<std::mutex> lock(m_Mutex);
        m_PointerNormX = clampDouble(localNormX, 0.0, 1.0);
        m_PointerNormY = clampDouble(localNormY, 0.0, 1.0);
        m_PointerInVideo = inVideoRegion;

        double vx = 0.0, vy = 0.0;
        const bool wasEdge = m_EdgePanActive;
        m_EdgePanActive = inVideoRegion && (m_CurrentZoom > 1.001 || m_TargetZoom > 1.001) &&
                          (computeEdgeVelocity(m_PointerNormX, m_CurrentZoom, vx) ||
                           computeEdgeVelocity(m_PointerNormY, m_CurrentZoom, vy));
        if (m_EdgePanActive && !wasEdge) {
            m_LastTickUs = nowUs();
            wake = true;
        }
    }
    if (wake) {
        WakeCallback cb = nullptr;
        void* ctx = nullptr;
        {
            std::lock_guard<std::mutex> lock(m_WakeMutex);
            cb = m_WakeCb;
            ctx = m_WakeCtx;
        }
        if (cb) {
            cb(ctx);
        }
    }
}

bool FluxLinkZoomClient::tickAndNeedsRedraw() {
    std::lock_guard<std::mutex> lock(m_Mutex);
    const Uint64 now = nowUs();
    double dt = (m_LastTickUs > 0 && now > m_LastTickUs)
                    ? static_cast<double>(now - m_LastTickUs) / 1000000.0
                    : 0.0;
    m_LastTickUs = now;
    dt = clampDouble(dt, 0.0, 0.05);
    if (dt <= 0.0) {
        return false;
    }

    bool changed = false;
    const double alpha = 1.0 - std::exp(-dt / kZoomTauSec);

    if (std::fabs(m_CurrentZoom - m_TargetZoom) > 0.001) {
        m_CurrentZoom += (m_TargetZoom - m_CurrentZoom) * alpha;
        if (std::fabs(m_CurrentZoom - m_TargetZoom) <= 0.001) {
            m_CurrentZoom = m_TargetZoom;
        }
        changed = true;
    } else if (m_CurrentZoom != m_TargetZoom) {
        m_CurrentZoom = m_TargetZoom;
        changed = true;
    }

    if (m_HasCustomAnchor) {
        if (std::fabs(m_CenterX - m_TargetCenterX) > 0.0002 ||
            std::fabs(m_CenterY - m_TargetCenterY) > 0.0002) {
            m_CenterX += (m_TargetCenterX - m_CenterX) * alpha;
            m_CenterY += (m_TargetCenterY - m_CenterY) * alpha;
            changed = true;
        } else {
            m_CenterX = m_TargetCenterX;
            m_CenterY = m_TargetCenterY;
            m_HasCustomAnchor = false;
        }
    }

    if (m_CurrentZoom > 1.001 && m_PointerInVideo) {
        double vx = 0.0, vy = 0.0;
        const bool edgeX = computeEdgeVelocity(m_PointerNormX, m_CurrentZoom, vx);
        const bool edgeY = computeEdgeVelocity(m_PointerNormY, m_CurrentZoom, vy);
        m_EdgePanActive = edgeX || edgeY;
        if (m_EdgePanActive) {
            const double prevX = m_CenterX;
            const double prevY = m_CenterY;
            m_CenterX += vx * dt;
            m_CenterY += vy * dt;
            clampCenterLocked(m_CurrentZoom, m_CenterX, m_CenterY);
            if (std::fabs(m_CenterX - prevX) > 1e-6 || std::fabs(m_CenterY - prevY) > 1e-6) {
                m_HasCustomAnchor = false;
                m_TargetCenterX = m_CenterX;
                m_TargetCenterY = m_CenterY;
                changed = true;
            }
        }
    } else {
        m_EdgePanActive = false;
    }

    const double prevCx = m_CenterX;
    const double prevCy = m_CenterY;
    clampCenterLocked(m_CurrentZoom, m_CenterX, m_CenterY);
    if (std::fabs(m_CenterX - prevCx) > 1e-6 || std::fabs(m_CenterY - prevCy) > 1e-6) {
        changed = true;
    }

    m_ZoomFast.store(static_cast<float>(m_CurrentZoom), std::memory_order_release);
    m_ZoomActiveFast.store(
        m_CurrentZoom > 1.001 || m_TargetZoom > 1.001 || m_EdgePanActive,
        std::memory_order_release
    );

    if (changed) {
        m_Revision.fetch_add(1, std::memory_order_release);
    }
    return changed;
}

bool FluxLinkZoomClient::isZoomed() const {
    return m_ZoomActiveFast.load(std::memory_order_acquire);
}

bool FluxLinkZoomClient::hasActiveWork() const {
    std::lock_guard<std::mutex> lock(m_Mutex);
    return std::fabs(m_CurrentZoom - m_TargetZoom) > 0.001 ||
           m_HasCustomAnchor ||
           m_EdgePanActive;
}

float FluxLinkZoomClient::getZoom() const {
    return m_ZoomFast.load(std::memory_order_acquire);
}

uint64_t FluxLinkZoomClient::revision() const {
    return m_Revision.load(std::memory_order_acquire);
}

void FluxLinkZoomClient::getUvRect(float& u0, float& v0, float& u1, float& v1) const {
    std::lock_guard<std::mutex> lock(m_Mutex);
    const double z = (std::max)(m_CurrentZoom, 1.0);
    if (z <= 1.0001) {
        u0 = 0.0f;
        v0 = 0.0f;
        u1 = 1.0f;
        v1 = 1.0f;
        return;
    }
    const double half = 0.5 / z;
    double cx = m_CenterX;
    double cy = m_CenterY;
    clampCenterLocked(z, cx, cy);
    u0 = static_cast<float>(clampDouble(cx - half, 0.0, 1.0));
    v0 = static_cast<float>(clampDouble(cy - half, 0.0, 1.0));
    u1 = static_cast<float>(clampDouble(cx + half, 0.0, 1.0));
    v1 = static_cast<float>(clampDouble(cy + half, 0.0, 1.0));
}

void FluxLinkZoomClient::getSourceCropRect(int frameW, int frameH, SDL_Rect& outRect) const {
    float u0 = 0.0f, v0 = 0.0f, u1 = 1.0f, v1 = 1.0f;
    getUvRect(u0, v0, u1, v1);
    const int x0 = std::clamp(static_cast<int>(std::lround(u0 * frameW)), 0, (std::max)(0, frameW - 1));
    const int y0 = std::clamp(static_cast<int>(std::lround(v0 * frameH)), 0, (std::max)(0, frameH - 1));
    const int x1 = std::clamp(static_cast<int>(std::lround(u1 * frameW)), x0 + 1, frameW);
    const int y1 = std::clamp(static_cast<int>(std::lround(v1 * frameH)), y0 + 1, frameH);
    outRect.x = x0;
    outRect.y = y0;
    outRect.w = (std::max)(1, x1 - x0);
    outRect.h = (std::max)(1, y1 - y0);
}

void FluxLinkZoomClient::mapLocalToRemote(double localNormX, double localNormY,
                                          double& remoteNormX, double& remoteNormY) const {
    const double lx = clampDouble(localNormX, 0.0, 1.0);
    const double ly = clampDouble(localNormY, 0.0, 1.0);
    float u0 = 0.0f, v0 = 0.0f, u1 = 1.0f, v1 = 1.0f;
    getUvRect(u0, v0, u1, v1);
    remoteNormX = clampDouble(u0 + lx * (u1 - u0), 0.0, 1.0);
    remoteNormY = clampDouble(v0 + ly * (v1 - v0), 0.0, 1.0);
}

void FluxLinkZoomClient::mapRemoteNormToLocal(double remoteNormX, double remoteNormY,
                                              double& localNormX, double& localNormY) const {
    const double rx = clampDouble(remoteNormX, 0.0, 1.0);
    const double ry = clampDouble(remoteNormY, 0.0, 1.0);
    float u0 = 0.0f, v0 = 0.0f, u1 = 1.0f, v1 = 1.0f;
    getUvRect(u0, v0, u1, v1);
    const double uw = (std::max)(static_cast<double>(u1 - u0), 1e-6);
    const double vh = (std::max)(static_cast<double>(v1 - v0), 1e-6);
    localNormX = clampDouble((rx - u0) / uw, 0.0, 1.0);
    localNormY = clampDouble((ry - v0) / vh, 0.0, 1.0);
}

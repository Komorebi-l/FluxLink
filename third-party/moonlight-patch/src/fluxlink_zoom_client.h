/**
 * @file fluxlink_zoom_client.h
 * @brief Client-side GPU viewport zoom (100%-300%) with smooth animation,
 *        edge-follow panning, and exact mouse coordinate mapping.
 *        Keeps host resolution and stream sharpness untouched (NetEase UU style).
 */
#pragma once

#include "SDL_compat.h"

#include <atomic>
#include <cstdint>
#include <mutex>

#define SDL_CODE_FLUXLINK_ZOOM 111
#define FLUXLINK_WM_SET_ZOOM (0x8000u + 0x46u)

class FluxLinkZoomClient {
public:
    using WakeCallback = void (*)(void* ctx);

    static FluxLinkZoomClient& instance();

    // Reset zoom to 100% centered (called on session start/end).
    void reset(bool immediate = true);

    // Set target zoom in percent [100, 300]. Thread-safe (may be called from Win32 WndProc).
    void setTargetPercent(int percent, bool resetCenter = false, bool immediate = false);

    // Step through discrete zoom presets (100, 125, 150, 175, 200, 250, 300).
    void stepZoom(int dir, double anchorLocalNormX = 0.5, double anchorLocalNormY = 0.5);

    // Smooth wheel zoom anchored around local normalized pointer position [0, 1].
    void zoomWheel(float deltaSteps, double anchorLocalNormX, double anchorLocalNormY);

    // Pan viewport center by fraction of the currently visible width/height.
    void panByVisibleFraction(double dx, double dy);

    // Track pointer position in video-region normalized coordinates [0, 1] for edge-follow pan.
    void onPointerMove(double localNormX, double localNormY, bool inVideoRegion);

    // Advance smooth zoom animation and edge-follow pan. Returns true if viewport changed.
    bool tickAndNeedsRedraw();

    // Fast lock-free queries.
    bool isZoomed() const;
    bool hasActiveWork() const;
    float getZoom() const;
    uint64_t revision() const;

    // Viewport rectangles in full-frame normalized [0, 1] coordinates.
    void getUvRect(float& u0, float& v0, float& u1, float& v1) const;

    // Source pixel crop rectangle for SDL software/fallback renderer.
    void getSourceCropRect(int frameW, int frameH, SDL_Rect& outRect) const;

    // Coordinate mappings between local video-region normalized [0, 1] and remote desktop [0, 1].
    void mapLocalToRemote(double localNormX, double localNormY,
                          double& remoteNormX, double& remoteNormY) const;
    void mapRemoteNormToLocal(double remoteNormX, double remoteNormY,
                              double& localNormX, double& localNormY) const;

    // Render wake callback (registered by Pacer for low-latency redraw while zoomed).
    void setWakeCallback(WakeCallback cb, void* ctx);

private:
    FluxLinkZoomClient();
    ~FluxLinkZoomClient() = default;

    void clampCenterLocked(double zoom, double& cx, double& cy) const;
    void notifyWake();
    static Uint64 nowUs();

    mutable std::mutex m_Mutex;
    double m_CurrentZoom = 1.0;
    double m_TargetZoom = 1.0;
    double m_CenterX = 0.5;
    double m_CenterY = 0.5;
    double m_TargetCenterX = 0.5;
    double m_TargetCenterY = 0.5;
    bool m_HasCustomAnchor = false;

    double m_PointerNormX = 0.5;
    double m_PointerNormY = 0.5;
    bool m_PointerInVideo = false;
    bool m_EdgePanActive = false;

    Uint64 m_LastTickUs = 0;

    std::atomic<uint64_t> m_Revision {1};
    std::atomic<float> m_ZoomFast {1.0f};
    std::atomic<bool> m_ZoomActiveFast {false};

    std::mutex m_WakeMutex;
    WakeCallback m_WakeCb = nullptr;
    void* m_WakeCtx = nullptr;
};

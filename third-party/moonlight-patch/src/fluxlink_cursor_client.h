/**
 * @file fluxlink_cursor_client.h
 * @brief Client-side local hardware cursor renderer (0ms latency) with 64-entry LRU cache,
 *        DPI scaling, warp echo suppression, and Win32 WM_SETCURSOR subclass guard.
 */
#pragma once

#include <QtGlobal>

#include "SDL_compat.h"

#include <atomic>
#include <cstdint>
#include <deque>
#include <list>
#include <mutex>
#include <unordered_map>
#include <vector>

#define SDL_CODE_FLUXLINK_CURSOR 110

class FluxLinkCursorClient {
public:
    static FluxLinkCursorClient& instance();

    void attachWindow(SDL_Window* window, int streamWidth, int streamHeight);
    void detachWindow();

    // Must be called ONLY on the SDL main thread.
    void processPendingEvents();
    void syncMode(bool absoluteMode, bool captureActive, bool relativeActive, bool inVideoRegion);
    void onWindowGeometryChanged();

    bool isLocalCursorActive() const;
    bool consumeWarpEcho(int windowX, int windowY);

#ifdef Q_OS_WIN32
    bool handleWin32SetCursor();
#endif

private:
    FluxLinkCursorClient();
    ~FluxLinkCursorClient();

    enum class PendingKind {
        ProtoReady,
        Shape,
        Set,
        Warp,
    };

    struct PendingEvent {
        PendingKind kind = PendingKind::Set;
        uint32_t caps = 0;
        uint64_t hash = 0;
        uint16_t width = 0;
        uint16_t height = 0;
        int16_t hotX = 0;
        int16_t hotY = 0;
        uint8_t visible = 1;
        uint8_t encoding = 0;
        uint16_t flags = 0;
        uint16_t normX = 0;
        uint16_t normY = 0;
        uint32_t seq = 0;
        std::vector<uint8_t> payload;
    };

    struct CacheEntry {
        std::vector<uint8_t> rgba;
        uint16_t width = 0;
        uint16_t height = 0;
        int16_t hotX = 0;
        int16_t hotY = 0;
        SDL_Cursor* cursor = nullptr;
        float builtScale = 1.0f;
        std::list<uint64_t>::iterator lruIt;
    };

    static void onProtoReadyCb(uint32_t caps);
    static void onCursorShapeCb(uint64_t hash,
                                uint16_t width,
                                uint16_t height,
                                int16_t hotX,
                                int16_t hotY,
                                uint8_t visible,
                                uint8_t encoding,
                                uint16_t flags,
                                const uint8_t* payload,
                                uint32_t payloadLen);
    static void onCursorSetCb(uint64_t hash, uint8_t visible);
    static void onCursorWarpCb(uint16_t normX, uint16_t normY, uint32_t seq);

    void enqueueEvent(PendingEvent ev);
    void pushWakeEvent();

    float computeCursorScale() const;
    bool isInGeomGrace() const;
    SDL_Cursor* buildScaledCursor(const CacheEntry& entry, float scale) const;
    SDL_Cursor* getOrBuildCursor(uint64_t hash);
    void touchLru(uint64_t hash);
    void evictIfNeeded();
    void clearCache();
    void applyCursorToSdl(bool inVideoRegion);
    void installWin32Subclass();
    void removeWin32Subclass();

    bool m_KillSwitch = false;
    SDL_Window* m_Window = nullptr;
    int m_StreamWidth = 0;
    int m_StreamHeight = 0;

    bool m_HostSupportsLocalCursor = false;
    bool m_SentHostLocalMode = false;
    bool m_AbsoluteMode = true;
    bool m_CaptureActive = false;
    bool m_RelativeActive = false;
    bool m_InVideoRegion = false;
    bool m_HostCursorVisible = true;
    uint64_t m_CurrentHash = 0;
    float m_LastScale = 1.0f;
    std::atomic<bool> m_LocalCursorActive {false};

    // Warp echo suppression
    bool m_HasWarpGuard = false;
    int m_WarpGuardX = 0;
    int m_WarpGuardY = 0;
    Uint64 m_WarpGuardUntilMs = 0;
    Uint64 m_GeomGraceUntilMs = 0;

    // 64-entry LRU cache (SDL main thread only)
    std::list<uint64_t> m_Lru;
    std::unordered_map<uint64_t, CacheEntry> m_Cache;

    // Pending cross-thread queue
    std::mutex m_QueueMutex;
    std::deque<PendingEvent> m_Pending;

#ifdef Q_OS_WIN32
    void* m_SubclassedHwnd = nullptr;
    void* m_OrigWndProc = nullptr;
#endif
};

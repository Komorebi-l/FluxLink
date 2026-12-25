#!/usr/bin/env python3
"""Apply FluxLink white-label and hidden-start patches to moonlight-qt v6.2.0."""

import shutil
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent


def replace_exact(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(
            f"[{label}] expected exactly 1 match in {path}, found {count}"
        )
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def patch_app_pro(root: Path) -> None:
    path = root / "app/app.pro"
    replace_exact(
        path,
        "    TARGET = Moonlight",
        "    TARGET = fluxlink-player",
        "app.pro TARGET",
    )
    replace_exact(
        path,
        """    QMAKE_TARGET_COMPANY = Moonlight Game Streaming Project
    QMAKE_TARGET_DESCRIPTION = Moonlight Game Streaming Client
    QMAKE_TARGET_PRODUCT = Moonlight""",
        """    QMAKE_TARGET_COMPANY = FluxLink
    QMAKE_TARGET_DESCRIPTION = FluxLink Remote Display Player
    QMAKE_TARGET_PRODUCT = FluxLink Player""",
        "app.pro target metadata",
    )


def patch_main_cpp(root: Path) -> None:
    path = root / "app/main.cpp"
    replace_exact(
        path,
        """    QCoreApplication::setOrganizationName("Moonlight Game Streaming Project");
    QCoreApplication::setOrganizationDomain("moonlight-stream.com");
    QCoreApplication::setApplicationName("Moonlight");""",
        """    QCoreApplication::setOrganizationName("FluxLink");
    QCoreApplication::setOrganizationDomain("fluxlink.local");
    QCoreApplication::setApplicationName("Player");""",
        "main.cpp QSettings identity",
    )
    replace_exact(
        path,
        'swprintf_s(dmpFileName, L"%ls\\\\Moonlight-%I64u.dmp",',
        'swprintf_s(dmpFileName, L"%ls\\\\FluxLinkPlayer-%I64u.dmp",',
        "main.cpp dump filename",
    )
    replace_exact(
        path,
        'QString("Moonlight-%1.log")',
        'QString("FluxLinkPlayer-%1.log")',
        "main.cpp log filename",
    )
    replace_exact(
        path,
        'QStringList("Moonlight-*.log")',
        'QStringList("FluxLinkPlayer-*.log")',
        "main.cpp log rotation pattern",
    )
    replace_exact(
        path,
        'engine.rootContext()->setContextProperty("runConfigChecks", commandLineParserResult == GlobalCommandLineParser::NormalStartRequested);',
        """engine.rootContext()->setContextProperty("runConfigChecks", commandLineParserResult == GlobalCommandLineParser::NormalStartRequested);
        engine.rootContext()->setContextProperty("fluxlinkHideUi", qEnvironmentVariableIntValue("FLUXLINK_HIDE_UI") == 1);""",
        "main.cpp fluxlinkHideUi property",
    )


def patch_main_qml(root: Path) -> None:
    path = root / "app/gui/main.qml"
    replace_exact(
        path,
        """        // Show the window according to the user's preferences
        if (SystemProperties.hasDesktopEnvironment) {
            if (StreamingPreferences.uiDisplayMode == StreamingPreferences.UI_MAXIMIZED) {
                window.showMaximized()
            }
            else if (StreamingPreferences.uiDisplayMode == StreamingPreferences.UI_FULLSCREEN) {
                window.showFullScreen()
            }
            else {
                window.show()
            }
        } else {
            window.showFullScreen()
        }""",
        """        // Show the window according to the user's preferences
        if (!fluxlinkHideUi) {
            if (SystemProperties.hasDesktopEnvironment) {
                if (StreamingPreferences.uiDisplayMode == StreamingPreferences.UI_MAXIMIZED) {
                    window.showMaximized()
                }
                else if (StreamingPreferences.uiDisplayMode == StreamingPreferences.UI_FULLSCREEN) {
                    window.showFullScreen()
                }
                else {
                    window.show()
                }
            } else {
                window.showFullScreen()
            }
        }""",
        "main.qml hide window when fluxlinkHideUi",
    )


def patch_cli_pair_qml(root: Path) -> None:
    path = root / "app/gui/CliPair.qml"
    replace_exact(
        path,
        """    function onFailed(message) {
        stageIndicator.visible = false
        errorDialog.text = message
        errorDialog.open()
    }

    function onSuccess(appName) {
        stageIndicator.visible = false
        pairCompleteDialog.open()
    }""",
        """    function onFailed(message) {
        if (fluxlinkHideUi) {
            console.error(message)
            Qt.exit(1)
            return
        }
        stageIndicator.visible = false
        errorDialog.text = message
        errorDialog.open()
    }

    function onSuccess(appName) {
        if (fluxlinkHideUi) {
            Qt.quit()
            return
        }
        stageIndicator.visible = false
        pairCompleteDialog.open()
    }""",
        "CliPair.qml headless exit",
    )


def patch_cli_quit_qml(root: Path) -> None:
    path = root / "app/gui/CliQuitStreamSegue.qml"
    replace_exact(
        path,
        """    function onFailure(message) {
        errorDialog.text = message
        errorDialog.open()
    }""",
        """    function onFailure(message) {
        if (fluxlinkHideUi) {
            console.error(message)
            Qt.exit(1)
            return
        }
        errorDialog.text = message
        errorDialog.open()
    }""",
        "CliQuitStreamSegue.qml headless exit",
    )


def patch_cli_start_stream_qml(root: Path) -> None:
    path = root / "app/gui/CliStartStreamSegue.qml"
    replace_exact(
        path,
        """    function onLaunchFailed(message) {
        errorDialog.text = message
        errorDialog.open()
        console.error(message)
    }

    function onAppQuitRequired(appName) {
        quitAppDialog.appName = appName
        quitAppDialog.open()
    }""",
        """    function onLaunchFailed(message) {
        if (fluxlinkHideUi) {
            console.error(message)
            Qt.exit(1)
            return
        }
        errorDialog.text = message
        errorDialog.open()
        console.error(message)
    }

    function onAppQuitRequired(appName) {
        if (fluxlinkHideUi) {
            quitAppDialog.appName = appName
            quitAppDialog.quitApp()
            return
        }
        quitAppDialog.appName = appName
        quitAppDialog.open()
    }""",
        "CliStartStreamSegue.qml headless exit",
    )


def patch_stream_segue_qml(root: Path) -> None:
    path = root / "app/gui/StreamSegue.qml"
    replace_exact(
        path,
        """        // Show the Qt window again to show quit segue
        window.visible = true""",
        """        // Show the Qt window again to show quit segue
        if (!fluxlinkHideUi) {
            window.visible = true
        }""",
        "StreamSegue.qml quitStarting guard",
    )
    replace_exact(
        path,
        """        else {
            // Show the Qt window again after streaming
            window.visible = true""",
        """        else {
            if (fluxlinkHideUi) {
                if (streamSegueErrorDialog.text) {
                    console.error(streamSegueErrorDialog.text)
                    Qt.exit(1)
                } else {
                    Qt.quit()
                }
                return
            }

            // Show the Qt window again after streaming
            window.visible = true""",
        "StreamSegue.qml sessionFinished headless exit",
    )
    replace_exact(
        path,
        """                var text = session.launchWarnings[i]
                console.warn(text)

                // Show the tooltip for 3 seconds""",
        """                var text = session.launchWarnings[i]
                console.warn(text)
                if (fluxlinkHideUi) {
                    continue
                }

                // Show the tooltip for 3 seconds""",
        "StreamSegue.qml skip toast delay when hidden",
    )


def patch_session_cpp(root: Path) -> None:
    path = root / "app/streaming/session.cpp"
    replace_exact(
        path,
        """#include <Limelight.h>
#include "SDL_compat.h"
#include "utils.h" """,
        """#include <Limelight.h>
#include "SDL_compat.h"
#include "utils.h"
#ifdef Q_OS_WIN32
#include <SDL_syswm.h>
#include <Windows.h>
#endif""",
        "session.cpp win32 includes (trailing space fallback)",
    ) if '#include "utils.h" ' in path.read_text(encoding="utf-8") else replace_exact(
        path,
        """#include <Limelight.h>
#include "SDL_compat.h"
#include "utils.h\"""",
        """#include <Limelight.h>
#include "SDL_compat.h"
#include "utils.h"
#ifdef Q_OS_WIN32
#include <SDL_syswm.h>
#include <Windows.h>
#endif""",
        "session.cpp win32 includes",
    )
    replace_exact(
        path,
        '    std::string windowName = QString(m_Computer->name + " - Moonlight").toStdString();',
        '    std::string windowName = QString(m_Computer->name + " - FluxLink").toStdString();',
        "session.cpp window title",
    )
    replace_exact(
        path,
        """    // We always want a resizable window with High DPI enabled
    Uint32 defaultWindowFlags = SDL_WINDOW_ALLOW_HIGHDPI | SDL_WINDOW_RESIZABLE;

    // If we're starting in windowed mode and the Moonlight GUI is maximized or
    // minimized, match that with the streaming window.
    if (!m_IsFullScreen && m_QtWindow != nullptr) {""",
        """    // We always want a resizable window with High DPI enabled
    const bool fluxlinkStartHidden = !m_IsFullScreen && qEnvironmentVariableIntValue("FLUXLINK_START_HIDDEN") == 1;
    Uint32 defaultWindowFlags = SDL_WINDOW_ALLOW_HIGHDPI | SDL_WINDOW_RESIZABLE;
    if (fluxlinkStartHidden) {
        defaultWindowFlags |= SDL_WINDOW_HIDDEN;
    }

    // If we're starting in windowed mode and the Moonlight GUI is maximized or
    // minimized, match that with the streaming window.
    if (!m_IsFullScreen && !fluxlinkStartHidden && m_QtWindow != nullptr) {""",
        "session.cpp SDL_WINDOW_HIDDEN",
    )
    replace_exact(
        path,
        "    m_InputHandler->setWindow(m_Window);",
        """#ifdef Q_OS_WIN32
    {
        SDL_SysWMinfo wmInfo;
        SDL_VERSION(&wmInfo.version);
        if (SDL_GetWindowWMInfo(m_Window, &wmInfo) && wmInfo.subsystem == SDL_SYSWM_WINDOWS) {
            SetPropW(wmInfo.info.win.window, L"FluxLinkStreamWindow", (HANDLE)1);
            SetPropW(wmInfo.info.win.window, L"FluxLinkZoomCap", (HANDLE)1);
            LiSetFluxWindowHandle(wmInfo.info.win.window);
        }
    }
#endif
    m_InputHandler->setWindow(m_Window);""",
        "session.cpp FluxLinkStreamWindow property",
    )


def patch_fluxlink_b1_sources(root: Path) -> None:
    src_dir = SCRIPT_DIR / "src"
    dst_dir = root / "moonlight-common-c/moonlight-common-c/src"
    for name in [
        "fluxlink_proto.h",
        "fluxlink_telemetry.h",
        "fluxlink_telemetry.c",
    ]:
        shutil.copy2(src_dir / name, dst_dir / name)

    pro_path = root / "moonlight-common-c/moonlight-common-c.pro"
    replace_exact(
        pro_path,
        "    $$COMMON_C_DIR/src/VideoStream.c",
        "    $$COMMON_C_DIR/src/VideoStream.c \\\n    $$COMMON_C_DIR/src/fluxlink_telemetry.c",
        "moonlight-common-c.pro add fluxlink_telemetry.c",
    )
    replace_exact(
        pro_path,
        "    $$COMMON_C_DIR/src/Limelight.h",
        "    $$COMMON_C_DIR/src/Limelight.h \\\n    $$COMMON_C_DIR/src/fluxlink_proto.h \\\n    $$COMMON_C_DIR/src/fluxlink_telemetry.h",
        "moonlight-common-c.pro add fluxlink headers",
    )


def patch_fluxlink_b1_rtp_queue(root: Path) -> None:
    path = root / "moonlight-common-c/moonlight-common-c/src/RtpVideoQueue.c"
    replace_exact(
        path,
        '#include "Limelight-internal.h"',
        '#include "Limelight-internal.h"\n#include "fluxlink_telemetry.h"',
        "RtpVideoQueue.c include fluxlink_telemetry.h",
    )
    replace_exact(
        path,
        """                    // Notify the host of the loss of this frame
                    if (!queue->reportedLostFrame) {
                        notifyFrameLost(queue->currentFrameNumber, false);
                    }""",
        """                    // Notify telemetry & host of unrecovered FEC block
                    flux_telemetry_on_fec_block(
                        (uint16_t)queue->bufferDataPackets,
                        (uint16_t)queue->bufferParityPackets,
                        (uint16_t)queue->receivedDataPackets,
                        (uint16_t)queue->receivedParityPackets,
                        (uint16_t)queue->missingPackets,
                        true
                    );
                    // Notify the host of the loss of this frame
                    if (!queue->reportedLostFrame) {
                        notifyFrameLost(queue->currentFrameNumber, false);
                    }""",
        "RtpVideoQueue.c record unrecovered FEC block (missed block)",
    )
    replace_exact(
        path,
        """            else {
                Limelog("Unrecoverable frame %d: %d+%d=%d received < %d needed\\n",""",
        """            else {
                flux_telemetry_on_fec_block(
                    (uint16_t)queue->bufferDataPackets,
                    (uint16_t)queue->bufferParityPackets,
                    (uint16_t)queue->receivedDataPackets,
                    (uint16_t)queue->receivedParityPackets,
                    (uint16_t)queue->missingPackets,
                    true
                );
                Limelog("Unrecoverable frame %d: %d+%d=%d received < %d needed\\n",""",
        "RtpVideoQueue.c record unrecovered FEC block (new frame)",
    )
    replace_exact(
        path,
        """    if (!queuePacket(queue, packetEntry, packet, length, !isBefore16(packet->sequenceNumber, queue->bufferFirstParitySequenceNumber), false)) {
        return RTPF_RET_REJECTED;
    }""",
        """    bool fluxIsParity = !isBefore16(packet->sequenceNumber, queue->bufferFirstParitySequenceNumber);
    uint32_t fluxTxTimeUs = 0;
    memcpy(&fluxTxTimeUs, ((const uint8_t*)packet) + sizeof(*packet), sizeof(fluxTxTimeUs));
    flux_telemetry_on_video_packet(nvPacket->frameIndex, fluxTxTimeUs, length, fluxIsParity);

    if (!queuePacket(queue, packetEntry, packet, length, fluxIsParity, false)) {
        return RTPF_RET_REJECTED;
    }""",
        "RtpVideoQueue.c capture tx_time_us and packet stats",
    )
    replace_exact(
        path,
        """        if (reconstructFrame(queue) == 0) {
            // Stage the complete FEC block for use once reassembly is complete
            stageCompleteFecBlock(queue);""",
        """        if (reconstructFrame(queue) == 0) {
            flux_telemetry_on_fec_block(
                (uint16_t)queue->bufferDataPackets,
                (uint16_t)queue->bufferParityPackets,
                (uint16_t)queue->receivedDataPackets,
                (uint16_t)queue->receivedParityPackets,
                (uint16_t)queue->missingPackets,
                false
            );
            // Stage the complete FEC block for use once reassembly is complete
            stageCompleteFecBlock(queue);""",
        "RtpVideoQueue.c record completed FEC block",
    )


def patch_fluxlink_b1_control_stream(root: Path) -> None:
    path = root / "moonlight-common-c/moonlight-common-c/src/ControlStream.c"
    replace_exact(
        root / "moonlight-common-c/moonlight-common-c/src/ControlStream.c",
        '#include "Limelight-internal.h"',
        '#include "Limelight-internal.h"\n#include "fluxlink_proto.h"\n#include "fluxlink_telemetry.h"',
        "ControlStream.c include FluxLink headers",
    )
    replace_exact(
        path,
        """            // Process client callbacks in a separate thread
            if (needsAsyncCallback(ctlHdr->type)) {""",
        """            // FluxLink Protocol v2 handshake response
            if (ctlHdr->type == FLUX_PTYPE_HELLO) {
                if (packetLength >= (int)(sizeof(*ctlHdr) + sizeof(flux_hello_t))) {
                    flux_hello_t hello;
                    memcpy(&hello, ((const char*)ctlHdr) + sizeof(*ctlHdr), sizeof(hello));
                    if (hello.magic == FLUX_PROTO_MAGIC && hello.proto_ver == FLUX_PROTO_V2) {
                        fluxHostCaps = hello.caps;
                        fluxProtoV2Confirmed = true;
                        Limelog("FLUXLINK_PROTO_V2_OK (caps=0x%08x)\\n", hello.caps);
                        if (fluxCursorCallbacks.onProtoReady != NULL) {
                            fluxCursorCallbacks.onProtoReady(hello.caps);
                        }
                    }
                    else {
                        fluxProtoMismatchLogged = true;
                        Limelog("FLUXLINK_PROTO_MISMATCH: expected %u got %u\\n", FLUX_PROTO_V2, (unsigned)hello.proto_ver);
                    }
                }
                else {
                    fluxProtoMismatchLogged = true;
                    Limelog("FLUXLINK_PROTO_MISMATCH: runt FLUX_HELLO (%d)\\n", packetLength);
                }
                free(ctlHdr);
                continue;
            }

            // FluxLink Protocol v2 local hardware cursor sync
            if (ctlHdr->type == FLUX_PTYPE_CURSOR_SHAPE) {
                if (fluxCursorCallbacks.onCursorShape != NULL &&
                    packetLength >= (int)(sizeof(*ctlHdr) + sizeof(flux_cursor_shape_hdr_t))) {
                    flux_cursor_shape_hdr_t hdr;
                    const uint8_t* body = ((const uint8_t*)ctlHdr) + sizeof(*ctlHdr);
                    memcpy(&hdr, body, sizeof(hdr));
                    if (hdr.payload_len <= FLUX_CURSOR_MAX_PAYLOAD &&
                        sizeof(*ctlHdr) + sizeof(hdr) + hdr.payload_len <= (size_t)packetLength) {
                        fluxCursorCallbacks.onCursorShape(
                            hdr.hash,
                            hdr.width,
                            hdr.height,
                            hdr.hot_x,
                            hdr.hot_y,
                            hdr.visible,
                            hdr.encoding,
                            hdr.flags,
                            body + sizeof(hdr),
                            hdr.payload_len
                        );
                    }
                }
                free(ctlHdr);
                continue;
            }

            if (ctlHdr->type == FLUX_PTYPE_CURSOR_SET) {
                if (fluxCursorCallbacks.onCursorSet != NULL &&
                    packetLength >= (int)(sizeof(*ctlHdr) + sizeof(flux_cursor_set_t))) {
                    flux_cursor_set_t msg;
                    memcpy(&msg, ((const uint8_t*)ctlHdr) + sizeof(*ctlHdr), sizeof(msg));
                    fluxCursorCallbacks.onCursorSet(msg.hash, msg.visible);
                }
                free(ctlHdr);
                continue;
            }

            if (ctlHdr->type == FLUX_PTYPE_CURSOR_WARP) {
                if (fluxCursorCallbacks.onCursorWarp != NULL &&
                    packetLength >= (int)(sizeof(*ctlHdr) + sizeof(flux_cursor_warp_t))) {
                    flux_cursor_warp_t msg;
                    memcpy(&msg, ((const uint8_t*)ctlHdr) + sizeof(*ctlHdr), sizeof(msg));
                    fluxCursorCallbacks.onCursorWarp(msg.norm_x, msg.norm_y, msg.seq);
                }
                free(ctlHdr);
                continue;
            }

            // Process client callbacks in a separate thread
            if (needsAsyncCallback(ctlHdr->type)) {""",
        "ControlStream.c handle FLUX_HELLO response",
    )
    replace_exact(
        path,
        """        while (!PltIsThreadInterrupted(&lossStatsThread)) {
            // For Sunshine servers, send the more detailed per-frame FEC messages""",
        """        uint32_t lastFluxFbUs = flux_now_us32();
        while (!PltIsThreadInterrupted(&lossStatsThread)) {
            // FluxLink Protocol v2: timeout legacy hosts and send 200ms unreliable ABR feedback once confirmed
            if (IS_SUNSHINE() && peer != NULL) {
                uint32_t nowFbUs = flux_now_us32();
                if (!fluxProtoV2Confirmed) {
                    if (!fluxProtoMismatchLogged && fluxHelloSentUs != 0 &&
                        (uint32_t)(nowFbUs - fluxHelloSentUs) >= 5000000u) {
                        fluxProtoMismatchLogged = true;
                        Limelog("FLUXLINK_PROTO_MISMATCH: host did not reply to FLUX_HELLO within 5s (legacy host)\\n");
                    }
                } else if ((uint32_t)(nowFbUs - lastFluxFbUs) >= 200000u) {
                    uint32_t rttMs = 0, rttVarMs = 0;
                    flux_net_feedback_t fb;
                    LiGetEstimatedRttInfo(&rttMs, &rttVarMs);
                    flux_telemetry_build_feedback(&fb, rttMs, rttVarMs);
                    sendMessageEnet(
                        FLUX_PTYPE_NET_FEEDBACK,
                        (short)sizeof(fb),
                        &fb,
                        FLUX_CH_FEEDBACK,
                        ENET_PACKET_FLAG_UNSEQUENCED,
                        false
                    );
                    lastFluxFbUs = nowFbUs;
                }
            }

            // For Sunshine servers, send the more detailed per-frame FEC messages""",
        "ControlStream.c send 200ms FLUX_NET_FEEDBACK",
    )
    replace_exact(
        path,
        """            // Wait a bit
            PltSleepMsInterruptible(&lossStatsThread, PERIODIC_PING_INTERVAL_MS);""",
        """            // Wake every 200ms for FluxLink ABR telemetry cadence
            PltSleepMsInterruptible(&lossStatsThread, 200);""",
        "ControlStream.c 200ms telemetry cadence",
    )
    replace_exact(
        path,
        """    // Send START A
    if (!sendMessageAndDiscardReply(packetTypes[IDX_START_A],""",
        """    // Reset telemetry and send FluxLink Protocol v2 handshake on dedicated control channel
    if (IS_SUNSHINE() && peer != NULL) {
        const char* fluxDisableCursor = getenv("FLUXLINK_DISABLE_LOCAL_CURSOR");
        flux_hello_t hello;
        flux_telemetry_reset();
        fluxHostCaps = 0;
        fluxProtoV2Confirmed = false;
        fluxProtoMismatchLogged = false;
        fluxHelloSentUs = flux_now_us32();
        memset(&hello, 0, sizeof(hello));
        hello.magic = FLUX_PROTO_MAGIC;
        hello.proto_ver = FLUX_PROTO_V2;
        hello.caps = FLUX_CAP_ABR | FLUX_CAP_PACING | FLUX_CAP_TX_TIME |
                     ((fluxDisableCursor != NULL && strcmp(fluxDisableCursor, "1") == 0) ? 0u : FLUX_CAP_LOCAL_CURSOR);
        sendMessageEnet(
            FLUX_PTYPE_HELLO,
            (short)sizeof(hello),
            &hello,
            FLUX_CH_CTRL,
            ENET_PACKET_FLAG_RELIABLE,
            false
        );
    }

    // Send START A
    if (!sendMessageAndDiscardReply(packetTypes[IDX_START_A],""",
        "ControlStream.c send FLUX_HELLO on connect",
    )


def patch_fluxlink_b2_cursor_api(root: Path) -> None:
    limelight_h = root / "moonlight-common-c/moonlight-common-c/src/Limelight.h"
    replace_exact(
        limelight_h,
        """uint32_t LiGetHostFeatureFlags(void);

#ifdef __cplusplus""",
        """uint32_t LiGetHostFeatureFlags(void);

// FluxLink Protocol v2 local hardware cursor callbacks and mode control
typedef struct _FLUX_CURSOR_CALLBACKS {
    void (*onProtoReady)(uint32_t caps);
    void (*onCursorShape)(uint64_t hash,
                          uint16_t width,
                          uint16_t height,
                          int16_t hotX,
                          int16_t hotY,
                          uint8_t visible,
                          uint8_t encoding,
                          uint16_t flags,
                          const uint8_t* payload,
                          uint32_t payloadLen);
    void (*onCursorSet)(uint64_t hash, uint8_t visible);
    void (*onCursorWarp)(uint16_t normX, uint16_t normY, uint32_t seq);
} FLUX_CURSOR_CALLBACKS;

void LiSetFluxCursorCallbacks(const FLUX_CURSOR_CALLBACKS* callbacks);
int LiSendFluxCursorMode(bool localCursorEnabled);
void LiSetFluxWindowHandle(void* nativeHwnd);

#ifdef __cplusplus""",
        "Limelight.h declare FluxLink cursor API",
    )

    ctl_c = root / "moonlight-common-c/moonlight-common-c/src/ControlStream.c"
    replace_exact(
        ctl_c,
        "static bool encryptedControlStream;",
        """static bool encryptedControlStream;
static bool fluxProtoV2Confirmed = false;
static uint32_t fluxHostCaps = 0;
static bool fluxProtoMismatchLogged = false;
static uint32_t fluxHelloSentUs = 0;
static FLUX_CURSOR_CALLBACKS fluxCursorCallbacks = { 0 };""",
        "ControlStream.c declare FluxLink state variables",
    )
    replace_exact(
        ctl_c,
        "static bool sendMessageAndDiscardReply(",
        """void LiSetFluxCursorCallbacks(const FLUX_CURSOR_CALLBACKS* callbacks) {
    bool replayReady = false;
    uint32_t replayCaps = 0;
    if (callbacks != NULL) {
        fluxCursorCallbacks = *callbacks;
        if (fluxProtoV2Confirmed && callbacks->onProtoReady != NULL) {
            replayReady = true;
            replayCaps = fluxHostCaps;
        }
    } else {
        memset(&fluxCursorCallbacks, 0, sizeof(fluxCursorCallbacks));
    }
    if (replayReady) {
        callbacks->onProtoReady(replayCaps);
    }
}

int LiSendFluxCursorMode(bool localCursorEnabled) {
    flux_cursor_mode_t msg;
    if (!IS_SUNSHINE() || peer == NULL || client == NULL) {
        return -1;
    }
    memset(&msg, 0, sizeof(msg));
    msg.local_cursor_enabled = localCursorEnabled ? 1u : 0u;
    return sendMessageEnet(
        FLUX_PTYPE_CURSOR_MODE,
        (short)sizeof(msg),
        &msg,
        FLUX_CH_CTRL,
        ENET_PACKET_FLAG_RELIABLE,
        false
    ) ? 0 : -1;
}

void LiSetFluxWindowHandle(void* nativeHwnd) {
    flux_telemetry_set_window(nativeHwnd);
}

static bool sendMessageAndDiscardReply(""",
        "ControlStream.c implement FluxLink cursor API after sendMessageEnet",
    )


def patch_fluxlink_b2_player_sources(root: Path) -> None:
    src_dir = SCRIPT_DIR / "src"
    dst_dir = root / "app/streaming/input"
    for name in [
        "fluxlink_cursor_client.h",
        "fluxlink_cursor_client.cpp",
    ]:
        shutil.copy2(src_dir / name, dst_dir / name)

    app_pro = root / "app/app.pro"
    replace_exact(
        app_pro,
        "    streaming/input/mouse.cpp \\",
        "    streaming/input/fluxlink_cursor_client.cpp \\\n    streaming/input/mouse.cpp \\",
        "app.pro add fluxlink_cursor_client.cpp",
    )
    replace_exact(
        app_pro,
        "    streaming/input/input.h \\",
        "    streaming/input/fluxlink_cursor_client.h \\\n    streaming/input/input.h \\",
        "app.pro add fluxlink_cursor_client.h",
    )


def patch_fluxlink_b2_input_and_session(root: Path) -> None:
    input_h = root / "app/streaming/input/input.h"
    replace_exact(
        input_h,
        "    void updatePointerRegionLock();",
        """    void updatePointerRegionLock();

    void flushPendingAbsoluteMouse();

    void flushPendingAbsoluteMouseIfDue();

    bool hasPendingAbsoluteMouse() const { return m_HasPendingAbsMouse; }

    void syncFluxCursorMode();""",
        "input.h declare FluxLink input coalescing & cursor mode methods",
    )
    replace_exact(
        input_h,
        "    bool m_PointerRegionLockToggledByUser;",
        """    bool m_PointerRegionLockToggledByUser;
    bool m_HasPendingAbsMouse;
    short m_PendingAbsX;
    short m_PendingAbsY;
    short m_PendingAbsW;
    short m_PendingAbsH;
    Uint64 m_LastAbsMouseSendUs;""",
        "input.h add FluxLink input coalescing fields",
    )

    input_cpp = root / "app/streaming/input/input.cpp"
    replace_exact(
        input_cpp,
        '#include "streaming/session.h"',
        '#include "streaming/session.h"\n#include "fluxlink_cursor_client.h"',
        "input.cpp include fluxlink_cursor_client.h",
    )
    replace_exact(
        input_cpp,
        "      m_PointerRegionLockToggledByUser(false),",
        """      m_PointerRegionLockToggledByUser(false),
      m_HasPendingAbsMouse(false),
      m_PendingAbsX(0),
      m_PendingAbsY(0),
      m_PendingAbsW(0),
      m_PendingAbsH(0),
      m_LastAbsMouseSendUs(0),""",
        "input.cpp initialize coalescing fields",
    )
    replace_exact(
        input_cpp,
        """        // If we're in relative mode, try to activate SDL's relative mouse mode
        if (m_AbsoluteMouseMode || SDL_SetRelativeMouseMode(SDL_TRUE) < 0) {
            // Relative mouse mode didn't work or was disabled, so we'll just hide the cursor
            SDL_ShowCursor(m_MouseCursorCapturedVisibilityState);
            m_FakeMouseCaptureActive = true;
        }""",
        """        // If we're in relative mode, try to activate SDL's relative mouse mode
        if (m_AbsoluteMouseMode || SDL_SetRelativeMouseMode(SDL_TRUE) < 0) {
            // Relative mouse mode didn't work or was disabled, so we'll just hide the cursor
            // unless FluxLink local hardware cursor is active for absolute desktop mode.
            if (!FluxLinkCursorClient::instance().isLocalCursorActive()) {
                SDL_ShowCursor(m_MouseCursorCapturedVisibilityState);
            }
            m_FakeMouseCaptureActive = true;
        }""",
        "input.cpp keep local cursor visible when entering absolute capture",
    )
    replace_exact(
        input_cpp,
        """    // Now update the keyboard grab
    updateKeyboardGrabState();
}""",
        """    // Now update the keyboard grab
    updateKeyboardGrabState();

    // Sync FluxLink local hardware cursor mode with host
    syncFluxCursorMode();
}""",
        "input.cpp sync FluxLink cursor mode on capture change",
    )

    mouse_cpp = root / "app/streaming/input/mouse.cpp"
    replace_exact(
        mouse_cpp,
        '#include "streaming/streamutils.h"',
        """#include "streaming/streamutils.h"
#include "fluxlink_cursor_client.h"

namespace {
static Uint64 fluxNowUs() {
    static const Uint64 freq = SDL_GetPerformanceFrequency();
    return freq > 0 ? (SDL_GetPerformanceCounter() * 1000000ULL) / freq : 0ULL;
}
}

void SdlInputHandler::flushPendingAbsoluteMouse() {
    if (!m_HasPendingAbsMouse) {
        return;
    }
    LiSendMousePositionEvent(m_PendingAbsX, m_PendingAbsY, m_PendingAbsW, m_PendingAbsH);
    m_LastAbsMouseSendUs = fluxNowUs();
    m_HasPendingAbsMouse = false;
}

void SdlInputHandler::flushPendingAbsoluteMouseIfDue() {
    if (!m_HasPendingAbsMouse) {
        return;
    }
    if (fluxNowUs() - m_LastAbsMouseSendUs >= 5000ULL) {
        flushPendingAbsoluteMouse();
    }
}

void SdlInputHandler::syncFluxCursorMode() {
    FluxLinkCursorClient::instance().syncMode(
        m_AbsoluteMouseMode,
        isCaptureActive(),
        SDL_GetRelativeMouseMode() == SDL_TRUE,
        m_MouseWasInVideoRegion
    );
}""",
        "mouse.cpp add coalescing flush and cursor mode sync helpers",
    )
    replace_exact(
        mouse_cpp,
        """void SdlInputHandler::notifyMouseLeave()
{""",
        """void SdlInputHandler::notifyMouseLeave()
{
    flushPendingAbsoluteMouse();
    m_MouseWasInVideoRegion = false;
    FluxLinkCursorClient::instance().syncMode(
        m_AbsoluteMouseMode,
        isCaptureActive(),
        SDL_GetRelativeMouseMode() == SDL_TRUE,
        false
    );""",
        "mouse.cpp flush pending move and restore cursor on mouse leave",
    )
    replace_exact(
        mouse_cpp,
        """    LiSendMouseButtonEvent(event->state == SDL_PRESSED ?""",
        """    // Mandatory pre-click flush so clicks always land at the exact latest local cursor coordinate
    flushPendingAbsoluteMouse();

    LiSendMouseButtonEvent(event->state == SDL_PRESSED ?""",
        "mouse.cpp mandatory pre-click flush",
    )
    replace_exact(
        mouse_cpp,
        """        if (mouseInVideoRegion || m_MouseWasInVideoRegion || m_PendingMouseButtonsAllUpOnVideoRegionLeave) {
            LiSendMousePositionEvent((short)x, (short)y, dst.w, dst.h);
        }

        // Adjust the cursor visibility if applicable
        if (mouseInVideoRegion ^ m_MouseWasInVideoRegion) {
            SDL_ShowCursor((mouseInVideoRegion && m_MouseCursorCapturedVisibilityState == SDL_DISABLE) ? SDL_DISABLE : SDL_ENABLE);
            if (!mouseInVideoRegion && buttonState != 0) {
                // If we still have a button pressed on leave, wait for that to come up
                // before we stop sending mouse position events.
                m_PendingMouseButtonsAllUpOnVideoRegionLeave = true;
            }
        }

        m_MouseWasInVideoRegion = mouseInVideoRegion;""",
        """        const bool fluxWarpEcho = FluxLinkCursorClient::instance().consumeWarpEcho(x, y);
        if (!fluxWarpEcho && (mouseInVideoRegion || m_MouseWasInVideoRegion || m_PendingMouseButtonsAllUpOnVideoRegionLeave)) {
            const Uint64 nowUs = fluxNowUs();
            if (!mouseInVideoRegion || m_LastAbsMouseSendUs == 0 || (nowUs - m_LastAbsMouseSendUs) >= 5000ULL) {
                LiSendMousePositionEvent((short)x, (short)y, dst.w, dst.h);
                m_LastAbsMouseSendUs = nowUs;
                m_HasPendingAbsMouse = false;
            } else {
                m_PendingAbsX = (short)x;
                m_PendingAbsY = (short)y;
                m_PendingAbsW = (short)dst.w;
                m_PendingAbsH = (short)dst.h;
                m_HasPendingAbsMouse = true;
            }
        }

        // Adjust the cursor visibility if applicable
        const bool regionChanged = (mouseInVideoRegion ^ m_MouseWasInVideoRegion) != 0;
        if (regionChanged) {
            if (!FluxLinkCursorClient::instance().isLocalCursorActive()) {
                SDL_ShowCursor((mouseInVideoRegion && m_MouseCursorCapturedVisibilityState == SDL_DISABLE) ? SDL_DISABLE : SDL_ENABLE);
            }
            if (!mouseInVideoRegion && buttonState != 0) {
                // If we still have a button pressed on leave, wait for that to come up
                // before we stop sending mouse position events.
                m_PendingMouseButtonsAllUpOnVideoRegionLeave = true;
            }
        }

        m_MouseWasInVideoRegion = mouseInVideoRegion;
        if (regionChanged) {
            syncFluxCursorMode();
        }""",
        "mouse.cpp 5ms coalescing, warp echo guard, and local cursor region sync",
    )
    replace_exact(
        mouse_cpp,
        """#if SDL_VERSION_ATLEAST(2, 0, 18)
    if (event->preciseY != 0.0f) {""",
        """    // Mandatory pre-wheel flush so scroll events hit the exact latest local cursor coordinate
    flushPendingAbsoluteMouse();

#if SDL_VERSION_ATLEAST(2, 0, 18)
    if (event->preciseY != 0.0f) {""",
        "mouse.cpp mandatory pre-wheel flush",
    )

    session_cpp = root / "app/streaming/session.cpp"
    replace_exact(
        session_cpp,
        '#include "streaming/streamutils.h"',
        '#include "streaming/streamutils.h"\n#include "input/fluxlink_cursor_client.h"',
        "session.cpp include fluxlink_cursor_client.h",
    )
    replace_exact(
        session_cpp,
        """    m_InputHandler->setWindow(m_Window);""",
        """    m_InputHandler->setWindow(m_Window);
    FluxLinkCursorClient::instance().attachWindow(m_Window, m_StreamConfig.width, m_StreamConfig.height);
    m_InputHandler->syncFluxCursorMode();""",
        "session.cpp attach FluxLinkCursorClient to window",
    )
    replace_exact(
        session_cpp,
        """        if (!SDL_WaitEventTimeout(&event, 1000)) {
            presence.runCallbacks();
            continue;
        }""",
        """        if (!SDL_WaitEventTimeout(&event, m_InputHandler->hasPendingAbsoluteMouse() ? 4 : 1000)) {
            m_InputHandler->flushPendingAbsoluteMouseIfDue();
            presence.runCallbacks();
            continue;
        }
        m_InputHandler->flushPendingAbsoluteMouseIfDue();""",
        "session.cpp flush coalesced absolute mouse moves on short timeout",
    )
    replace_exact(
        session_cpp,
        """            case SDL_CODE_GAMECONTROLLER_SET_ADAPTIVE_TRIGGERS:
                m_InputHandler->setAdaptiveTriggers((uint16_t)(uintptr_t)event.user.data1,
                                                    (DualSenseOutputReport *)event.user.data2);
                break;""",
        """            case SDL_CODE_GAMECONTROLLER_SET_ADAPTIVE_TRIGGERS:
                m_InputHandler->setAdaptiveTriggers((uint16_t)(uintptr_t)event.user.data1,
                                                    (DualSenseOutputReport *)event.user.data2);
                break;
            case SDL_CODE_FLUXLINK_CURSOR:
                FluxLinkCursorClient::instance().processPendingEvents();
                m_InputHandler->syncFluxCursorMode();
                break;""",
        "session.cpp handle SDL_CODE_FLUXLINK_CURSOR on SDL main thread",
    )
    replace_exact(
        session_cpp,
        """                if (event.window.event == SDL_WINDOWEVENT_SIZE_CHANGED) {
                    windowChangeInfo.stateChangeFlags |= WINDOW_STATE_CHANGE_SIZE;

                    windowChangeInfo.width = event.window.data1;
                    windowChangeInfo.height = event.window.data2;
                }""",
        """                if (event.window.event == SDL_WINDOWEVENT_SIZE_CHANGED) {
                    windowChangeInfo.stateChangeFlags |= WINDOW_STATE_CHANGE_SIZE;

                    windowChangeInfo.width = event.window.data1;
                    windowChangeInfo.height = event.window.data2;
                    FluxLinkCursorClient::instance().onWindowGeometryChanged();
                }""",
        "session.cpp update cursor scale on window size change",
    )
    replace_exact(
        session_cpp,
        """                if (newDisplayIndex != currentDisplayIndex) {
                    windowChangeInfo.stateChangeFlags |= WINDOW_STATE_CHANGE_DISPLAY;

                    windowChangeInfo.displayIndex = newDisplayIndex;""",
        """                if (newDisplayIndex != currentDisplayIndex) {
                    windowChangeInfo.stateChangeFlags |= WINDOW_STATE_CHANGE_DISPLAY;

                    windowChangeInfo.displayIndex = newDisplayIndex;
                    FluxLinkCursorClient::instance().onWindowGeometryChanged();""",
        "session.cpp update cursor scale on display change",
    )
    replace_exact(
        session_cpp,
        """    // Uncapture the mouse and hide the window immediately,
    // so we can return to the Qt GUI ASAP.
    m_InputHandler->setCaptureActive(false);""",
        """    // Restore default cursor and detach Win32 WM_SETCURSOR subclass before cleanup.
    FluxLinkCursorClient::instance().detachWindow();
    LiSetFluxWindowHandle(nullptr);

    // Uncapture the mouse and hide the window immediately,
    // so we can return to the Qt GUI ASAP.
    m_InputHandler->setCaptureActive(false);""",
        "session.cpp detach FluxLinkCursorClient on cleanup",
    )


def patch_fluxlink_zoom(root: Path) -> None:
    src_dir = SCRIPT_DIR / "src"
    dst_dir = root / "app/streaming/input"
    for name in [
        "fluxlink_zoom_client.h",
        "fluxlink_zoom_client.cpp",
    ]:
        shutil.copy2(src_dir / name, dst_dir / name)

    app_pro = root / "app/app.pro"
    replace_exact(
        app_pro,
        "    streaming/input/fluxlink_cursor_client.cpp \\",
        "    streaming/input/fluxlink_cursor_client.cpp \\\n    streaming/input/fluxlink_zoom_client.cpp \\",
        "app.pro add fluxlink_zoom_client.cpp",
    )
    replace_exact(
        app_pro,
        "    streaming/input/fluxlink_cursor_client.h \\",
        "    streaming/input/fluxlink_cursor_client.h \\\n    streaming/input/fluxlink_zoom_client.h \\",
        "app.pro add fluxlink_zoom_client.h",
    )

    # 1. session.cpp: include, reset on attach/detach, 8ms wait while zoomed, handle SDL_CODE_FLUXLINK_ZOOM
    session_cpp = root / "app/streaming/session.cpp"
    replace_exact(
        session_cpp,
        '#include "input/fluxlink_cursor_client.h"',
        '#include "input/fluxlink_cursor_client.h"\n#include "input/fluxlink_zoom_client.h"',
        "session.cpp include fluxlink_zoom_client.h",
    )
    replace_exact(
        session_cpp,
        """    FluxLinkCursorClient::instance().attachWindow(m_Window, m_StreamConfig.width, m_StreamConfig.height);
    m_InputHandler->syncFluxCursorMode();""",
        """    FluxLinkZoomClient::instance().reset(true);
    FluxLinkCursorClient::instance().attachWindow(m_Window, m_StreamConfig.width, m_StreamConfig.height);
    m_InputHandler->syncFluxCursorMode();""",
        "session.cpp reset zoom on attach",
    )
    replace_exact(
        session_cpp,
        """        if (!SDL_WaitEventTimeout(&event, m_InputHandler->hasPendingAbsoluteMouse() ? 4 : 1000)) {
            m_InputHandler->flushPendingAbsoluteMouseIfDue();
            presence.runCallbacks();
            continue;
        }
        m_InputHandler->flushPendingAbsoluteMouseIfDue();""",
        """        int fluxWaitMs = 1000;
        if (m_InputHandler->hasPendingAbsoluteMouse()) {
            fluxWaitMs = 4;
        } else if (FluxLinkZoomClient::instance().isZoomed() || FluxLinkZoomClient::instance().hasActiveWork()) {
            fluxWaitMs = 8;
        }
        if (!SDL_WaitEventTimeout(&event, fluxWaitMs)) {
            m_InputHandler->flushPendingAbsoluteMouseIfDue();
            if (FluxLinkZoomClient::instance().isZoomed() || FluxLinkZoomClient::instance().hasActiveWork()) {
                FluxLinkCursorClient::instance().onWindowGeometryChanged();
            }
            m_InputHandler->refreshZoomPointerIfNeeded();
            presence.runCallbacks();
            continue;
        }
        m_InputHandler->flushPendingAbsoluteMouseIfDue();
        if (FluxLinkZoomClient::instance().isZoomed() || FluxLinkZoomClient::instance().hasActiveWork()) {
            FluxLinkCursorClient::instance().onWindowGeometryChanged();
        }
        m_InputHandler->refreshZoomPointerIfNeeded();""",
        "session.cpp 8ms wait and zoom pointer refresh",
    )
    replace_exact(
        session_cpp,
        """            case SDL_CODE_FLUXLINK_CURSOR:
                FluxLinkCursorClient::instance().processPendingEvents();
                m_InputHandler->syncFluxCursorMode();
                break;""",
        """            case SDL_CODE_FLUXLINK_CURSOR:
                FluxLinkCursorClient::instance().processPendingEvents();
                m_InputHandler->syncFluxCursorMode();
                break;
            case SDL_CODE_FLUXLINK_ZOOM:
                FluxLinkCursorClient::instance().onWindowGeometryChanged();
                m_InputHandler->refreshZoomPointerIfNeeded();
                break;""",
        "session.cpp handle SDL_CODE_FLUXLINK_ZOOM",
    )
    replace_exact(
        session_cpp,
        """    // Restore default cursor and detach Win32 WM_SETCURSOR subclass before cleanup.
    FluxLinkCursorClient::instance().detachWindow();""",
        """    // Reset viewport zoom and detach Win32 WM_SETCURSOR subclass before cleanup.
    FluxLinkZoomClient::instance().reset(true);
    FluxLinkCursorClient::instance().detachWindow();""",
        "session.cpp reset zoom on cleanup",
    )

    # 2. d3d11va.h / d3d11va.cpp: dynamic VB + UV crop driven by FluxLinkZoomClient
    d3d_h = root / "app/streaming/video/ffmpeg-renderers/d3d11va.h"
    replace_exact(
        d3d_h,
        "    AVColorTransferCharacteristic m_LastColorTrc;",
        "    AVColorTransferCharacteristic m_LastColorTrc;\n    uint64_t m_LastZoomRevision;",
        "d3d11va.h add m_LastZoomRevision",
    )

    d3d_cpp = root / "app/streaming/video/ffmpeg-renderers/d3d11va.cpp"
    replace_exact(
        d3d_cpp,
        '#include "streaming/session.h"',
        '#include "streaming/session.h"\n#include "streaming/input/fluxlink_zoom_client.h"',
        "d3d11va.cpp include fluxlink_zoom_client.h",
    )
    replace_exact(
        d3d_cpp,
        "      m_LastColorTrc(AVCOL_TRC_UNSPECIFIED),",
        "      m_LastColorTrc(AVCOL_TRC_UNSPECIFIED),\n      m_LastZoomRevision(0),",
        "d3d11va.cpp init m_LastZoomRevision",
    )
    replace_exact(
        d3d_cpp,
        """void D3D11VARenderer::bindVideoVertexBuffer(bool frameChanged, AVFrame* frame)
{
    if (frameChanged || !m_VideoVertexBuffer) {
        // Scale video to the window size while preserving aspect ratio
        SDL_Rect src, dst;
        src.x = src.y = 0;
        src.w = frame->width;
        src.h = frame->height;
        dst.x = dst.y = 0;
        dst.w = m_DisplayWidth;
        dst.h = m_DisplayHeight;
        StreamUtils::scaleSourceToDestinationSurface(&src, &dst);

        // Convert screen space to normalized device coordinates
        SDL_FRect renderRect;
        StreamUtils::screenSpaceToNormalizedDeviceCoords(&dst, &renderRect, m_DisplayWidth, m_DisplayHeight);

        // Don't sample from the alignment padding area
        auto framesContext = (AVHWFramesContext*)frame->hw_frames_ctx->data;
        float uMax = (float)frame->width / framesContext->width;
        float vMax = (float)frame->height / framesContext->height;

        VERTEX verts[] =
        {
            {renderRect.x, renderRect.y, 0, vMax},
            {renderRect.x, renderRect.y+renderRect.h, 0, 0},
            {renderRect.x+renderRect.w, renderRect.y, uMax, vMax},
            {renderRect.x+renderRect.w, renderRect.y+renderRect.h, uMax, 0},
        };

        D3D11_BUFFER_DESC vbDesc = {};
        vbDesc.ByteWidth = sizeof(verts);
        vbDesc.Usage = D3D11_USAGE_IMMUTABLE;
        vbDesc.BindFlags = D3D11_BIND_VERTEX_BUFFER;
        vbDesc.CPUAccessFlags = 0;
        vbDesc.MiscFlags = 0;
        vbDesc.StructureByteStride = sizeof(VERTEX);

        D3D11_SUBRESOURCE_DATA vbData = {};
        vbData.pSysMem = verts;

        HRESULT hr = m_RenderDevice->CreateBuffer(&vbDesc, &vbData, &m_VideoVertexBuffer);
        if (FAILED(hr)) {
            SDL_LogError(SDL_LOG_CATEGORY_APPLICATION,
                         "ID3D11Device::CreateBuffer() failed: %x",
                         hr);
            return;
        }
    }""",
        """void D3D11VARenderer::bindVideoVertexBuffer(bool frameChanged, AVFrame* frame)
{
    const uint64_t zoomRev = FluxLinkZoomClient::instance().revision();
    if (frameChanged || !m_VideoVertexBuffer || zoomRev != m_LastZoomRevision) {
        // Scale video to the window size while preserving aspect ratio
        SDL_Rect src, dst;
        src.x = src.y = 0;
        src.w = frame->width;
        src.h = frame->height;
        dst.x = dst.y = 0;
        dst.w = m_DisplayWidth;
        dst.h = m_DisplayHeight;
        StreamUtils::scaleSourceToDestinationSurface(&src, &dst);

        // Convert screen space to normalized device coordinates
        SDL_FRect renderRect;
        StreamUtils::screenSpaceToNormalizedDeviceCoords(&dst, &renderRect, m_DisplayWidth, m_DisplayHeight);

        // Don't sample from the alignment padding area
        auto framesContext = (AVHWFramesContext*)frame->hw_frames_ctx->data;
        float uMax = (float)frame->width / framesContext->width;
        float vMax = (float)frame->height / framesContext->height;

        float zu0 = 0.0f, zv0 = 0.0f, zu1 = 1.0f, zv1 = 1.0f;
        FluxLinkZoomClient::instance().getUvRect(zu0, zv0, zu1, zv1);
        float u0 = zu0 * uMax;
        float u1 = zu1 * uMax;
        float v0 = zv0 * vMax;
        float v1 = zv1 * vMax;

        VERTEX verts[] =
        {
            {renderRect.x, renderRect.y, u0, v1},
            {renderRect.x, renderRect.y+renderRect.h, u0, v0},
            {renderRect.x+renderRect.w, renderRect.y, u1, v1},
            {renderRect.x+renderRect.w, renderRect.y+renderRect.h, u1, v0},
        };

        if (!m_VideoVertexBuffer) {
            D3D11_BUFFER_DESC vbDesc = {};
            vbDesc.ByteWidth = sizeof(verts);
            vbDesc.Usage = D3D11_USAGE_DYNAMIC;
            vbDesc.BindFlags = D3D11_BIND_VERTEX_BUFFER;
            vbDesc.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
            vbDesc.MiscFlags = 0;
            vbDesc.StructureByteStride = sizeof(VERTEX);

            D3D11_SUBRESOURCE_DATA vbData = {};
            vbData.pSysMem = verts;

            HRESULT hr = m_RenderDevice->CreateBuffer(&vbDesc, &vbData, &m_VideoVertexBuffer);
            if (FAILED(hr)) {
                SDL_LogError(SDL_LOG_CATEGORY_APPLICATION,
                             "ID3D11Device::CreateBuffer() failed: %x",
                             hr);
                return;
            }
        }
        else {
            D3D11_MAPPED_SUBRESOURCE mapped = {};
            HRESULT hr = m_RenderDeviceContext->Map(
                m_VideoVertexBuffer.Get(), 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped);
            if (SUCCEEDED(hr)) {
                memcpy(mapped.pData, verts, sizeof(verts));
                m_RenderDeviceContext->Unmap(m_VideoVertexBuffer.Get(), 0);
            }
        }
        m_LastZoomRevision = zoomRev;
    }""",
        "d3d11va.cpp dynamic vertex buffer with UV zoom crop",
    )

    # 3. sdlvid.cpp: crop source rect for SDL software/fallback renderer
    sdlvid_cpp = root / "app/streaming/video/ffmpeg-renderers/sdlvid.cpp"
    replace_exact(
        sdlvid_cpp,
        '#include "streaming/streamutils.h"',
        '#include "streaming/streamutils.h"\n#include "streaming/input/fluxlink_zoom_client.h"',
        "sdlvid.cpp include fluxlink_zoom_client.h",
    )
    replace_exact(
        sdlvid_cpp,
        """    // Draw the video content itself
    SDL_RenderCopy(m_Renderer, m_Texture, nullptr, nullptr);""",
        """    // Draw the video content itself (with optional client-side viewport zoom crop)
    SDL_Rect fluxCropSrc;
    FluxLinkZoomClient::instance().getSourceCropRect(frame->width, frame->height, fluxCropSrc);
    SDL_RenderCopy(m_Renderer, m_Texture, &fluxCropSrc, nullptr);""",
        "sdlvid.cpp crop source rect when zoomed",
    )

    # 4. pacer.cpp: register wake callback, 8ms wait while zoomed, redraw last frame when animating
    pacer_cpp = root / "app/streaming/video/ffmpeg-renderers/pacer/pacer.cpp"
    replace_exact(
        pacer_cpp,
        '#include "streaming/streamutils.h"',
        '#include "streaming/streamutils.h"\n#include "streaming/input/fluxlink_zoom_client.h"',
        "pacer.cpp include fluxlink_zoom_client.h",
    )
    replace_exact(
        pacer_cpp,
        """    if (!m_RenderQueue.isEmpty()) {""",
        """    if (!m_RenderQueue.isEmpty()) {""",
        "pacer.cpp sanity anchor",
    ) if False else None
    replace_exact(
        pacer_cpp,
        """    if (!m_RenderQueue.isEmpty()) {
        AVFrame* frame = m_RenderQueue.dequeue();
        m_FrameQueueLock.unlock();

        renderFrame(frame);
    }
    else {
        m_FrameQueueLock.unlock();
    }""",
        """    if (!m_RenderQueue.isEmpty()) {
        AVFrame* frame = m_RenderQueue.dequeue();
        m_FrameQueueLock.unlock();

        renderFrame(frame);
    }
    else {
        AVFrame* deferred = m_DeferredFreeFrame;
        m_FrameQueueLock.unlock();
        if (deferred != nullptr && FluxLinkZoomClient::instance().tickAndNeedsRedraw()) {
            m_VsyncRenderer->renderFrame(deferred);
        }
    }""",
        "pacer.cpp redraw deferred frame on main thread when zooming",
    )
    replace_exact(
        pacer_cpp,
        """    while (!me->m_Stopping) {
        // Wait for the renderer to be ready for the next frame
        me->m_VsyncRenderer->waitToRender();

        // Acquire the frame queue lock to protect the queue and
        // the not empty condition
        me->m_FrameQueueLock.lock();

        // Wait for a frame to be ready to render
        while (!me->m_Stopping && me->m_RenderQueue.isEmpty()) {
            me->m_RenderQueueNotEmpty.wait(&me->m_FrameQueueLock);
        }

        if (me->m_Stopping) {
            // Exit this thread
            me->m_FrameQueueLock.unlock();
            break;
        }

        AVFrame* frame = me->m_RenderQueue.dequeue();
        me->m_FrameQueueLock.unlock();

        me->renderFrame(frame);
    }""",
        """    FluxLinkZoomClient::instance().setWakeCallback([](void* ctx) {
        Pacer* p = reinterpret_cast<Pacer*>(ctx);
        p->m_FrameQueueLock.lock();
        p->m_RenderQueueNotEmpty.wakeAll();
        p->m_FrameQueueLock.unlock();
    }, me);

    while (!me->m_Stopping) {
        // Wait for the renderer to be ready for the next frame
        me->m_VsyncRenderer->waitToRender();

        // Acquire the frame queue lock to protect the queue and
        // the not empty condition
        me->m_FrameQueueLock.lock();

        // Wait for a frame to be ready to render (or short tick while zoomed/animating)
        bool zoomRedraw = false;
        while (!me->m_Stopping && me->m_RenderQueue.isEmpty()) {
            if (FluxLinkZoomClient::instance().isZoomed() ||
                FluxLinkZoomClient::instance().hasActiveWork()) {
                me->m_RenderQueueNotEmpty.wait(&me->m_FrameQueueLock, 8);
                if (!me->m_Stopping && me->m_RenderQueue.isEmpty() &&
                    me->m_DeferredFreeFrame != nullptr &&
                    FluxLinkZoomClient::instance().tickAndNeedsRedraw()) {
                    zoomRedraw = true;
                    break;
                }
            }
            else {
                me->m_RenderQueueNotEmpty.wait(&me->m_FrameQueueLock);
            }
        }

        if (me->m_Stopping) {
            // Exit this thread
            me->m_FrameQueueLock.unlock();
            break;
        }

        if (zoomRedraw) {
            AVFrame* deferred = me->m_DeferredFreeFrame;
            me->m_FrameQueueLock.unlock();
            me->m_VsyncRenderer->renderFrame(deferred);
            continue;
        }

        AVFrame* frame = me->m_RenderQueue.dequeue();
        me->m_FrameQueueLock.unlock();

        me->renderFrame(frame);
    }

    FluxLinkZoomClient::instance().setWakeCallback(nullptr, nullptr);""",
        "pacer.cpp wake callback and smooth zoom redraw loop",
    )
    replace_exact(
        pacer_cpp,
        """    // Render it
    m_VsyncRenderer->renderFrame(frame);""",
        """    // Advance smooth zoom animation and edge-follow pan on continuous frames
    FluxLinkZoomClient::instance().tickAndNeedsRedraw();

    // Render it
    m_VsyncRenderer->renderFrame(frame);""",
        "pacer.cpp tick zoom before rendering live frames",
    )
    replace_exact(
        pacer_cpp,
        """    m_Stopping = true;""",
        """    FluxLinkZoomClient::instance().setWakeCallback(nullptr, nullptr);
    m_Stopping = true;""",
        "pacer.cpp clear wake callback before teardown",
    )

    # 5. input.h: declare refreshZoomPointerIfNeeded
    input_h = root / "app/streaming/input/input.h"
    replace_exact(
        input_h,
        "    void syncFluxCursorMode();",
        "    void syncFluxCursorMode();\n\n    void refreshZoomPointerIfNeeded();",
        "input.h declare refreshZoomPointerIfNeeded",
    )

    # 6. mouse.cpp: coordinate mapping, edge-follow pointer tracking, Ctrl+Alt+Wheel zoom
    mouse_cpp = root / "app/streaming/input/mouse.cpp"
    replace_exact(
        mouse_cpp,
        '#include "fluxlink_cursor_client.h"',
        '#include "fluxlink_cursor_client.h"\n#include "fluxlink_zoom_client.h"',
        "mouse.cpp include fluxlink_zoom_client.h",
    )
    replace_exact(
        mouse_cpp,
        """void SdlInputHandler::syncFluxCursorMode() {
    FluxLinkCursorClient::instance().syncMode(
        m_AbsoluteMouseMode,
        isCaptureActive(),
        SDL_GetRelativeMouseMode() == SDL_TRUE,
        m_MouseWasInVideoRegion
    );
}""",
        """void SdlInputHandler::syncFluxCursorMode() {
    FluxLinkCursorClient::instance().syncMode(
        m_AbsoluteMouseMode,
        isCaptureActive(),
        SDL_GetRelativeMouseMode() == SDL_TRUE,
        m_MouseWasInVideoRegion
    );
}

void SdlInputHandler::refreshZoomPointerIfNeeded() {
    if (!m_Window || !m_AbsoluteMouseMode || !isCaptureActive() || !m_MouseWasInVideoRegion) {
        return;
    }
    if (!FluxLinkZoomClient::instance().isZoomed() &&
        !FluxLinkZoomClient::instance().hasActiveWork()) {
        return;
    }
    int windowWidth = 0, windowHeight = 0;
    int mx = 0, my = 0;
    SDL_GetWindowSize(m_Window, &windowWidth, &windowHeight);
    SDL_GetMouseState(&mx, &my);
    SDL_Rect src = {0, 0, m_StreamWidth, m_StreamHeight};
    SDL_Rect dst = {0, 0, windowWidth, windowHeight};
    StreamUtils::scaleSourceToDestinationSurface(&src, &dst);
    if (dst.w <= 0 || dst.h <= 0) {
        return;
    }
    const double lx = qBound(0.0, static_cast<double>(mx - dst.x) / dst.w, 1.0);
    const double ly = qBound(0.0, static_cast<double>(my - dst.y) / dst.h, 1.0);
    double rx = lx, ry = ly;
    FluxLinkZoomClient::instance().mapLocalToRemote(lx, ly, rx, ry);
    static uint64_t s_lastZoomRevSent = 0;
    const uint64_t curRev = FluxLinkZoomClient::instance().revision();
    if (curRev != s_lastZoomRevSent) {
        s_lastZoomRevSent = curRev;
        const short mappedX = static_cast<short>(qBound(0, static_cast<int>(std::lround(rx * dst.w)), dst.w));
        const short mappedY = static_cast<short>(qBound(0, static_cast<int>(std::lround(ry * dst.h)), dst.h));
        LiSendMousePositionEvent(mappedX, mappedY, dst.w, dst.h);
    }
}""",
        "mouse.cpp add refreshZoomPointerIfNeeded",
    )
    replace_exact(
        mouse_cpp,
        """    m_MouseWasInVideoRegion = false;
    FluxLinkCursorClient::instance().syncMode(""",
        """    m_MouseWasInVideoRegion = false;
    FluxLinkZoomClient::instance().onPointerMove(0.5, 0.5, false);
    FluxLinkCursorClient::instance().syncMode(""",
        "mouse.cpp stop edge pan on mouse leave",
    )
    replace_exact(
        mouse_cpp,
        """        // Clamp motion to the video region
        x = qMin(qMax(x - dst.x, 0), dst.w);
        y = qMin(qMax(y - dst.y, 0), dst.h);

        // Send the mouse position update if one of the following is true:""",
        """        const Sint32 fluxLocalWinX = x;
        const Sint32 fluxLocalWinY = y;

        // Clamp motion to the video region
        x = qMin(qMax(x - dst.x, 0), dst.w);
        y = qMin(qMax(y - dst.y, 0), dst.h);

        // Track edge-follow panning and map local zoomed coordinate back to full remote desktop
        if (dst.w > 0 && dst.h > 0) {
            const double lx = qBound(0.0, static_cast<double>(x) / dst.w, 1.0);
            const double ly = qBound(0.0, static_cast<double>(y) / dst.h, 1.0);
            FluxLinkZoomClient::instance().onPointerMove(lx, ly, mouseInVideoRegion);
            if (FluxLinkZoomClient::instance().isZoomed()) {
                double rx = lx, ry = ly;
                FluxLinkZoomClient::instance().mapLocalToRemote(lx, ly, rx, ry);
                x = qBound(0, static_cast<int>(std::lround(rx * dst.w)), dst.w);
                y = qBound(0, static_cast<int>(std::lround(ry * dst.h)), dst.h);
            }
        }

        // Send the mouse position update if one of the following is true:""",
        "mouse.cpp map zoomed pointer coordinates and update edge pan",
    )
    replace_exact(
        mouse_cpp,
        "const bool fluxWarpEcho = FluxLinkCursorClient::instance().consumeWarpEcho(x, y);",
        "const bool fluxWarpEcho = FluxLinkCursorClient::instance().consumeWarpEcho(fluxLocalWinX, fluxLocalWinY);",
        "mouse.cpp use local window coords for warp echo suppression",
    )
    replace_exact(
        mouse_cpp,
        """    if (m_AbsoluteMouseMode) {
        int mouseX, mouseY;
        SDL_GetMouseState(&mouseX, &mouseY);
        if (!isMouseInVideoRegion(mouseX, mouseY)) {
            // Ignore scroll events outside the video region
            return;
        }
    }""",
        """    if (m_AbsoluteMouseMode) {
        int mouseX, mouseY;
        SDL_GetMouseState(&mouseX, &mouseY);
        if (!isMouseInVideoRegion(mouseX, mouseY)) {
            // Ignore scroll events outside the video region
            return;
        }
        const SDL_Keymod mods = SDL_GetModState();
        if ((mods & KMOD_CTRL) && (mods & KMOD_ALT) && !(mods & KMOD_SHIFT)) {
            float deltaSteps = 0.0f;
#if SDL_VERSION_ATLEAST(2, 0, 18)
            deltaSteps = event->preciseY;
#else
            deltaSteps = static_cast<float>(event->y);
#endif
            if (deltaSteps != 0.0f) {
                int windowWidth = 0, windowHeight = 0;
                SDL_GetWindowSize(m_Window, &windowWidth, &windowHeight);
                SDL_Rect src = {0, 0, m_StreamWidth, m_StreamHeight};
                SDL_Rect dst = {0, 0, windowWidth, windowHeight};
                StreamUtils::scaleSourceToDestinationSurface(&src, &dst);
                const double lx = dst.w > 0 ? qBound(0.0, static_cast<double>(mouseX - dst.x) / dst.w, 1.0) : 0.5;
                const double ly = dst.h > 0 ? qBound(0.0, static_cast<double>(mouseY - dst.y) / dst.h, 1.0) : 0.5;
                FluxLinkZoomClient::instance().zoomWheel(deltaSteps, lx, ly);
                return;
            }
        }
    }""",
        "mouse.cpp Ctrl+Alt+Wheel viewport zoom",
    )

    # 7. keyboard.cpp: Ctrl+Alt+= / - / 0 / Arrows (without Shift), swallow matching key-up
    kb_cpp = root / "app/streaming/input/keyboard.cpp"
    replace_exact(
        kb_cpp,
        '#include "SDL_compat.h"',
        '#include "SDL_compat.h"\n#include "fluxlink_zoom_client.h"\n#include <QSet>',
        "keyboard.cpp include fluxlink_zoom_client.h",
    )
    replace_exact(
        kb_cpp,
        """    if (event->repeat) {
        // Ignore repeat key down events
        SDL_assert(event->state == SDL_PRESSED);
        return;
    }""",
        """    static QSet<int> s_swallowedZoomScancodes;
    if (event->state == SDL_RELEASED && s_swallowedZoomScancodes.remove(event->keysym.scancode)) {
        return;
    }

    // FluxLink viewport zoom shortcuts: Ctrl+Alt+= / - / 0 / Arrows (without Shift)
    // Placed before repeat filter so holding Arrows or +/- pans/zooms continuously.
    if (event->state == SDL_PRESSED &&
            (event->keysym.mod & KMOD_CTRL) &&
            (event->keysym.mod & KMOD_ALT) &&
            !(event->keysym.mod & KMOD_SHIFT)) {
        bool isZoomReset = false;
        bool handledZoom = true;
        switch (event->keysym.scancode) {
        case SDL_SCANCODE_EQUALS:
        case SDL_SCANCODE_KP_PLUS:
            FluxLinkZoomClient::instance().stepZoom(+1);
            break;
        case SDL_SCANCODE_MINUS:
        case SDL_SCANCODE_KP_MINUS:
            FluxLinkZoomClient::instance().stepZoom(-1);
            break;
        case SDL_SCANCODE_0:
        case SDL_SCANCODE_KP_0:
            isZoomReset = true;
            if (!event->repeat) {
                FluxLinkZoomClient::instance().reset(false);
            }
            break;
        case SDL_SCANCODE_LEFT:
            FluxLinkZoomClient::instance().panByVisibleFraction(-0.08, 0.0);
            break;
        case SDL_SCANCODE_RIGHT:
            FluxLinkZoomClient::instance().panByVisibleFraction(0.08, 0.0);
            break;
        case SDL_SCANCODE_UP:
            FluxLinkZoomClient::instance().panByVisibleFraction(0.0, -0.08);
            break;
        case SDL_SCANCODE_DOWN:
            FluxLinkZoomClient::instance().panByVisibleFraction(0.0, 0.08);
            break;
        default:
            handledZoom = false;
            break;
        }
        if (handledZoom) {
            if (!isZoomReset || !event->repeat) {
                s_swallowedZoomScancodes.insert(event->keysym.scancode);
            }
            return;
        }
    }

    if (event->repeat) {
        // Ignore repeat key down events
        SDL_assert(event->state == SDL_PRESSED);
        return;
    }""",
        "keyboard.cpp handle Ctrl+Alt zoom and pan shortcuts",
    )


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: apply-patch.py <moonlight-qt-source-root>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        print(f"Source root not found: {root}", file=sys.stderr)
        return 2

    steps = [
        patch_app_pro,
        patch_main_cpp,
        patch_main_qml,
        patch_cli_pair_qml,
        patch_cli_quit_qml,
        patch_cli_start_stream_qml,
        patch_stream_segue_qml,
        patch_session_cpp,
        patch_fluxlink_b1_sources,
        patch_fluxlink_b1_rtp_queue,
        patch_fluxlink_b1_control_stream,
        patch_fluxlink_b2_cursor_api,
        patch_fluxlink_b2_player_sources,
        patch_fluxlink_b2_input_and_session,
        patch_fluxlink_zoom,
    ]
    for step in steps:
        step(root)
        print(f"OK: {step.__name__}")
    print("All FluxLink Player patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

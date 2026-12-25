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
    ]
    for step in steps:
        step(root)
        print(f"OK: {step.__name__}")
    print("All FluxLink Player patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

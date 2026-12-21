#!/usr/bin/env python3
"""Apply FluxLink white-label and hidden-start patches to moonlight-qt v6.2.0."""

from pathlib import Path
import sys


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
        }
    }
#endif
    m_InputHandler->setWindow(m_Window);""",
        "session.cpp FluxLinkStreamWindow property",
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
    ]
    for step in steps:
        step(root)
        print(f"OK: {step.__name__}")
    print("All FluxLink Player patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

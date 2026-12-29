#!/usr/bin/env python3
"""Apply FluxLink white-label, trayless, web-UI-disabled patches to Apollo v0.4.6."""

import os
import shutil
import subprocess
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


def patch_constants_cmake(root: Path) -> None:
    replace_exact(
        root / "cmake/prep/constants.cmake",
        "set(SUNSHINE_TRAY 1)",
        """if(SUNSHINE_ENABLE_TRAY)
    set(SUNSHINE_TRAY 1)
else()
    set(SUNSHINE_TRAY 0)
endif()""",
        "constants.cmake SUNSHINE_TRAY",
    )


def patch_cmakelists(root: Path) -> None:
    replace_exact(
        root / "CMakeLists.txt",
        """project(Apollo VERSION 0.0.0
        DESCRIPTION "Self-hosted game stream host for Artemis"
        HOMEPAGE_URL "https://github.com/ClassicOldSong/Apollo")""",
        """project(FluxLinkHost VERSION 0.0.0
        DESCRIPTION "FluxLink remote desktop host service"
        HOMEPAGE_URL "https://github.com/Komorebi-l/FluxLink")""",
        "CMakeLists.txt project()",
    )


def patch_options_cmake(root: Path) -> None:
    path = root / "cmake/prep/options.cmake"
    replace_exact(
        path,
        'set(SUNSHINE_PUBLISHER_NAME "SudoMaker"',
        'set(SUNSHINE_PUBLISHER_NAME "FluxLink"',
        "options.cmake publisher name",
    )
    replace_exact(
        path,
        'set(SUNSHINE_PUBLISHER_WEBSITE "https://www.sudomaker.com"',
        'set(SUNSHINE_PUBLISHER_WEBSITE "https://github.com/Komorebi-l/FluxLink"',
        "options.cmake publisher website",
    )
    replace_exact(
        path,
        'set(SUNSHINE_PUBLISHER_ISSUE_URL "https://github.com/ClassicOldSong/Apollo/issues"',
        'set(SUNSHINE_PUBLISHER_ISSUE_URL "https://github.com/Komorebi-l/FluxLink/issues"',
        "options.cmake publisher issue url",
    )
    replace_exact(
        path,
        'option(SUNSHINE_ENABLE_TRAY "Enable system tray icon. This option will be ignored on macOS." ON)',
        'option(SUNSHINE_ENABLE_TRAY "Enable system tray icon. This option will be ignored on macOS." ON)\noption(SUNSHINE_BUILD_WEB_UI "Build Web UI assets with npm" OFF)',
        "options.cmake SUNSHINE_BUILD_WEB_UI",
    )


def patch_targets_common_cmake(root: Path) -> None:
    path = root / "cmake/targets/common.cmake"
    replace_exact(
        path,
        "add_executable(sunshine ${SUNSHINE_TARGET_FILES})",
        'add_executable(sunshine ${SUNSHINE_TARGET_FILES})\nset_target_properties(sunshine PROPERTIES OUTPUT_NAME "fluxlink-host")',
        "targets/common.cmake OUTPUT_NAME",
    )
    old_webui = """#WebUI build
find_program(NPM npm REQUIRED)

if (NPM_OFFLINE)
    set(NPM_INSTALL_FLAGS "--offline")
else()
    set(NPM_INSTALL_FLAGS "")
endif()

add_custom_target(web-ui ALL
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        COMMENT "Installing NPM Dependencies and Building the Web UI"
        COMMAND "$<$<BOOL:${WIN32}>:cmd;/C>" "${NPM}" install ${NPM_INSTALL_FLAGS}
        COMMAND "${CMAKE_COMMAND}" -E env "SUNSHINE_BUILD_HOMEBREW=${NPM_BUILD_HOMEBREW}" "SUNSHINE_SOURCE_ASSETS_DIR=${NPM_SOURCE_ASSETS_DIR}" "SUNSHINE_ASSETS_DIR=${NPM_ASSETS_DIR}" "$<$<BOOL:${WIN32}>:cmd;/C>" "${NPM}" run build  # cmake-lint: disable=C0301
        COMMAND_EXPAND_LISTS
        VERBATIM)"""
    new_webui = "if(SUNSHINE_BUILD_WEB_UI)\n" + "\n".join(
        f"    {line}" if line else "" for line in old_webui.splitlines()
    ) + "\nendif()"
    replace_exact(path, old_webui, new_webui, "targets/common.cmake web-ui guard")


def patch_tools_cmake(root: Path) -> None:
    replace_exact(
        root / "tools/CMakeLists.txt",
        "add_executable(sunshinesvc sunshinesvc.cpp)",
        'add_executable(sunshinesvc sunshinesvc.cpp)\nset_target_properties(sunshinesvc PROPERTIES OUTPUT_NAME "fluxlink-hostsvc")',
        "tools/CMakeLists.txt OUTPUT_NAME",
    )


def patch_system_tray(root: Path) -> None:
    path = root / "src/system_tray.cpp"
    replace_exact(
        path,
        """  #ifdef BOOST_PROCESS_VERSION
    #undef BOOST_PROCESS_VERSION 1
  #endif

#endif""",
        """  #ifdef BOOST_PROCESS_VERSION
    #undef BOOST_PROCESS_VERSION 1
  #endif

#else
  #include <string>
  #include "system_tray.h"

namespace system_tray {
  void tray_open_ui_cb(struct tray_menu *item) {
    (void) item;
  }

  void tray_force_stop_cb(struct tray_menu *item) {
    (void) item;
  }

  void tray_reset_display_device_config_cb(struct tray_menu *item) {
    (void) item;
  }

  void tray_restart_cb(struct tray_menu *item) {
    (void) item;
  }

  void tray_quit_cb(struct tray_menu *item) {
    (void) item;
  }

  int system_tray() {
    return 0;
  }

  int run_tray() {
    return 0;
  }

  int end_tray() {
    return 0;
  }

  void update_tray_playing(std::string app_name) {
    (void) app_name;
  }

  void update_tray_pausing(std::string app_name) {
    (void) app_name;
  }

  void update_tray_stopped(std::string app_name) {
    (void) app_name;
  }

  void update_tray_launch_error(std::string app_name, int exit_code) {
    (void) app_name;
    (void) exit_code;
  }

  void update_tray_require_pin() {}

  void update_tray_paired(std::string device_name) {
    (void) device_name;
  }

  void update_tray_client_connected(std::string client_name) {
    (void) client_name;
  }
}  // namespace system_tray

#endif""",
        "system_tray.cpp no-op stubs",
    )


def patch_confighttp(root: Path) -> None:
    path = root / "src/confighttp.cpp"
    replace_exact(
        path,
        """    server.resource["^/$"]["GET"] = getIndexPage;
    server.resource["^/pin/?$"]["GET"] = getPinPage;
    server.resource["^/apps/?$"]["GET"] = getAppsPage;
    server.resource["^/config/?$"]["GET"] = getConfigPage;
    server.resource["^/password/?$"]["GET"] = getPasswordPage;
    server.resource["^/welcome/?$"]["GET"] = getWelcomePage;
    server.resource["^/login/?$"]["GET"] = getLoginPage;
    server.resource["^/troubleshooting/?$"]["GET"] = getTroubleshootingPage;""",
        "    // Web UI HTML routes intentionally disabled in FluxLinkHost (fall through to 404).",
        "confighttp.cpp remove HTML routes",
    )
    replace_exact(
        path,
        """    server.resource["^/images/apollo.ico$"]["GET"] = getFaviconImage;
    server.resource["^/images/logo-apollo-45.png$"]["GET"] = getApolloLogoImage;
    server.resource["^/assets\\\\/.+$"]["GET"] = getNodeModules;""",
        "    // Web UI static asset routes intentionally disabled in FluxLinkHost (fall through to 404).",
        "confighttp.cpp remove static asset routes",
    )


def patch_entry_handler(root: Path) -> None:
    path = root / "src/entry_handler.cpp"
    replace_exact(
        path,
        """void launch_ui() {
  std::string url = "https://localhost:" + std::to_string(net::map_port(confighttp::PORT_HTTPS));
  platf::open_url(url);
}

void launch_ui_with_path(std::string path) {
  std::string url = "https://localhost:" + std::to_string(net::map_port(confighttp::PORT_HTTPS)) + path;
  platf::open_url(url);
}""",
        """void launch_ui() {
  // Disabled in FluxLinkHost: no browser Web UI.
}

void launch_ui_with_path(std::string path) {
  (void) path;
}""",
        "entry_handler.cpp disable launch_ui",
    )
    replace_exact(
        path,
        'service_handle = OpenServiceA(scm_handle, "ApolloService", service_desired_access);',
        'service_handle = OpenServiceA(scm_handle, "FluxLinkHostService", service_desired_access);',
        "entry_handler.cpp service name",
    )


def patch_sunshinesvc(root: Path) -> None:
    path = root / "tools/sunshinesvc.cpp"
    replace_exact(
        path,
        '#define SERVICE_NAME "ApolloService"',
        '#define SERVICE_NAME "FluxLinkHostService"',
        "sunshinesvc.cpp SERVICE_NAME",
    )
    replace_exact(
        path,
        'wcscat_s(log_file_name, L"sunshine.log");',
        'wcscat_s(log_file_name, L"fluxlink-host.log");',
        "sunshinesvc.cpp log file name",
    )
    replace_exact(
        path,
        'CreateProcessAsUserW(console_token, L"Sunshine.exe", NULL,',
        'CreateProcessAsUserW(console_token, L"fluxlink-host.exe", NULL,',
        "sunshinesvc.cpp child binary",
    )


def patch_windows_misc(root: Path) -> None:
    path = root / "src/platform/windows/misc.cpp"
    replace_exact(
        path,
        """  std::filesystem::path appdata() {
    WCHAR sunshine_path[MAX_PATH];
    GetModuleFileNameW(NULL, sunshine_path, _countof(sunshine_path));
    return std::filesystem::path {sunshine_path}.remove_filename() / L"config"sv;
  }""",
        """  std::filesystem::path appdata() {
    WCHAR program_data[MAX_PATH];
    DWORD len = GetEnvironmentVariableW(L"ProgramData", program_data, _countof(program_data));
    if (len > 0 && len < _countof(program_data)) {
      std::filesystem::path dir = std::filesystem::path {program_data} / L"FluxLink"sv / L"host"sv / L"config"sv;
      std::error_code ec;
      std::filesystem::create_directories(dir, ec);
      return dir;
    }
    WCHAR sunshine_path[MAX_PATH];
    GetModuleFileNameW(NULL, sunshine_path, _countof(sunshine_path));
    return std::filesystem::path {sunshine_path}.remove_filename() / L"config"sv;
  }""",
        "misc.cpp appdata()",
    )


def patch_boost_cmake(root: Path) -> None:
    patch_script = root / "cmake/dependencies/patch_boost_cmake.cmake"
    patch_script.write_text(
        """file(GLOB boost_cmakelists "libs/*/CMakeLists.txt")
foreach(f IN LISTS boost_cmakelists)
    file(READ "${f}" content)
    if(content MATCHES "source_group\\\\(")
        string(REGEX REPLACE "source_group\\\\([^\\\\)]*\\\\)" "# patched source_group" content "${content}")
        file(WRITE "${f}" "${content}")
    endif()
endforeach()
""",
        encoding="utf-8",
        newline="\n",
    )
    replace_exact(
        root / "cmake/dependencies/Boost_Sunshine.cmake",
        """    elseif(CMAKE_VERSION VERSION_GREATER_EQUAL "3.24.0")
        FetchContent_Declare(
                Boost
                URL ${BOOST_URL}
                URL_HASH ${BOOST_HASH}
                OVERRIDE_FIND_PACKAGE  # requires CMake 3.24+, but we have a macro to handle it for other versions
        )""",
        """    elseif(CMAKE_VERSION VERSION_GREATER_EQUAL "3.24.0")
        FetchContent_Declare(
                Boost
                URL ${BOOST_URL}
                URL_HASH ${BOOST_HASH}
                PATCH_COMMAND "${CMAKE_COMMAND}" -P "${CMAKE_SOURCE_DIR}/cmake/dependencies/patch_boost_cmake.cmake"
                OVERRIDE_FIND_PACKAGE  # requires CMake 3.24+, but we have a macro to handle it for other versions
        )""",
        "Boost_Sunshine.cmake PATCH_COMMAND",
    )


def patch_crypto_openssl4(root: Path) -> None:
    path = root / "src/crypto.cpp"
    replace_exact(
        path,
        "    return {(const char *) asn1->data, (std::size_t) asn1->length};",
        "    return {(const char *) ASN1_STRING_get0_data(asn1), (std::size_t) ASN1_STRING_length(asn1)};",
        "crypto.cpp OpenSSL 4.0 ASN1_STRING accessors",
    )
    replace_exact(
        path,
        """    auto name = X509_get_subject_name(x509.get());
    X509_NAME_add_entry_by_txt(name, "CN", MBSTRING_ASC, (const std::uint8_t *) cn.data(), cn.size(), -1, 0);

    X509_set_issuer_name(x509.get(), name);""",
        """    X509_NAME *name = X509_NAME_new();
    X509_NAME_add_entry_by_txt(name, "CN", MBSTRING_ASC, (const std::uint8_t *) cn.data(), cn.size(), -1, 0);

    X509_set_subject_name(x509.get(), name);
    X509_set_issuer_name(x509.get(), name);
    X509_NAME_free(name);""",
        "crypto.cpp OpenSSL 4.0 X509_NAME const fix",
    )


def patch_windows_input_mingw(root: Path) -> None:
    replace_exact(
        root / "src/platform/windows/input.cpp",
        """#ifdef __MINGW32__
DECLARE_HANDLE(HSYNTHETICPOINTERDEVICE);""",
        """#ifdef __MINGW32__
#if !defined(__MINGW64_VERSION_MAJOR) || __MINGW64_VERSION_MAJOR < 13
DECLARE_HANDLE(HSYNTHETICPOINTERDEVICE);
#endif""",
        "input.cpp MinGW HSYNTHETICPOINTERDEVICE guard",
    )


def patch_fluxlink_b1_sources(root: Path) -> None:
    src_dir = SCRIPT_DIR / "src"
    for name in [
        "fluxlink_proto.h",
        "fluxlink_pacer.h",
        "fluxlink_pacer.cpp",
        "fluxlink_abr.h",
        "fluxlink_abr.cpp",
        "fluxlink_cursor.h",
        "fluxlink_cursor.cpp",
    ]:
        shutil.copy2(src_dir / name, root / "src" / name)

    replace_exact(
        root / "cmake/compile_definitions/common.cmake",
        '        "${CMAKE_SOURCE_DIR}/src/rswrapper.c"\n        ${PLATFORM_TARGET_FILES})',
        """        "${CMAKE_SOURCE_DIR}/src/rswrapper.c"
        "${CMAKE_SOURCE_DIR}/src/fluxlink_proto.h"
        "${CMAKE_SOURCE_DIR}/src/fluxlink_pacer.h"
        "${CMAKE_SOURCE_DIR}/src/fluxlink_pacer.cpp"
        "${CMAKE_SOURCE_DIR}/src/fluxlink_abr.h"
        "${CMAKE_SOURCE_DIR}/src/fluxlink_abr.cpp"
        "${CMAKE_SOURCE_DIR}/src/fluxlink_cursor.h"
        "${CMAKE_SOURCE_DIR}/src/fluxlink_cursor.cpp"
        ${PLATFORM_TARGET_FILES})""",
        "common.cmake register FluxLink B1+B2 sources",
    )


def patch_fluxlink_b1_nvenc(root: Path) -> None:
    h_path = root / "src/nvenc/nvenc_base.h"
    replace_exact(
        h_path,
        "    bool invalidate_ref_frames(uint64_t first_frame, uint64_t last_frame);",
        """    bool invalidate_ref_frames(uint64_t first_frame, uint64_t last_frame);

    /**
     * @brief Hot-reconfigure NVENC bitrate and VBV size without recreating the stream.
     */
    bool reconfigure_bitrate(uint32_t bitrate_kbps, uint32_t vbv_increase_pct);""",
        "nvenc_base.h declare reconfigure_bitrate",
    )
    replace_exact(
        h_path,
        """    struct {
      uint64_t last_encoded_frame_index = 0;""",
        """    NV_ENC_INITIALIZE_PARAMS active_init_params = {};
    NV_ENC_CONFIG active_enc_config = {};
    uint32_t active_framerate = 60;
    uint32_t active_bitrate_kbps = 0;
    bool has_active_config = false;
    bool supports_custom_vbv_buf_size = false;

    struct {
      uint64_t last_encoded_frame_index = 0;""",
        "nvenc_base.h store active encoder config",
    )

    cpp_path = root / "src/nvenc/nvenc_base.cpp"
    replace_exact(
        cpp_path,
        """    encoder_state = {};
    fail_guard.disable();
    return true;""",
        """    active_init_params = init_params;
    active_enc_config = enc_config;
    active_init_params.encodeConfig = &active_enc_config;
    active_framerate = client_config.framerate;
    active_bitrate_kbps = client_config.bitrate;
    supports_custom_vbv_buf_size = get_encoder_cap(NV_ENC_CAPS_SUPPORT_CUSTOM_VBV_BUF_SIZE) != 0;
    has_active_config = true;

    encoder_state = {};
    fail_guard.disable();
    return true;""",
        "nvenc_base.cpp save active encoder config",
    )
    replace_exact(
        cpp_path,
        """    encoder_state = {};
    encoder_params = {};
  }""",
        """    has_active_config = false;
    supports_custom_vbv_buf_size = false;
    encoder_state = {};
    encoder_params = {};
  }""",
        "nvenc_base.cpp reset active config flags on destroy",
    )
    replace_exact(
        cpp_path,
        """  bool nvenc_base::invalidate_ref_frames(uint64_t first_frame, uint64_t last_frame) {""",
        """  bool nvenc_base::reconfigure_bitrate(uint32_t bitrate_kbps, uint32_t vbv_increase_pct) {
    if (!encoder || !has_active_config || bitrate_kbps == 0) {
      return false;
    }

    NV_ENC_CONFIG next_cfg = active_enc_config;
    const uint32_t bps = bitrate_kbps * 1000u;
    next_cfg.rcParams.averageBitRate = bps;
    next_cfg.rcParams.maxBitRate = bps;
    if (supports_custom_vbv_buf_size && active_framerate > 0) {
      uint32_t vbv = bps / active_framerate;
      if (vbv_increase_pct > 0) {
        vbv += (vbv * vbv_increase_pct) / 100u;
      }
      next_cfg.rcParams.vbvBufferSize = vbv;
    }

    NV_ENC_INITIALIZE_PARAMS next_init = active_init_params;
    next_init.encodeConfig = &next_cfg;

    NV_ENC_RECONFIGURE_PARAMS reconfig = {};
    reconfig.version = min_struct_version(NV_ENC_RECONFIGURE_PARAMS_VER);
    reconfig.reInitEncodeParams = next_init;
    reconfig.resetEncoder = 0;
    reconfig.forceIDR = 0;

    if (nvenc_failed(nvenc->nvEncReconfigureEncoder(encoder, &reconfig))) {
      BOOST_LOG(warning) << "FluxLink ABR: nvEncReconfigureEncoder(" << bitrate_kbps << "kbps) failed: " << last_nvenc_error_string;
      return false;
    }

    active_enc_config = next_cfg;
    active_init_params = next_init;
    active_init_params.encodeConfig = &active_enc_config;
    active_bitrate_kbps = bitrate_kbps;
    return true;
  }

  bool nvenc_base::invalidate_ref_frames(uint64_t first_frame, uint64_t last_frame) {""",
        "nvenc_base.cpp implement reconfigure_bitrate",
    )


def patch_fluxlink_b1_video(root: Path) -> None:
    replace_exact(
        root / "src/video.h",
        "    virtual void invalidate_ref_frames(int64_t first_frame, int64_t last_frame) = 0;",
        """    virtual void invalidate_ref_frames(int64_t first_frame, int64_t last_frame) = 0;

    virtual void reconfigure_bitrate(uint32_t bitrate_kbps, uint32_t vbv_increase_pct) {
      (void) bitrate_kbps;
      (void) vbv_increase_pct;
    }""",
        "video.h add virtual reconfigure_bitrate",
    )

    v_path = root / "src/video.cpp"
    replace_exact(
        v_path,
        '#include "cbs.h"',
        '#include "cbs.h"\n#include "fluxlink_abr.h"',
        "video.cpp include fluxlink_abr.h",
    )
    replace_exact(
        v_path,
        """      if (!device->nvenc->invalidate_ref_frames(first_frame, last_frame)) {
        force_idr = true;
      }
    }""",
        """      if (!device->nvenc->invalidate_ref_frames(first_frame, last_frame)) {
        force_idr = true;
      }
    }

    void reconfigure_bitrate(uint32_t bitrate_kbps, uint32_t vbv_increase_pct) override {
      if (device && device->nvenc) {
        device->nvenc->reconfigure_bitrate(bitrate_kbps, vbv_increase_pct);
      }
    }""",
        "video.cpp override reconfigure_bitrate on nvenc_encode_session_t",
    )
    replace_exact(
        v_path,
        '    BOOST_LOG(info) << "Encoding Frame threshold: "sv << encode_frame_threshold;',
        """    BOOST_LOG(info) << "Encoding Frame threshold: "sv << encode_frame_threshold;
    fluxlink::AbrController::instance().on_session_start(
      static_cast<uint32_t>(std::max<int>(config.bitrate, 1500)),
      static_cast<uint32_t>(std::max<int>(config.framerate, 15))
    );""",
        "video.cpp initialize AbrController on session start",
    )
    replace_exact(
        v_path,
        """          if (time_diff < -frame_variation_threshold) {
            continue;
          }

          if (session->convert(*img)) {""",
        """          if (time_diff < -frame_variation_threshold) {
            continue;
          }

          if (!requested_idr_frame && !fluxlink::AbrController::instance().should_encode_frame(*frame_timestamp)) {
            continue;
          }

          if (session->convert(*img)) {""",
        "video.cpp smooth low-bitrate FPS throttle",
    )
    replace_exact(
        v_path,
        """      if (encode(frame_nr++, *session, packets, channel_data, frame_timestamp)) {""",
        """      {
        uint32_t next_kbps = 0;
        uint32_t next_vbv_pct = 0;
        if (fluxlink::AbrController::instance().consume_encoder_update(next_kbps, next_vbv_pct)) {
          session->reconfigure_bitrate(next_kbps, next_vbv_pct);
        }
      }

      if (encode(frame_nr++, *session, packets, channel_data, frame_timestamp)) {""",
        "video.cpp apply ABR bitrate/VBV hot reconfiguration",
    )

    rtsp_path = root / "src/rtsp.cpp"
    replace_exact(
        rtsp_path,
        '#include "stream.h"',
        '#include "fluxlink_abr.h"\n#include "stream.h"',
        "rtsp.cpp include fluxlink_abr.h",
    )
    replace_exact(
        rtsp_path,
        """      if (config::stream.fec_percentage <= 80) {
        configuredBitrateKbps /= 100.f / (100 - config::stream.fec_percentage);
      }""",
        """      if (fluxlink::AbrController::instance().disabled() && config::stream.fec_percentage <= 80) {
        configuredBitrateKbps /= 100.f / (100 - config::stream.fec_percentage);
      }""",
        "rtsp.cpp skip duplicate static FEC deduction when FluxLink ABR is enabled",
    )


def patch_fluxlink_b1_stream(root: Path) -> None:
    s_path = root / "src/stream.cpp"
    replace_exact(
        s_path,
        '#include "display_device.h"',
        """#include "display_device.h"
#include "fluxlink_abr.h"
#include "fluxlink_cursor.h"
#include "fluxlink_pacer.h"
#include "fluxlink_proto.h\"""",
        "stream.cpp include FluxLink B1+B2 headers",
    )
    replace_exact(
        s_path,
        """    int send(const std::string_view &payload, net::peer_t peer) {
      auto packet = enet_packet_create(payload.data(), payload.size(), ENET_PACKET_FLAG_RELIABLE);
      if (enet_peer_send(peer, 0, packet)) {
        enet_packet_destroy(packet);

        return -1;
      }

      return 0;
    }""",
        """    int send(const std::string_view &payload, net::peer_t peer) {
      return send_channel(payload, peer, 0, ENET_PACKET_FLAG_RELIABLE);
    }

    int send_channel(const std::string_view &payload, net::peer_t peer, uint8_t channel_id, uint32_t flags) {
      auto packet = enet_packet_create(payload.data(), payload.size(), flags);
      if (enet_peer_send(peer, channel_id, packet)) {
        enet_packet_destroy(packet);

        return -1;
      }

      return 0;
    }""",
        "stream.cpp add send_channel helper",
    )
    replace_exact(
        s_path,
        """    server->map(packetTypes[IDX_REQUEST_IDR_FRAME], [&](session_t *session, const std::string_view &payload) {
      BOOST_LOG(debug) << "type [IDX_REQUEST_IDR_FRAME]"sv;

      session->video.idr_events->raise(true);
    });""",
        """    server->map(packetTypes[IDX_REQUEST_IDR_FRAME], [&](session_t *session, const std::string_view &payload) {
      BOOST_LOG(debug) << "type [IDX_REQUEST_IDR_FRAME]"sv;

      if (fluxlink::AbrController::instance().should_allow_idr_request()) {
        session->video.idr_events->raise(true);
      } else {
        BOOST_LOG(debug) << "FluxLink ABR: debounced duplicate IDR request";
      }
    });

    server->map(FLUX_PTYPE_HELLO, [server](session_t *session, const std::string_view &payload) {
      if (payload.size() < sizeof(flux_hello_t)) {
        BOOST_LOG(warning) << "FluxLink: runt FLUX_HELLO (" << payload.size() << "B)";
        return;
      }
      flux_hello_t hello = {};
      std::memcpy(&hello, payload.data(), sizeof(hello));
      if (hello.magic != FLUX_PROTO_MAGIC || hello.proto_ver != FLUX_PROTO_V2) {
        BOOST_LOG(warning) << "FluxLink: FLUX_HELLO version mismatch (magic="
                           << hello.magic << " ver=" << (int) hello.proto_ver << ")";
        fluxlink::AbrController::instance().set_proto_v2_active(false);
        fluxlink::CursorSync::instance().on_hello(false);
      } else {
        BOOST_LOG(info) << "FluxLink: FLUXLINK_PROTO_V2 handshake OK (caps=0x"
                        << std::hex << hello.caps << std::dec << ")";
        fluxlink::AbrController::instance().set_proto_v2_active(true);
        fluxlink::CursorSync::instance().on_hello(true);
      }

      if (!session->control.peer) {
        return;
      }
      control_flux_hello_t reply = {};
      reply.header.type = FLUX_PTYPE_HELLO;
      reply.header.payloadLength = sizeof(flux_hello_t);
      reply.body.magic = FLUX_PROTO_MAGIC;
      reply.body.proto_ver = FLUX_PROTO_V2;
      reply.body.caps = FLUX_CAP_ABR | FLUX_CAP_PACING | FLUX_CAP_TX_TIME |
                        (fluxlink::CursorSync::instance().is_supported() ? FLUX_CAP_LOCAL_CURSOR : 0u);

      std::array<std::uint8_t,
        sizeof(control_encrypted_t) + crypto::cipher::round_to_pkcs7_padded(sizeof(reply)) + crypto::cipher::tag_size>
        encrypted_payload;
      auto wire = encode_control(session, util::view(reply), encrypted_payload);
      if (!wire.empty()) {
        server->send_channel(wire, session->control.peer, FLUX_CH_CTRL, ENET_PACKET_FLAG_RELIABLE);
      }
    });

    server->map(FLUX_PTYPE_CURSOR_MODE, [](session_t *session, const std::string_view &payload) {
      (void) session;
      if (payload.size() < sizeof(flux_cursor_mode_t)) {
        return;
      }
      flux_cursor_mode_t mode = {};
      std::memcpy(&mode, payload.data(), sizeof(mode));
      fluxlink::CursorSync::instance().set_client_local_cursor(mode.local_cursor_enabled != 0);
    });

    server->map(FLUX_PTYPE_NET_FEEDBACK, [](session_t *session, const std::string_view &payload) {
      (void) session;
      if (payload.size() < sizeof(flux_net_feedback_t)) {
        return;
      }
      flux_net_feedback_t fb = {};
      std::memcpy(&fb, payload.data(), sizeof(fb));
      fluxlink::AbrController::instance().on_feedback(fb);
    });""",
        "stream.cpp register FLUX_HELLO and FLUX_NET_FEEDBACK handlers",
    )
    replace_exact(
        s_path,
        """      auto fecPercentage = config::stream.fec_percentage;

      // Insert space for packet headers
      auto blocksize = session->config.packetsize + MAX_RTP_HEADER_SIZE;""",
        """      fluxlink::AbrController::instance().notify_encoded_frame(payload.size(), packet->frame_timestamp.has_value());
      auto blocksize = session->config.packetsize + MAX_RTP_HEADER_SIZE;
      auto est_data_shards = (payload.size() + blocksize - 1) / blocksize;
      auto fecPercentage = (int) fluxlink::AbrController::instance().compute_frame_fec_pct(
        est_data_shards,
        (uint32_t) config::stream.fec_percentage
      );

      // Insert space for packet headers""",
        "stream.cpp dynamic budget-coupled FEC and still-frame notify",
    )
    replace_exact(
        s_path,
        """            inspect->packet.flags = FLAG_CONTAINS_PIC_DATA;
            if (x == 0) {
              inspect->packet.flags |= FLAG_SOF;
            }""",
        """            uint32_t tx_us = fluxlink::now_us32();
            std::memcpy(inspect->reserved, &tx_us, sizeof(tx_us));

            inspect->packet.flags = FLAG_CONTAINS_PIC_DATA;
            if (x == 0) {
              inspect->packet.flags |= FLAG_SOF;
            }""",
        "stream.cpp embed monotonic tx_time_us before FEC encoding",
    )
    replace_exact(
        s_path,
        """          auto peer_address = session->video.peer.address();""",
        """          auto flux_pacer = fluxlink::compute_pacing_plan(
            shards.size(),
            shards.blocksize,
            fluxlink::AbrController::instance().target_total_kbps(),
            static_cast<uint32_t>(std::max<int>(session->config.monitor.framerate, 15))
          );
          if (flux_pacer.enabled) {
            send_batch_size = std::min<size_t>(send_batch_size, flux_pacer.batch_size);
          }
          const auto flux_frame_start = std::chrono::steady_clock::now();

          auto peer_address = session->video.peer.address();""",
        "stream.cpp initialize FluxLink pacing plan",
    )
    replace_exact(
        s_path,
        """              if (ratecontrol_group_packets_sent >= ratecontrol_packets_in_1ms ||
                  ratecontrol_frame_packets_sent == 0) {
                auto due = ratecontrol_frame_start +
                           std::chrono::duration_cast<std::chrono::nanoseconds>(1ms) *
                             ratecontrol_frame_packets_sent / ratecontrol_packets_in_1ms;

                auto now = std::chrono::steady_clock::now();
                if (now < due) {
                  timer->sleep_for(due - now);
                }

                ratecontrol_group_packets_sent = 0;
              }""",
        """              if (flux_pacer.enabled && next_shard_to_send > 0) {
                auto flux_due = flux_frame_start +
                                std::chrono::nanoseconds(flux_pacer.packet_interval_ns * next_shard_to_send);
                fluxlink::wait_until_precise(timer.get(), flux_due);
              } else if (ratecontrol_group_packets_sent >= ratecontrol_packets_in_1ms ||
                         ratecontrol_frame_packets_sent == 0) {
                auto due = ratecontrol_frame_start +
                           std::chrono::duration_cast<std::chrono::nanoseconds>(1ms) *
                             ratecontrol_frame_packets_sent / ratecontrol_packets_in_1ms;

                auto now = std::chrono::steady_clock::now();
                if (now < due) {
                  timer->sleep_for(due - now);
                }

                ratecontrol_group_packets_sent = 0;
              }""",
        "stream.cpp apply high-precision bounded packet pacing",
    )


def patch_fluxlink_b2_stream(root: Path) -> None:
    s_path = root / "src/stream.cpp"
    replace_exact(
        s_path,
        "  void controlBroadcastThread(control_server_t *server) {",
        """#pragma pack(push, 1)
  struct control_flux_hello_t {
    control_header_v2 header;
    flux_hello_t body;
  };
#pragma pack(pop)

  static void send_flux_cursor_msgs(control_server_t *server, session_t *session) {
    fluxlink::CursorOutboundMsg cursor_msg;
    while (session->control.peer && fluxlink::CursorSync::instance().pop_outbound(cursor_msg)) {
      const size_t plain_len = sizeof(control_header_v2) + cursor_msg.body.size();
      if (plain_len > 18000u) {
        continue;
      }
      std::vector<std::uint8_t> plain(plain_len);
      control_header_v2 chdr {};
      chdr.type = cursor_msg.ptype;
      chdr.payloadLength = static_cast<std::uint16_t>(cursor_msg.body.size());
      std::memcpy(plain.data(), &chdr, sizeof(chdr));
      if (!cursor_msg.body.empty()) {
        std::memcpy(plain.data() + sizeof(chdr), cursor_msg.body.data(), cursor_msg.body.size());
      }
      auto encrypted_cursor = std::make_unique<std::array<std::uint8_t, 20480>>();
      std::string_view plain_view {reinterpret_cast<const char *>(plain.data()), plain.size()};
      auto wire = encode_control(session, plain_view, *encrypted_cursor);
      if (!wire.empty()) {
        server->send_channel(wire, session->control.peer, FLUX_CH_CURSOR, ENET_PACKET_FLAG_RELIABLE);
      }
    }
  }

  void controlBroadcastThread(control_server_t *server) {""",
        "stream.cpp define control_flux_hello_t and send_flux_cursor_msgs at namespace scope",
    )
    replace_exact(
        s_path,
        """            session->controlEnd.raise(true);
            continue;
          }""",
        """            fluxlink::CursorSync::instance().on_session_stop();
            session->controlEnd.raise(true);
            continue;
          }""",
        "stream.cpp reset cursor sync on session stop",
    )
    replace_exact(
        s_path,
        """            auto &hdr_queue = session->control.hdr_queue;
            while (session->control.peer && hdr_queue->peek()) {
              auto hdr_info = hdr_queue->pop();

              send_hdr_mode(session, std::move(hdr_info));
            }
          }""",
        """            auto &hdr_queue = session->control.hdr_queue;
            while (session->control.peer && hdr_queue->peek()) {
              auto hdr_info = hdr_queue->pop();

              send_hdr_mode(session, std::move(hdr_info));
            }

            send_flux_cursor_msgs(server, session);
          }""",
        "stream.cpp drain local cursor queue onto FLUX_CH_CURSOR via helper",
    )
    replace_exact(
        s_path,
        "      server->iterate(150ms);",
        "      server->iterate(fluxlink::CursorSync::instance().is_local_cursor_active() ? 8ms : 150ms);",
        "stream.cpp reduce control loop wait when local cursor active",
    )
    replace_exact(
        root / "cmake/compile_definitions/windows.cmake",
        """        userenv
        ws2_32""",
        """        gdi32
        user32
        userenv
        ws2_32""",
        "windows.cmake link gdi32 and user32 for fluxlink_cursor.cpp",
    )


def patch_fluxlink_b2_display_and_input(root: Path) -> None:
    vram_path = root / "src/platform/windows/display_vram.cpp"
    replace_exact(
        vram_path,
        '#include "src/video.h"',
        '#include "src/video.h"\n#include "src/fluxlink_cursor.h"',
        "display_vram.cpp include fluxlink_cursor.h",
    )
    replace_exact(
        vram_path,
        """      auto alpha_cursor_img = make_cursor_alpha_image(img_data, shape_info);
      auto xor_cursor_img = make_cursor_xor_image(img_data, shape_info);""",
        """      fluxlink::CursorSync::instance().on_dxgi_shape(
        std::begin(img_data),
        img_data.size(),
        shape_info,
        frame_info.LastMouseUpdateTime.QuadPart ? (frame_info.PointerPosition.Visible != 0) : (cursor_alpha.visible || cursor_xor.visible)
      );

      auto alpha_cursor_img = make_cursor_alpha_image(img_data, shape_info);
      auto xor_cursor_img = make_cursor_xor_image(img_data, shape_info);""",
        "display_vram.cpp feed DXGI pointer shape to CursorSync",
    )
    replace_exact(
        vram_path,
        """    if (frame_info.LastMouseUpdateTime.QuadPart) {
      cursor_alpha.set_pos(frame_info.PointerPosition.Position.x, frame_info.PointerPosition.Position.y, width, height, display_rotation, frame_info.PointerPosition.Visible);

      cursor_xor.set_pos(frame_info.PointerPosition.Position.x, frame_info.PointerPosition.Position.y, width, height, display_rotation, frame_info.PointerPosition.Visible);
    }

    const bool blend_mouse_cursor_flag = (cursor_alpha.visible || cursor_xor.visible) && cursor_visible;""",
        """    if (frame_info.LastMouseUpdateTime.QuadPart) {
      cursor_alpha.set_pos(frame_info.PointerPosition.Position.x, frame_info.PointerPosition.Position.y, width, height, display_rotation, frame_info.PointerPosition.Visible);

      cursor_xor.set_pos(frame_info.PointerPosition.Position.x, frame_info.PointerPosition.Position.y, width, height, display_rotation, frame_info.PointerPosition.Visible);

      fluxlink::CursorSync::instance().on_dxgi_position(
        frame_info.PointerPosition.Position.x,
        frame_info.PointerPosition.Position.y,
        width,
        height,
        frame_info.PointerPosition.Visible != 0
      );
    }

    const bool blend_mouse_cursor_flag =
      (cursor_alpha.visible || cursor_xor.visible) &&
      cursor_visible &&
      !fluxlink::CursorSync::instance().is_local_cursor_active();

    fluxlink::CursorSync::instance().on_dxgi_frame(
      offset_x,
      offset_y,
      width,
      height,
      mouse_update_flag,
      frame_info.PointerPosition.Visible != 0
    );""",
        "display_vram.cpp DXGI position feed and suppress video blend",
    )
    replace_exact(
        vram_path,
        """    uint64_t frame_qpc;
    dup.set_cursor_visible(cursor_visible);""",
        """    uint64_t frame_qpc;
    const bool flux_local_cursor = fluxlink::CursorSync::instance().is_local_cursor_active();
    dup.set_cursor_visible(cursor_visible && !flux_local_cursor);
    if (flux_local_cursor) {
      fluxlink::CursorSync::instance().poll_win32_cursor(offset_x, offset_y, width, height);
    }""",
        "display_vram.cpp WGC VRAM suppress cursor and poll Win32 cursor",
    )

    ram_path = root / "src/platform/windows/display_ram.cpp"
    replace_exact(
        ram_path,
        '#include "src/logging.h"',
        '#include "src/logging.h"\n#include "src/fluxlink_cursor.h"',
        "display_ram.cpp include fluxlink_cursor.h",
    )
    replace_exact(
        ram_path,
        """      if (FAILED(status)) {
        BOOST_LOG(error) << "Failed to get new pointer shape [0x"sv << util::hex(status).to_string_view() << ']';

        return capture_e::error;
      }
    }

    if (frame_info.LastMouseUpdateTime.QuadPart) {
      cursor.x = frame_info.PointerPosition.Position.x;
      cursor.y = frame_info.PointerPosition.Position.y;
      cursor.visible = frame_info.PointerPosition.Visible;
    }""",
        """      if (FAILED(status)) {
        BOOST_LOG(error) << "Failed to get new pointer shape [0x"sv << util::hex(status).to_string_view() << ']';

        return capture_e::error;
      }
      fluxlink::CursorSync::instance().on_dxgi_shape(
        img_data.data(),
        img_data.size(),
        cursor.shape_info,
        cursor.visible
      );
    }

    if (frame_info.LastMouseUpdateTime.QuadPart) {
      cursor.x = frame_info.PointerPosition.Position.x;
      cursor.y = frame_info.PointerPosition.Position.y;
      cursor.visible = frame_info.PointerPosition.Visible;
      fluxlink::CursorSync::instance().on_dxgi_position(
        cursor.x,
        cursor.y,
        width,
        height,
        cursor.visible
      );
    }""",
        "display_ram.cpp feed DXGI pointer shape/pos to CursorSync",
    )
    replace_exact(
        ram_path,
        "    if (cursor_visible && cursor.visible) {",
        """    fluxlink::CursorSync::instance().on_dxgi_frame(
      offset_x,
      offset_y,
      width,
      height,
      mouse_update_flag,
      cursor.visible
    );
    if (cursor_visible && cursor.visible && !fluxlink::CursorSync::instance().is_local_cursor_active()) {""",
        "display_ram.cpp suppress video cursor blend when local cursor active",
    )

    wgc_path = root / "src/platform/windows/display_wgc.cpp"
    replace_exact(
        wgc_path,
        '#include "src/logging.h"',
        '#include "src/logging.h"\n#include "src/fluxlink_cursor.h"',
        "display_wgc.cpp include fluxlink_cursor.h",
    )
    replace_exact(
        wgc_path,
        """    uint64_t frame_qpc;
    dup.set_cursor_visible(cursor_visible);""",
        """    uint64_t frame_qpc;
    const bool flux_local_cursor = fluxlink::CursorSync::instance().is_local_cursor_active();
    dup.set_cursor_visible(cursor_visible && !flux_local_cursor);
    if (flux_local_cursor) {
      fluxlink::CursorSync::instance().poll_win32_cursor(offset_x, offset_y, width, height);
    }""",
        "display_wgc.cpp WGC RAM suppress cursor and poll Win32 cursor",
    )

    input_path = root / "src/platform/windows/input.cpp"
    replace_exact(
        input_path,
        '#include "src/logging.h"',
        '#include "src/logging.h"\n#include "src/fluxlink_cursor.h"',
        "input.cpp include fluxlink_cursor.h",
    )
    replace_exact(
        input_path,
        """    mi.dx = scaled_x;
    mi.dy = scaled_y;

    send_input(i);
  }

  void move_mouse(input_t &input, int deltaX, int deltaY) {
    INPUT i {};

    i.type = INPUT_MOUSE;
    auto &mi = i.mi;

    mi.dwFlags = MOUSEEVENTF_MOVE;
    mi.dx = deltaX;
    mi.dy = deltaY;

    send_input(i);
  }""",
        """    mi.dx = scaled_x;
    mi.dy = scaled_y;

    fluxlink::CursorSync::instance().note_client_mouse_input(x, y, touch_port.width, touch_port.height);
    send_input(i);
  }

  void move_mouse(input_t &input, int deltaX, int deltaY) {
    INPUT i {};

    i.type = INPUT_MOUSE;
    auto &mi = i.mi;

    mi.dwFlags = MOUSEEVENTF_MOVE;
    mi.dx = deltaX;
    mi.dy = deltaY;

    fluxlink::CursorSync::instance().note_client_relative_input();
    send_input(i);
  }""",
        "input.cpp record client mouse input timestamp for warp suppression",
    )


def patch_nvhttp_pair_safety(root: Path) -> None:
    path = root / "src/nvhttp.cpp"
    replace_exact(
        path,
        """        BOOST_LOG(debug) << sess.client.cert;
        auto ptr = map_id_sess.emplace(sess.client.uniqueID, std::move(sess)).first;""",
        """        BOOST_LOG(debug) << sess.client.cert;
        map_id_sess.erase(sess.client.uniqueID);
        auto ptr = map_id_sess.emplace(sess.client.uniqueID, std::move(sess)).first;""",
        "nvhttp.cpp overwrite stale pairing session on fresh getservercert",
    )
    replace_exact(
        path,
        """    auto &sess = std::begin(map_id_sess)->second;
    getservercert(sess, tree, pin);

    if (!name.empty()) {
      sess.client.name = name;
    }

    // response to the request for pin
    std::ostringstream data;
    pt::write_xml(data, tree);

    auto &async_response = sess.async_insert_pin.response;
    if (async_response.has_left() && async_response.left()) {
      async_response.left()->write(data.str());
    } else if (async_response.has_right() && async_response.right()) {
      async_response.right()->write(data.str());
    } else {
      return false;
    }

    // reset async_response
    async_response = std::decay_t<decltype(async_response.left())>();
    // response to the current request
    return true;""",
        """    auto sess_it = std::begin(map_id_sess);
    auto unique_key = sess_it->first;
    auto &sess = sess_it->second;
    auto async_response = std::move(sess.async_insert_pin.response);
    sess.async_insert_pin.response = std::decay_t<decltype(async_response.left())>();
    const bool has_left = async_response.has_left() && async_response.left();
    const bool has_right = async_response.has_right() && async_response.right();
    if (!has_left && !has_right) {
      map_id_sess.erase(sess_it);
      return false;
    }

    getservercert(sess, tree, pin);

    auto after_it = map_id_sess.find(unique_key);
    const bool paired_ok =
      (after_it != std::end(map_id_sess)) && (tree.get<int>("root.paired", 0) == 1);
    if (paired_ok && !name.empty()) {
      after_it->second.client.name = name;
    }

    // response to the request for pin
    std::ostringstream data;
    pt::write_xml(data, tree);

    if (has_left) {
      async_response.left()->write(data.str());
    } else {
      async_response.right()->write(data.str());
    }

    // response to the current request
    return paired_ok;""",
        "nvhttp.cpp fix pin() UAF after fail_pair and report real status",
    )


def patch_sudovda_inactive_activation(root: Path) -> None:
    vd_path = root / "src/platform/windows/virtual_display.cpp"
    replace_exact(
        vd_path,
        "#include <thread>\n",
        "#include <thread>\n#include <algorithm>\n#include <cwctype>\n",
        "virtual_display.cpp add algorithm/cwctype includes",
    )
    replace_exact(
        vd_path,
        """std::wstring createVirtualDisplay(
\tconst char* s_client_uid,
\tconst char* s_client_name,
\tuint32_t width,
\tuint32_t height,
\tuint32_t fps,
\tconst GUID& guid
) {
\tif (SUDOVDA_DRIVER_HANDLE == INVALID_HANDLE_VALUE) {
\t\treturn std::wstring();
\t}

\tVIRTUAL_DISPLAY_ADD_OUT output;
\tif (!AddVirtualDisplay(SUDOVDA_DRIVER_HANDLE, width, height, fps, guid, s_client_name, s_client_uid, output)) {
\t\tprintf("[SUDOVDA] Failed to add virtual display.\\n");
\t\treturn std::wstring();
\t}

\tuint32_t retryInterval = 20;
\twchar_t deviceName[CCHDEVICENAME]{};
\twhile (!GetAddedDisplayName(output, deviceName)) {
\t\tSleep(retryInterval);
\t\tif (retryInterval > 320) {
\t\t\tprintf("[SUDOVDA] Cannot get name for newly added virtual display!\\n");
\t\t\treturn std::wstring();
\t\t}
\t\tretryInterval *= 2;
\t}""",
        """static bool containsWideCI(const wchar_t* haystack, const wchar_t* needle) {
\tif (!haystack || !needle || !*needle) {
\t\treturn false;
\t}
\tstd::wstring h(haystack);
\tstd::wstring n(needle);
\tstd::transform(h.begin(), h.end(), h.begin(), [](wchar_t c) { return static_cast<wchar_t>(std::towupper(c)); });
\tstd::transform(n.begin(), n.end(), n.begin(), [](wchar_t c) { return static_cast<wchar_t>(std::towupper(c)); });
\treturn h.find(n) != std::wstring::npos;
}

static bool activateInactiveSudoVdaPath(const char* s_client_name) {
\tstd::wstring clientWide;
\tif (s_client_name && *s_client_name) {
\t\tint needed = MultiByteToWideChar(CP_UTF8, 0, s_client_name, -1, nullptr, 0);
\t\tif (needed > 1) {
\t\t\tclientWide.resize(needed - 1);
\t\t\tMultiByteToWideChar(CP_UTF8, 0, s_client_name, -1, clientWide.data(), needed);
\t\t}
\t}

\tUINT32 pathCount = 0;
\tUINT32 modeCount = 0;
\tstd::vector<DISPLAYCONFIG_PATH_INFO> paths;
\tstd::vector<DISPLAYCONFIG_MODE_INFO> modes;
\tbool queried = false;
\tfor (int attempt = 0; attempt < 3; ++attempt) {
\t\tif (GetDisplayConfigBufferSizes(QDC_ALL_PATHS, &pathCount, &modeCount) != ERROR_SUCCESS) {
\t\t\treturn false;
\t\t}
\t\tpaths.assign(pathCount, {});
\t\tmodes.assign(modeCount, {});
\t\tLONG rc = QueryDisplayConfig(QDC_ALL_PATHS, &pathCount, paths.data(), &modeCount, modes.data(), nullptr);
\t\tif (rc == ERROR_INSUFFICIENT_BUFFER) {
\t\t\tcontinue;
\t\t}
\t\tif (rc == ERROR_SUCCESS) {
\t\t\tpaths.resize(pathCount);
\t\t\tqueried = true;
\t\t}
\t\tbreak;
\t}
\tif (!queried) {
\t\treturn false;
\t}

\tstd::vector<DISPLAYCONFIG_PATH_INFO> activePaths;
\tbool foundInactive = false;
\tbool matchedClientName = false;
\tDISPLAYCONFIG_PATH_INFO candidate {};
\tfor (const auto& path : paths) {
\t\tif (path.flags & DISPLAYCONFIG_PATH_ACTIVE) {
\t\t\tactivePaths.push_back(path);
\t\t\tcontinue;
\t\t}
\t\tif (!path.targetInfo.targetAvailable) {
\t\t\tcontinue;
\t\t}
\t\tDISPLAYCONFIG_TARGET_DEVICE_NAME target {};
\t\ttarget.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME;
\t\ttarget.header.size = sizeof(target);
\t\ttarget.header.adapterId = path.targetInfo.adapterId;
\t\ttarget.header.id = path.targetInfo.id;
\t\tif (DisplayConfigGetDeviceInfo(&target.header) != ERROR_SUCCESS) {
\t\t\tcontinue;
\t\t}
\t\tif (containsWideCI(target.monitorDevicePath, L"SMKD1CE") || containsWideCI(target.monitorDevicePath, L"SUDOVDA")) {
\t\t\tbool exact = !clientWide.empty() && _wcsicmp(target.monitorFriendlyDeviceName, clientWide.c_str()) == 0;
\t\t\tif (!foundInactive || (exact && !matchedClientName)) {
\t\t\t\tcandidate = path;
\t\t\t\tfoundInactive = true;
\t\t\t\tmatchedClientName = exact;
\t\t\t}
\t\t}
\t}
\tif (!foundInactive) {
\t\treturn false;
\t}

\tauto sanitizePath = [](DISPLAYCONFIG_PATH_INFO p) {
\t\tp.flags = DISPLAYCONFIG_PATH_ACTIVE;
\t\tp.sourceInfo.modeInfoIdx = 0xFFFFFFFFu;
\t\tp.targetInfo.modeInfoIdx = 0xFFFFFFFFu;
\t\treturn p;
\t};

\tstd::vector<DISPLAYCONFIG_PATH_INFO> supplied;
\tsupplied.reserve(activePaths.size() + 1);
\tfor (const auto& p : activePaths) {
\t\tsupplied.push_back(sanitizePath(p));
\t}
\tDISPLAYCONFIG_PATH_INFO vdaOnly = sanitizePath(candidate);
\tsupplied.push_back(vdaOnly);

\tLONG rc = SetDisplayConfig(
\t\tstatic_cast<UINT32>(supplied.size()),
\t\tsupplied.data(),
\t\t0,
\t\tnullptr,
\t\tSDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES
\t);
\tif (rc != ERROR_SUCCESS) {
\t\trc = SetDisplayConfig(
\t\t\t1,
\t\t\t&vdaOnly,
\t\t\t0,
\t\t\tnullptr,
\t\t\tSDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES
\t\t);
\t}
\tprintf("[SUDOVDA] FluxLink activateInactiveSudoVdaPath rc=%ld\\n", rc);
\treturn rc == ERROR_SUCCESS;
}

std::wstring createVirtualDisplay(
\tconst char* s_client_uid,
\tconst char* s_client_name,
\tuint32_t width,
\tuint32_t height,
\tuint32_t fps,
\tconst GUID& guid
) {
\tif (SUDOVDA_DRIVER_HANDLE == INVALID_HANDLE_VALUE) {
\t\treturn std::wstring();
\t}

\tVIRTUAL_DISPLAY_ADD_OUT output;
\tif (!AddVirtualDisplay(SUDOVDA_DRIVER_HANDLE, width, height, fps, guid, s_client_name, s_client_uid, output)) {
\t\tprintf("[SUDOVDA] Failed to add virtual display.\\n");
\t\treturn std::wstring();
\t}

\tuint32_t retryInterval = 20;
\tbool triedActivate = false;
\twchar_t deviceName[CCHDEVICENAME]{};
\twhile (!GetAddedDisplayName(output, deviceName)) {
\t\tif (retryInterval >= 80 && !triedActivate) {
\t\t\ttriedActivate = true;
\t\t\tactivateInactiveSudoVdaPath(s_client_name);
\t\t}
\t\tSleep(retryInterval);
\t\tif (retryInterval > 320) {
\t\t\tprintf("[SUDOVDA] Cannot get name for newly added virtual display!\\n");
\t\t\treturn std::wstring();
\t\t}
\t\tretryInterval *= 2;
\t}""",
        "virtual_display.cpp activate inactive SudoVDA path",
    )

    proc_path = root / "src/process.cpp"
    replace_exact(
        proc_path,
        """        } else {
          BOOST_LOG(warning) << "Virtual Display creation failed, or cannot get created display name in time!";
        }""",
        """        } else {
          std::string recovered_id;
          const auto devices = display_device::enumerate_devices();
          for (const auto &dev : devices) {
            if (dev.m_edid && dev.m_edid->m_manufacturer_id == "SMK" && dev.m_edid->m_product_code == "D1CE") {
              if (recovered_id.empty() || dev.m_friendly_name == device_name) {
                recovered_id = dev.m_device_id;
                if (dev.m_friendly_name == device_name) {
                  break;
                }
              }
            }
          }
          if (!recovered_id.empty()) {
            BOOST_LOG(info) << "FluxLink: recovered inactive SudoVDA device_id " << recovered_id << " (" << device_name << ")";
            config::video.output_name = recovered_id;
            this->virtual_display = true;
          } else {
            BOOST_LOG(warning) << "Virtual Display creation failed, or cannot get created display name in time!";
          }
        }""",
        "process.cpp recover inactive SudoVDA device_id",
    )


def patch_video_encoder_resilience(root: Path) -> None:
    v_path = root / "src/video.cpp"
    replace_exact(
        v_path,
        """  bool validate_encoder(encoder_t &encoder, bool expect_failure) {
    const auto output_name {display_device::map_output_name(config::video.output_name)};
    std::shared_ptr<platf::display_t> disp;""",
        """  bool validate_encoder(encoder_t &encoder, bool expect_failure) {
    auto output_name {display_device::map_output_name(config::video.output_name)};
    std::shared_ptr<platf::display_t> disp;""",
        "video.cpp mutable output_name in validate_encoder",
    )

    replace_exact(
        v_path,
        """    // If the encoder isn't supported at all (not even H.264), bail early
    reset_display(disp, encoder.platform_formats->dev_type, output_name, config_autoselect);
    if (!disp) {
      return false;
    }""",
        """    // If the encoder isn't supported at all (not even H.264), bail early
    reset_display(disp, encoder.platform_formats->dev_type, output_name, config_autoselect);
    if (!disp) {
      std::this_thread::sleep_for(std::chrono::milliseconds(250));
      output_name = display_device::map_output_name(config::video.output_name);
      reset_display(disp, encoder.platform_formats->dev_type, output_name, config_autoselect);
    }
    if (!disp && !output_name.empty()) {
      output_name.clear();
      reset_display(disp, encoder.platform_formats->dev_type, output_name, config_autoselect);
    }
    if (!disp) {
      return false;
    }""",
        "video.cpp retry initial SDR reset_display",
    )

    replace_exact(
        v_path,
        """      const config_t generic_hdr_config = {1920, 1080, 60, 1000, 1, 0, 3, 1, 1, 0};

      // Reset the display since we're switching from SDR to HDR
      reset_display(disp, encoder.platform_formats->dev_type, output_name, generic_hdr_config);
      if (!disp) {
        return false;
      }

      auto test_hdr_and_yuv444 = [&](auto &flag_map, auto video_format) {
        auto config = generic_hdr_config;
        config.videoFormat = video_format;

        if (!flag_map[encoder_t::PASSED]) {
          return;
        }

        auto encoder_codec_name = encoder.codec_from_config(config).name;

        // Test 4:4:4 HDR first. If 4:4:4 is supported, 4:2:0 should also be supported.
        config.chromaSamplingType = 1;
        if ((encoder.flags & YUV444_SUPPORT) &&
            disp->is_codec_supported(encoder_codec_name, config) &&
            validate_config(disp, encoder, config) >= 0) {
          flag_map[encoder_t::DYNAMIC_RANGE] = true;
          flag_map[encoder_t::YUV444] = true;
          return;
        } else {
          flag_map[encoder_t::YUV444] = false;
        }

        // Test 4:2:0 HDR
        config.chromaSamplingType = 0;
        if (disp->is_codec_supported(encoder_codec_name, config) &&
            validate_config(disp, encoder, config) >= 0) {
          flag_map[encoder_t::DYNAMIC_RANGE] = true;
        } else {
          flag_map[encoder_t::DYNAMIC_RANGE] = false;
        }
      };

      // HDR is not supported with H.264. Don't bother even trying it.
      encoder.h264[encoder_t::DYNAMIC_RANGE] = false;

      test_hdr_and_yuv444(encoder.hevc, 1);
      test_hdr_and_yuv444(encoder.av1, 2);""",
        """      const config_t generic_hdr_config = {1920, 1080, 60, 1000, 1, 0, 3, 1, 1, 0};

      // Reset the display since we're switching from SDR to HDR
      reset_display(disp, encoder.platform_formats->dev_type, output_name, generic_hdr_config);
      for (int hdr_retry = 0; !disp && hdr_retry < 2; ++hdr_retry) {
        std::this_thread::sleep_for(std::chrono::milliseconds(300));
        if (hdr_retry == 0) {
          output_name = display_device::map_output_name(config::video.output_name);
        } else if (!output_name.empty()) {
          output_name.clear();
        }
        reset_display(disp, encoder.platform_formats->dev_type, output_name, generic_hdr_config);
      }

      // HDR is not supported with H.264. Don't bother even trying it.
      encoder.h264[encoder_t::DYNAMIC_RANGE] = false;

      if (!disp) {
        // FluxLink: never discard a passing hardware encoder due to transient DXGI churn during HDR probe.
        BOOST_LOG(warning) << "FluxLink: HDR display probe failed transiently for ["sv << encoder.name << "], keeping verified SDR capabilities"sv;
        encoder.hevc[encoder_t::DYNAMIC_RANGE] = false;
        encoder.av1[encoder_t::DYNAMIC_RANGE] = false;

        if (encoder.flags & YUV444_SUPPORT) {
          output_name = display_device::map_output_name(config::video.output_name);
          reset_display(disp, encoder.platform_formats->dev_type, output_name, config_autoselect);
          if (!disp && !output_name.empty()) {
            output_name.clear();
            reset_display(disp, encoder.platform_formats->dev_type, output_name, config_autoselect);
          }
          auto test_sdr_yuv444 = [&](auto &flag_map, auto video_format) {
            if (!flag_map[encoder_t::PASSED] || !disp) {
              flag_map[encoder_t::YUV444] = false;
              return;
            }
            config_t sdr_444_cfg {1920, 1080, 60, 1000, 1, 0, 1, 0, 0, 1};
            sdr_444_cfg.videoFormat = video_format;
            auto encoder_codec_name = encoder.codec_from_config(sdr_444_cfg).name;
            flag_map[encoder_t::YUV444] = disp->is_codec_supported(encoder_codec_name, sdr_444_cfg) &&
                                          validate_config(disp, encoder, sdr_444_cfg) >= 0;
          };
          test_sdr_yuv444(encoder.hevc, 1);
          test_sdr_yuv444(encoder.av1, 2);
        } else {
          encoder.hevc[encoder_t::YUV444] = false;
          encoder.av1[encoder_t::YUV444] = false;
        }
      } else {
        auto test_hdr_and_yuv444 = [&](auto &flag_map, auto video_format) {
          auto config = generic_hdr_config;
          config.videoFormat = video_format;

          if (!flag_map[encoder_t::PASSED]) {
            return;
          }

          auto encoder_codec_name = encoder.codec_from_config(config).name;

          // Test 4:4:4 HDR first. If 4:4:4 is supported, 4:2:0 should also be supported.
          config.chromaSamplingType = 1;
          if ((encoder.flags & YUV444_SUPPORT) &&
              disp->is_codec_supported(encoder_codec_name, config) &&
              validate_config(disp, encoder, config) >= 0) {
            flag_map[encoder_t::DYNAMIC_RANGE] = true;
            flag_map[encoder_t::YUV444] = true;
            return;
          } else {
            flag_map[encoder_t::YUV444] = false;
          }

          // Test 4:2:0 HDR
          config.chromaSamplingType = 0;
          if (disp->is_codec_supported(encoder_codec_name, config) &&
              validate_config(disp, encoder, config) >= 0) {
            flag_map[encoder_t::DYNAMIC_RANGE] = true;
          } else {
            flag_map[encoder_t::DYNAMIC_RANGE] = false;
          }
        };

        test_hdr_and_yuv444(encoder.hevc, 1);
        test_hdr_and_yuv444(encoder.av1, 2);
      }""",
        "video.cpp resilient HDR probe preserving SDR hardware capabilities",
    )

    replace_exact(
        v_path,
        """    if (chosen_encoder == nullptr) {
      const auto output_name {display_device::map_output_name(config::video.output_name)};
      BOOST_LOG(fatal) << "Unable to find display or encoder during startup."sv;""",
        """    if (previous_encoder != nullptr && previous_encoder != &software &&
        !(previous_encoder->flags & ALWAYS_REPROBE) &&
        (chosen_encoder == nullptr || chosen_encoder == &software ||
         (chosen_encoder->flags & ALWAYS_REPROBE))) {
      BOOST_LOG(warning) << "FluxLink: encoder probe attempted to downgrade from hardware encoder ["sv
                         << previous_encoder->name << "] to software; retrying hardware encoder once after display settles"sv;
      std::this_thread::sleep_for(std::chrono::milliseconds(400));
      if (validate_encoder(*previous_encoder, false)) {
        adjust_encoder_constraints(previous_encoder);
        chosen_encoder = previous_encoder;
        BOOST_LOG(info) << "FluxLink: recovered hardware encoder ["sv << previous_encoder->name
                        << "] after transient display change"sv;
      }
    }

    if (chosen_encoder == nullptr) {
      const auto output_name {display_device::map_output_name(config::video.output_name)};
      BOOST_LOG(fatal) << "Unable to find display or encoder during startup."sv;""",
        "video.cpp prevent silent hardware-to-software encoder downgrade",
    )


def patch_headless_persistent_vda(root: Path) -> None:
    vd_path = root / "src/platform/windows/virtual_display.cpp"
    replace_exact(
        vd_path,
        """\t\tif (SUDOVDA_DRIVER_HANDLE == INVALID_HANDLE_VALUE) {
\t\t\tif (retryInterval > 320) {
\t\t\t\tprintf("[SUDOVDA] Open device failed!\\n");
\t\t\t\treturn DRIVER_STATUS::FAILED;
\t\t\t}""",
        """\t\tif (SUDOVDA_DRIVER_HANDLE == INVALID_HANDLE_VALUE) {
\t\t\tif (retryInterval > 160) {
\t\t\t\tprintf("[SUDOVDA] Open device failed!\\n");
\t\t\t\treturn DRIVER_STATUS::FAILED;
\t\t\t}""",
        "virtual_display.cpp fail faster when driver handle unavailable",
    )
    replace_exact(
        vd_path,
        """\t\t\t\tif (!PingDriver(SUDOVDA_DRIVER_HANDLE)) {
\t\t\t\t\tfail_count += 1;
\t\t\t\t\tif (fail_count > 3) {
\t\t\t\t\t\tfailCb();
\t\t\t\t\t\treturn;
\t\t\t\t\t}
\t\t\t\t};""",
        """\t\t\t\tif (!PingDriver(SUDOVDA_DRIVER_HANDLE)) {
\t\t\t\t\tfail_count += 1;
\t\t\t\t\tif (fail_count > 3) {
\t\t\t\t\t\tfailCb();
\t\t\t\t\t\treturn;
\t\t\t\t\t}
\t\t\t\t} else {
\t\t\t\t\tfail_count = 0;
\t\t\t\t}""",
        "virtual_display.cpp reset watchdog fail_count on healthy ping",
    )

    ph_path = root / "src/process.h"
    replace_exact(
        ph_path,
        "  extern proc_t proc;\n",
        "  bool is_vdisplay_ready();\n  extern proc_t proc;\n",
        "process.h declare is_vdisplay_ready()",
    )

    nvh_path = root / "src/nvhttp.cpp"
    replace_exact(
        nvh_path,
        '    tree.put("root.MaxLumaPixelsHEVC", video::active_hevc_mode > 1 ? "1869449984" : "0");\n',
        '    tree.put("root.MaxLumaPixelsHEVC", video::active_hevc_mode > 1 ? "1869449984" : "0");\n'
        '    tree.put("root.FluxLinkSudoVdaReady", proc::is_vdisplay_ready() ? "1" : "0");\n',
        "nvhttp.cpp expose FluxLinkSudoVdaReady in /serverinfo",
    )

    proc_path = root / "src/process.cpp"
    replace_exact(
        proc_path,
        "#include <filesystem>\n",
        "#include <algorithm>\n#include <cctype>\n#include <cstring>\n#include <cwctype>\n#include <filesystem>\n#include <fstream>\n#include <vector>\n",
        "process.cpp add headers for persistent headless VDA",
    )
    replace_exact(
        proc_path,
        """  void initVDisplayDriver() {
    vDisplayDriverStatus = VDISPLAY::openVDisplayDevice();
    if (vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK) {
      if (!VDISPLAY::startPingThread(onVDisplayWatchdogFailed)) {
        onVDisplayWatchdogFailed();
        return;
      }
    }
  }
#endif""",
        """  void initVDisplayDriver() {
    vDisplayDriverStatus = VDISPLAY::openVDisplayDevice();
    if (vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK) {
      if (!VDISPLAY::startPingThread(onVDisplayWatchdogFailed)) {
        onVDisplayWatchdogFailed();
        return;
      }
    }
  }

  bool is_vdisplay_ready() {
    return vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK;
  }

  static const GUID kFluxLinkHeadlessGuid = {
    0x464C5558u,
    0x4844u,
    0x4C53u,
    { 0x56u, 0x44u, 0x41u, 0x30u, 0x30u, 0x30u, 0x30u, 0x31u }
  };
  static const GUID kFluxLinkThirdPartyVdaGuid = {
    0x464C5558u,
    0x3350u,
    0x5644u,
    { 0x41u, 0x43u, 0x4Fu, 0x45u, 0x58u, 0x49u, 0x53u, 0x54u }
  };
  static bool g_persistent_vda_active = false;

  static bool fluxlink_headless_vda_enabled() {
    std::ifstream ifs(config::sunshine.config_file);
    if (!ifs.is_open()) {
      return true;
    }
    std::string line;
    while (std::getline(ifs, line)) {
      auto eq = line.find('=');
      if (eq == std::string::npos) {
        continue;
      }
      auto trim = [](std::string s) {
        auto is_ws = [](unsigned char c) { return c == ' ' || c == '\\t' || c == '\\r' || c == '\\n'; };
        while (!s.empty() && is_ws(static_cast<unsigned char>(s.front()))) s.erase(s.begin());
        while (!s.empty() && is_ws(static_cast<unsigned char>(s.back()))) s.pop_back();
        return s;
      };
      std::string k = trim(line.substr(0, eq));
      std::string v = trim(line.substr(eq + 1));
      std::transform(k.begin(), k.end(), k.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
      std::transform(v.begin(), v.end(), v.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
      if (k == "fluxlink_headless_vda") {
        return v != "off";
      }
    }
    return true;
  }

  static bool fluxlink_contains_wide_ci(const std::wstring& hay, const wchar_t* needle) {
    if (!needle || !*needle) {
      return false;
    }
    std::wstring h = hay;
    std::wstring n(needle);
    std::transform(h.begin(), h.end(), h.begin(), [](wchar_t c) { return static_cast<wchar_t>(std::towupper(c)); });
    std::transform(n.begin(), n.end(), n.begin(), [](wchar_t c) { return static_cast<wchar_t>(std::towupper(c)); });
    return h.find(n) != std::wstring::npos;
  }

  static std::vector<DISPLAYCONFIG_PATH_INFO> fluxlink_query_active_paths() {
    std::vector<DISPLAYCONFIG_PATH_INFO> paths;
    std::vector<DISPLAYCONFIG_MODE_INFO> modes;
    for (int attempt = 0; attempt < 3; ++attempt) {
      UINT32 path_count = 0;
      UINT32 mode_count = 0;
      if (GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, &path_count, &mode_count) != ERROR_SUCCESS) {
        return {};
      }
      if (path_count == 0) {
        return {};
      }
      paths.assign(path_count, {});
      modes.assign(mode_count > 0 ? mode_count : 1, {});
      LONG rc = QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, &path_count, paths.data(), &mode_count, modes.data(), nullptr);
      if (rc == ERROR_INSUFFICIENT_BUFFER) {
        continue;
      }
      if (rc == ERROR_SUCCESS) {
        paths.resize(path_count);
        return paths;
      }
      return {};
    }
    return {};
  }

  static std::wstring fluxlink_path_gdi_name(const DISPLAYCONFIG_PATH_INFO& path) {
    DISPLAYCONFIG_SOURCE_DEVICE_NAME src {};
    src.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME;
    src.header.size = sizeof(src);
    src.header.adapterId = path.sourceInfo.adapterId;
    src.header.id = path.sourceInfo.id;
    if (DisplayConfigGetDeviceInfo(&src.header) != ERROR_SUCCESS) {
      return std::wstring();
    }
    std::wstring name(src.viewGdiDeviceName);
    if (name.empty()) {
      return std::wstring();
    }
    DEVMODEW dm {};
    dm.dmSize = sizeof(dm);
    if (!EnumDisplaySettingsW(name.c_str(), ENUM_CURRENT_SETTINGS, &dm) || dm.dmPelsWidth == 0 || dm.dmPelsHeight == 0) {
      return std::wstring();
    }
    return name;
  }

  static bool fluxlink_is_sudovda_path(const DISPLAYCONFIG_PATH_INFO& path) {
    DISPLAYCONFIG_TARGET_DEVICE_NAME target {};
    target.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME;
    target.header.size = sizeof(target);
    target.header.adapterId = path.targetInfo.adapterId;
    target.header.id = path.targetInfo.id;
    if (DisplayConfigGetDeviceInfo(&target.header) == ERROR_SUCCESS) {
      std::wstring dev_path(target.monitorDevicePath);
      if (fluxlink_contains_wide_ci(dev_path, L"SMKD1CE")
          || fluxlink_contains_wide_ci(dev_path, L"SUDOVDA")
          || fluxlink_contains_wide_ci(dev_path, L"SUDOMAKER")) {
        return true;
      }
    }
    DISPLAYCONFIG_ADAPTER_NAME adapter {};
    adapter.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_ADAPTER_NAME;
    adapter.header.size = sizeof(adapter);
    adapter.header.adapterId = path.targetInfo.adapterId;
    if (DisplayConfigGetDeviceInfo(&adapter.header) == ERROR_SUCCESS) {
      std::wstring adapter_path(adapter.adapterDevicePath);
      if (fluxlink_contains_wide_ci(adapter_path, L"SUDOVDA")
          || fluxlink_contains_wide_ci(adapter_path, L"SUDOMAKER")) {
        return true;
      }
    }
    return false;
  }

  static bool fluxlink_is_virtual_adapter_path(const DISPLAYCONFIG_PATH_INFO& path) {
    if (fluxlink_is_sudovda_path(path)) {
      return true;
    }
    DISPLAYCONFIG_ADAPTER_NAME adapter {};
    adapter.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_ADAPTER_NAME;
    adapter.header.size = sizeof(adapter);
    adapter.header.adapterId = path.targetInfo.adapterId;
    if (DisplayConfigGetDeviceInfo(&adapter.header) == ERROR_SUCCESS) {
      std::wstring adapter_path(adapter.adapterDevicePath);
      if (fluxlink_contains_wide_ci(adapter_path, L"ROOT#")
          || fluxlink_contains_wide_ci(adapter_path, L"SWD#")
          || fluxlink_contains_wide_ci(adapter_path, L"GAMEVIEWER")
          || fluxlink_contains_wide_ci(adapter_path, L"ORAY")
          || fluxlink_contains_wide_ci(adapter_path, L"PARSEC")
          || fluxlink_contains_wide_ci(adapter_path, L"VIRTUAL")) {
        return true;
      }
    }
    return false;
  }

  static bool fluxlink_display_matches_resolution(const std::wstring& dev_name, uint32_t w, uint32_t h) {
    if (dev_name.empty()) {
      return false;
    }
    DEVMODEW dm {};
    dm.dmSize = sizeof(dm);
    if (!EnumDisplaySettingsW(dev_name.c_str(), ENUM_CURRENT_SETTINGS, &dm)) {
      return false;
    }
    return dm.dmPelsWidth == w && dm.dmPelsHeight == h;
  }

  static bool fluxlink_has_active_physical_monitor() {
    for (const auto& p : fluxlink_query_active_paths()) {
      auto name = fluxlink_path_gdi_name(p);
      if (!name.empty() && !fluxlink_is_virtual_adapter_path(p)) {
        return true;
      }
    }
    return false;
  }

  static std::wstring fluxlink_find_active_third_party_vda_name() {
    for (const auto& p : fluxlink_query_active_paths()) {
      if (fluxlink_is_sudovda_path(p) || !fluxlink_is_virtual_adapter_path(p)) {
        continue;
      }
      auto name = fluxlink_path_gdi_name(p);
      if (!name.empty()) {
        return name;
      }
    }
    return std::wstring();
  }

  static std::wstring fluxlink_find_active_sudovda_name() {
    for (const auto& p : fluxlink_query_active_paths()) {
      if (!fluxlink_is_sudovda_path(p)) {
        continue;
      }
      auto name = fluxlink_path_gdi_name(p);
      if (!name.empty()) {
        return name;
      }
    }
    return std::wstring();
  }

  static void fluxlink_ensure_persistent_headless_vda() {
    if (vDisplayDriverStatus != VDISPLAY::DRIVER_STATUS::OK) {
      return;
    }
    if (!fluxlink_headless_vda_enabled() || fluxlink_has_active_physical_monitor() || !fluxlink_find_active_third_party_vda_name().empty()) {
      if (g_persistent_vda_active) {
        VDISPLAY::removeVirtualDisplay(kFluxLinkHeadlessGuid);
        g_persistent_vda_active = false;
        BOOST_LOG(info) << "FluxLink: detached persistent headless virtual display (physical/third-party display or policy off)";
      }
      return;
    }
    auto existing = fluxlink_find_active_sudovda_name();
    if (!existing.empty()) {
      g_persistent_vda_active = true;
      return;
    }
    if (!config::video.adapter_name.empty()) {
      VDISPLAY::setRenderAdapterByName(platf::from_utf8(config::video.adapter_name));
    }
    auto created = VDISPLAY::createVirtualDisplay(
      "fluxlink-headless-vda",
      "FluxLink-Headless",
      1920,
      1080,
      60000,
      kFluxLinkHeadlessGuid
    );
    if (!created.empty()) {
      g_persistent_vda_active = true;
      BOOST_LOG(info) << "FluxLink: persistent headless virtual display ready at " << created;
    }
  }
#else
  bool is_vdisplay_ready() {
    return false;
  }
#endif""",
        "process.cpp add persistent headless virtual display helpers and is_vdisplay_ready()",
    )

    replace_exact(
        proc_path,
        """        memcpy(&launch_session->display_guid, &device_uuid, sizeof(GUID));

        int target_fps = launch_session->fps ? launch_session->fps : 60000;

        if (target_fps < 1000) {
          target_fps *= 1000;
        }

        if (config::video.double_refreshrate) {
          target_fps *= 2;
        }

        std::wstring vdisplayName = VDISPLAY::createVirtualDisplay(
          device_uuid_str.c_str(),
          device_name.c_str(),
          render_width,
          render_height,
          target_fps,
          launch_session->display_guid
        );""",
        """        int target_fps = launch_session->fps ? launch_session->fps : 60000;

        if (target_fps < 1000) {
          target_fps *= 1000;
        }

        if (config::video.double_refreshrate) {
          target_fps *= 2;
        }

        const bool has_physical = fluxlink_has_active_physical_monitor();
        std::wstring vdisplayName;
        if (!has_physical) {
          auto third_party_vda = fluxlink_find_active_third_party_vda_name();
          if (!third_party_vda.empty()) {
            if (g_persistent_vda_active) {
              VDISPLAY::removeVirtualDisplay(kFluxLinkHeadlessGuid);
              g_persistent_vda_active = false;
            }
            memcpy(&launch_session->display_guid, &kFluxLinkThirdPartyVdaGuid, sizeof(GUID));
            vdisplayName = third_party_vda;
            BOOST_LOG(info) << "FluxLink: reusing active third-party virtual display " << vdisplayName << " (coexist mode)";
          } else if (fluxlink_headless_vda_enabled()) {
            memcpy(&launch_session->display_guid, &kFluxLinkHeadlessGuid, sizeof(GUID));
            if (g_persistent_vda_active) {
              vdisplayName = fluxlink_find_active_sudovda_name();
            }
            if (!vdisplayName.empty()) {
              BOOST_LOG(info) << "FluxLink: reusing persistent headless virtual display " << vdisplayName;
              if (render_width > 0 && render_height > 0 && !fluxlink_display_matches_resolution(vdisplayName, render_width, render_height)) {
                VDISPLAY::changeDisplaySettings(vdisplayName.c_str(), render_width, render_height, target_fps);
                if (!fluxlink_display_matches_resolution(vdisplayName, render_width, render_height)) {
                  BOOST_LOG(info) << "FluxLink: recreating persistent headless virtual display for " << render_width << "x" << render_height;
                  VDISPLAY::removeVirtualDisplay(kFluxLinkHeadlessGuid);
                  std::this_thread::sleep_for(300ms);
                  vdisplayName = VDISPLAY::createVirtualDisplay(
                    "fluxlink-headless-vda",
                    "FluxLink-Headless",
                    render_width,
                    render_height,
                    target_fps,
                    kFluxLinkHeadlessGuid
                  );
                }
              }
              g_persistent_vda_active = !vdisplayName.empty();
            } else {
              g_persistent_vda_active = false;
              vdisplayName = VDISPLAY::createVirtualDisplay(
                "fluxlink-headless-vda",
                "FluxLink-Headless",
                render_width,
                render_height,
                target_fps,
                kFluxLinkHeadlessGuid
              );
              g_persistent_vda_active = !vdisplayName.empty();
            }
          } else {
            memcpy(&launch_session->display_guid, &device_uuid, sizeof(GUID));
            vdisplayName = VDISPLAY::createVirtualDisplay(
              device_uuid_str.c_str(),
              device_name.c_str(),
              render_width,
              render_height,
              target_fps,
              launch_session->display_guid
            );
          }
        } else {
          if (g_persistent_vda_active) {
            VDISPLAY::removeVirtualDisplay(kFluxLinkHeadlessGuid);
            g_persistent_vda_active = false;
          }
          memcpy(&launch_session->display_guid, &device_uuid, sizeof(GUID));
          vdisplayName = VDISPLAY::createVirtualDisplay(
            device_uuid_str.c_str(),
            device_name.c_str(),
            render_width,
            render_height,
            target_fps,
            launch_session->display_guid
          );
        }""",
        "process.cpp reuse persistent headless virtual display on execute",
    )

    replace_exact(
        proc_path,
        """    bool used_virtual_display = vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK && _launch_session && _launch_session->virtual_display;
    if (used_virtual_display) {
      if (VDISPLAY::removeVirtualDisplay(_launch_session->display_guid)) {
        BOOST_LOG(info) << "Virtual Display removed successfully";
      } else if (this->virtual_display) {
        BOOST_LOG(warning) << "Virtual Display remove failed";
      } else {
        BOOST_LOG(warning) << "Virtual Display remove failed, but it seems it was not created correctly either.";
      }
    }""",
        """    bool used_virtual_display = vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK && _launch_session && _launch_session->virtual_display;
    if (used_virtual_display) {
      bool is_third_party_guid = std::memcmp(&_launch_session->display_guid, &kFluxLinkThirdPartyVdaGuid, sizeof(GUID)) == 0;
      bool is_persistent_guid = std::memcmp(&_launch_session->display_guid, &kFluxLinkHeadlessGuid, sizeof(GUID)) == 0;
      bool keep_persistent = g_persistent_vda_active && is_persistent_guid && fluxlink_headless_vda_enabled() && !fluxlink_has_active_physical_monitor() && !fluxlink_find_active_sudovda_name().empty();
      if (is_third_party_guid) {
        BOOST_LOG(info) << "FluxLink: leaving coexisting third-party virtual display untouched";
      } else if (keep_persistent) {
        BOOST_LOG(info) << "FluxLink: keeping persistent headless virtual display alive";
      } else {
        if (VDISPLAY::removeVirtualDisplay(_launch_session->display_guid)) {
          BOOST_LOG(info) << "Virtual Display removed successfully";
        } else if (this->virtual_display) {
          BOOST_LOG(warning) << "Virtual Display remove failed";
        } else {
          BOOST_LOG(warning) << "Virtual Display remove failed, but it seems it was not created correctly either.";
        }
        if (is_persistent_guid) {
          g_persistent_vda_active = false;
        }
      }
    }""",
        "process.cpp preserve persistent headless virtual display across disconnects",
    )

    replace_exact(
        proc_path,
        """    size_t fail_count = 0;
    while (fail_count < 5 && vDisplayDriverStatus != VDISPLAY::DRIVER_STATUS::OK) {
      initVDisplayDriver();
      if (vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK) {
        break;
      }

      fail_count += 1;
      std::this_thread::sleep_for(1s);
    }""",
        """    size_t fail_count = 0;
    while (fail_count < 3 && vDisplayDriverStatus != VDISPLAY::DRIVER_STATUS::OK) {
      initVDisplayDriver();
      if (vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK) {
        break;
      }

      fail_count += 1;
      std::this_thread::sleep_for(500ms);
    }
    if (vDisplayDriverStatus == VDISPLAY::DRIVER_STATUS::OK) {
      fluxlink_ensure_persistent_headless_vda();
    }""",
        "process.cpp faster startup retry and ensure persistent headless VDA on refresh",
    )


def ensure_msys2_ucrt64_libatomic() -> None:
    if os.environ.get("MSYSTEM") != "UCRT64":
        return
    pacman = shutil.which("pacman")
    if not pacman:
        return
    probe = subprocess.run(
        [pacman, "-Q", "mingw-w64-ucrt-x86_64-libatomic"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if probe.returncode == 0:
        return
    print("Installing missing MSYS2 package: mingw-w64-ucrt-x86_64-libatomic")
    subprocess.run(
        [
            pacman,
            "--noconfirm",
            "-Sy",
            "--needed",
            "mingw-w64-ucrt-x86_64-libatomic",
        ],
        check=True,
    )


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: apply-patch.py <apollo-source-root>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        print(f"Source root not found: {root}", file=sys.stderr)
        return 2

    ensure_msys2_ucrt64_libatomic()

    steps = [
        patch_constants_cmake,
        patch_cmakelists,
        patch_options_cmake,
        patch_targets_common_cmake,
        patch_tools_cmake,
        patch_system_tray,
        patch_confighttp,
        patch_entry_handler,
        patch_sunshinesvc,
        patch_windows_misc,
        patch_boost_cmake,
        patch_crypto_openssl4,
        patch_windows_input_mingw,
        patch_fluxlink_b1_sources,
        patch_fluxlink_b1_nvenc,
        patch_fluxlink_b1_video,
        patch_fluxlink_b1_stream,
        patch_fluxlink_b2_stream,
        patch_fluxlink_b2_display_and_input,
        patch_sudovda_inactive_activation,
        patch_video_encoder_resilience,
        patch_nvhttp_pair_safety,
        patch_headless_persistent_vda,
    ]
    for step in steps:
        step(root)
        print(f"OK: {step.__name__}")
    print("All FluxLinkHost patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

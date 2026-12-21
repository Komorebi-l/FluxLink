#!/usr/bin/env python3
"""Apply FluxLink white-label, trayless, web-UI-disabled patches to Apollo v0.4.6."""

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


def patch_windows_input(root: Path) -> None:
    replace_exact(
        root / "src/platform/windows/input.cpp",
        """#ifdef __MINGW32__
DECLARE_HANDLE(HSYNTHETICPOINTERDEVICE);
WINUSERAPI HSYNTHETICPOINTERDEVICE WINAPI CreateSyntheticPointerDevice(POINTER_INPUT_TYPE pointerType, ULONG maxCount, POINTER_FEEDBACK_MODE mode);
WINUSERAPI BOOL WINAPI InjectSyntheticPointerInput(HSYNTHETICPOINTERDEVICE device, CONST POINTER_TYPE_INFO *pointerInfo, UINT32 count);
WINUSERAPI VOID WINAPI DestroySyntheticPointerDevice(HSYNTHETICPOINTERDEVICE device);
#endif""",
        """#if defined(__MINGW32__) && (!defined(NTDDI_VERSION) || !defined(NTDDI_WIN10_RS5) || NTDDI_VERSION < NTDDI_WIN10_RS5)
DECLARE_HANDLE(HSYNTHETICPOINTERDEVICE);
WINUSERAPI HSYNTHETICPOINTERDEVICE WINAPI CreateSyntheticPointerDevice(POINTER_INPUT_TYPE pointerType, ULONG maxCount, POINTER_FEEDBACK_MODE mode);
WINUSERAPI BOOL WINAPI InjectSyntheticPointerInput(HSYNTHETICPOINTERDEVICE device, CONST POINTER_TYPE_INFO *pointerInfo, UINT32 count);
WINUSERAPI VOID WINAPI DestroySyntheticPointerDevice(HSYNTHETICPOINTERDEVICE device);
#endif""",
        "input.cpp MinGW synthetic pointer API fallback",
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


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: apply-patch.py <apollo-source-root>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        print(f"Source root not found: {root}", file=sys.stderr)
        return 2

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
        patch_windows_input,
        patch_boost_cmake,
        patch_crypto_openssl4,
    ]
    for step in steps:
        step(root)
        print(f"OK: {step.__name__}")
    print("All FluxLinkHost patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

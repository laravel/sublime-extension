from __future__ import annotations

from LSP.plugin import LspPlugin
from LSP.plugin import OnPreStartContext
from LSP.plugin import PluginStartError
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.request import Request
from urllib.request import urlopen
import json
import shutil
import sublime


GITHUB_LATEST_RELEASE_URL = "https://api.github.com/repos/laravel/lsp/releases/latest"
MANAGED_SERVER_PATH = "auto"
REQUEST_TIMEOUT_SECONDS = 300
USER_AGENT = "LSP-Laravel"


def platform_asset_name(version: str) -> str:
    architecture = sublime.arch()
    if architecture == "arm64":
        asset_architecture = "arm64"
    elif architecture == "x64":
        asset_architecture = "x64"
    else:
        raise PluginStartError("Laravel LSP does not provide standalone binaries for 32-bit Sublime Text")

    platform = sublime.platform()
    if platform == "osx":
        asset_platform = "darwin"
    elif platform == "linux":
        asset_platform = "linux"
    elif platform == "windows" and asset_architecture == "x64":
        asset_platform = "win32.exe"
    elif platform == "windows":
        raise PluginStartError("Laravel LSP does not provide standalone Windows arm64 binaries")
    else:
        raise PluginStartError(f"Laravel LSP does not provide standalone binaries for {platform}")

    return f"server-{version}-{asset_architecture}-{asset_platform}"


def get_server_path_setting(context: OnPreStartContext) -> str:
    root_settings = getattr(context.configuration, "root_settings", None)
    if root_settings is not None:
        server_path = root_settings.get("server_path")
    else:
        server_path = getattr(context.configuration, "server_path", None)

    if isinstance(server_path, str) and (server_path := server_path.strip()):
        return server_path

    return MANAGED_SERVER_PATH


def fetch_latest_release() -> dict[str, Any]:
    request = Request(
        GITHUB_LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )

    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise PluginStartError(f"Failed to fetch latest Laravel LSP release: HTTP {error.code}") from error
    except URLError as error:
        raise PluginStartError(f"Failed to fetch latest Laravel LSP release: {error.reason}") from error
    except json.JSONDecodeError as error:
        raise PluginStartError("Failed to parse latest Laravel LSP release response") from error


def find_release_asset(release: dict[str, Any], asset_name: str) -> dict[str, Any]:
    for asset in release.get("assets") or []:
        if asset.get("name") == asset_name:
            return asset

    version = release.get("tag_name") or "unknown"
    raise PluginStartError(f"Laravel LSP release {version} does not include an asset named {asset_name}")


def download_file(url: str, destination: Path) -> None:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    temporary_destination = destination.with_name(f"{destination.name}.download")

    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            with temporary_destination.open("wb") as file:
                shutil.copyfileobj(response, file)
        temporary_destination.replace(destination)
    except HTTPError as error:
        raise PluginStartError(f"Failed to download Laravel LSP binary: HTTP {error.code}") from error
    except URLError as error:
        raise PluginStartError(f"Failed to download Laravel LSP binary: {error.reason}") from error
    finally:
        temporary_destination.unlink(missing_ok=True)


def cleanup_old_versions(storage_path: Path, active_version: str) -> None:
    if not storage_path.is_dir():
        return

    for path in storage_path.iterdir():
        if path.name == active_version:
            continue

        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def install_or_find_laravel_lsp(storage_path: Path) -> Path:
    release = fetch_latest_release()
    version = release.get("tag_name")
    if not isinstance(version, str) or not version:
        raise PluginStartError("Latest Laravel LSP release response did not include a tag name")

    asset_name = platform_asset_name(version)
    asset = find_release_asset(release, asset_name)
    download_url = asset.get("browser_download_url")
    if not isinstance(download_url, str) or not download_url:
        raise PluginStartError(f"Laravel LSP release asset {asset_name} did not include a download URL")

    binary_directory = storage_path / version
    binary_path = binary_directory / asset_name

    if binary_path.is_file():
        if sublime.platform() != "windows":
            binary_path.chmod(0o744)
        cleanup_old_versions(storage_path, version)
        return binary_path

    try:
        binary_directory.mkdir(parents=True, exist_ok=True)
        download_file(download_url, binary_path)
        if sublime.platform() != "windows":
            binary_path.chmod(0o744)
        cleanup_old_versions(storage_path, version)
        return binary_path
    except BaseException:
        shutil.rmtree(binary_directory, ignore_errors=True)
        raise


class LspLaravelPlugin(LspPlugin):
    @classmethod
    def on_pre_start_async(cls, context: OnPreStartContext) -> None:
        server_path = get_server_path_setting(context)
        if server_path == MANAGED_SERVER_PATH:
            server_path = str(install_or_find_laravel_lsp(cls.plugin_storage_path))

        context.variables["server_path"] = server_path


def plugin_loaded() -> None:
    LspLaravelPlugin.register()


def plugin_unloaded() -> None:
    LspLaravelPlugin.unregister()

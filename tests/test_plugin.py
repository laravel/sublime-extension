from __future__ import annotations

from pathlib import Path
from types import ModuleType
from types import SimpleNamespace
from unittest import mock
import importlib.util
import os
import sys
import tempfile
import unittest


PLUGIN_PATH = Path(__file__).resolve().parents[1] / "plugin.py"


class FakePluginStartError(Exception):
    pass


class FakeLspPlugin:
    plugin_storage_path = Path(tempfile.gettempdir()) / "LSP-Laravel-test"

    def __init_subclass__(cls) -> None:
        cls.plugin_storage_path = FakeLspPlugin.plugin_storage_path

    @classmethod
    def register(cls) -> None:
        pass

    @classmethod
    def unregister(cls) -> None:
        pass

    @classmethod
    def is_applicable_async(cls, context) -> bool:
        return True


class FakeWindowCommand:
    def __init__(self, window) -> None:
        self.window = window


class FakeWindow:
    def __init__(self) -> None:
        self.commands = []

    def run_command(self, command: str) -> None:
        self.commands.append(command)


class FakeSublime(ModuleType):
    def __init__(self) -> None:
        super().__init__("sublime")
        self._platform = "osx"
        self._arch = "arm64"
        self.status_messages = []
        self.error_messages = []

    def platform(self) -> str:
        return self._platform

    def arch(self) -> str:
        return self._arch

    def status_message(self, message: str) -> None:
        self.status_messages.append(message)

    def error_message(self, message: str) -> None:
        self.error_messages.append(message)

    def set_timeout_async(self, callback) -> None:
        callback()


def load_plugin() -> ModuleType:
    fake_sublime = FakeSublime()
    fake_sublime_plugin = ModuleType("sublime_plugin")
    fake_sublime_plugin.WindowCommand = FakeWindowCommand
    fake_lsp_package = ModuleType("LSP")
    fake_lsp_plugin = ModuleType("LSP.plugin")
    fake_lsp_plugin.IsApplicableContext = object
    fake_lsp_plugin.LspPlugin = FakeLspPlugin
    fake_lsp_plugin.OnPreStartContext = object
    fake_lsp_plugin.PluginStartError = FakePluginStartError

    with mock.patch.dict(
        sys.modules,
        {
            "sublime": fake_sublime,
            "sublime_plugin": fake_sublime_plugin,
            "LSP": fake_lsp_package,
            "LSP.plugin": fake_lsp_plugin,
        },
    ):
        spec = importlib.util.spec_from_file_location("lsp_laravel_plugin", PLUGIN_PATH)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class PlatformAssetNameTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = load_plugin()

    def test_detects_macos_arm64_asset(self) -> None:
        self.plugin.sublime._platform = "osx"
        self.plugin.sublime._arch = "arm64"

        self.assertEqual(
            self.plugin.platform_asset_name("v0.0.25"),
            "server-v0.0.25-arm64-darwin",
        )

    def test_detects_linux_x64_asset(self) -> None:
        self.plugin.sublime._platform = "linux"
        self.plugin.sublime._arch = "x64"

        self.assertEqual(
            self.plugin.platform_asset_name("v0.0.25"),
            "server-v0.0.25-x64-linux",
        )

    def test_detects_windows_x64_asset(self) -> None:
        self.plugin.sublime._platform = "windows"
        self.plugin.sublime._arch = "x64"

        self.assertEqual(
            self.plugin.platform_asset_name("v0.0.25"),
            "server-v0.0.25-x64-win32.exe",
        )

    def test_rejects_unsupported_architecture(self) -> None:
        self.plugin.sublime._arch = "x32"

        with self.assertRaises(FakePluginStartError):
            self.plugin.platform_asset_name("v0.0.25")


class ReleaseAssetTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = load_plugin()

    def test_finds_matching_release_asset(self) -> None:
        release = {
            "tag_name": "v0.0.25",
            "assets": [
                {"name": "other", "browser_download_url": "https://example.test/other"},
                {
                    "name": "server-v0.0.25-arm64-darwin",
                    "browser_download_url": "https://example.test/server",
                },
            ],
        }

        self.assertEqual(
            self.plugin.find_release_asset(release, "server-v0.0.25-arm64-darwin"),
            release["assets"][1],
        )

    def test_raises_for_missing_release_asset(self) -> None:
        with self.assertRaises(FakePluginStartError):
            self.plugin.find_release_asset({"tag_name": "v0.0.25", "assets": []}, "missing")


class StartupConfigurationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = load_plugin()

    def test_custom_server_path_bypasses_managed_install(self) -> None:
        context = SimpleNamespace(
            configuration=SimpleNamespace(root_settings={"server_path": "/usr/local/bin/laravel-lsp"}),
            variables={},
        )

        with mock.patch.object(self.plugin, "install_or_find_laravel_lsp") as install:
            self.plugin.LspLaravelPlugin.on_pre_start_async(context)

        install.assert_not_called()
        self.assertEqual(context.variables["server_path"], "/usr/local/bin/laravel-lsp")

    def test_auto_server_path_installs_managed_binary(self) -> None:
        context = SimpleNamespace(
            configuration=SimpleNamespace(root_settings={"server_path": "auto"}),
            variables={},
        )

        with mock.patch.object(
            self.plugin,
            "install_or_find_laravel_lsp",
            return_value=Path("/tmp/LSP-Laravel/v0.0.25/server"),
        ) as install:
            self.plugin.LspLaravelPlugin.on_pre_start_async(context)

        install.assert_called_once()
        self.assertEqual(context.variables["server_path"], "/tmp/LSP-Laravel/v0.0.25/server")

    def test_blank_server_path_uses_managed_install(self) -> None:
        context = SimpleNamespace(
            configuration=SimpleNamespace(root_settings={"server_path": "  "}),
            variables={},
        )

        with mock.patch.object(
            self.plugin,
            "install_or_find_laravel_lsp",
            return_value=Path("/tmp/LSP-Laravel/v0.0.25/server"),
        ) as install:
            self.plugin.LspLaravelPlugin.on_pre_start_async(context)

        install.assert_called_once()
        self.assertEqual(context.variables["server_path"], "/tmp/LSP-Laravel/v0.0.25/server")


class ApplicabilityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = load_plugin()

    def test_is_applicable_to_laravel_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project_path = Path(directory)
            (project_path / "artisan").touch()
            context = SimpleNamespace(
                workspace_folders=[SimpleNamespace(path=str(project_path))],
            )

            self.assertTrue(self.plugin.LspLaravelPlugin.is_applicable_async(context))

    def test_is_not_applicable_to_non_laravel_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            context = SimpleNamespace(
                workspace_folders=[SimpleNamespace(path=directory)],
            )

            self.assertFalse(self.plugin.LspLaravelPlugin.is_applicable_async(context))

    def test_is_not_applicable_without_workspace_folders(self) -> None:
        context = SimpleNamespace(workspace_folders=[])

        self.assertFalse(self.plugin.LspLaravelPlugin.is_applicable_async(context))


class ManagedUpdateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = load_plugin()

    def release(self, version: str) -> dict:
        asset_name = self.plugin.platform_asset_name(version)
        return {
            "tag_name": version,
            "assets": [
                {
                    "name": asset_name,
                    "browser_download_url": f"https://example.test/{asset_name}",
                },
            ],
        }

    def write_binary(self, storage_path: Path, version: str) -> Path:
        binary_path = storage_path / version / self.plugin.platform_asset_name(version)
        binary_path.parent.mkdir(parents=True, exist_ok=True)
        binary_path.write_text("server", encoding="utf-8")
        return binary_path

    def download(self, _url: str, destination: Path) -> None:
        destination.write_text("server", encoding="utf-8")

    def test_automatic_update_skips_fresh_check_when_local_binary_exists(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            binary_path = self.write_binary(storage_path, "v0.0.25")
            self.plugin.write_last_update_check_at(storage_path, 1000)

            with mock.patch.object(self.plugin.time, "time", return_value=1001):
                with mock.patch.object(self.plugin, "fetch_latest_release") as fetch:
                    self.assertEqual(
                        self.plugin.install_or_find_laravel_lsp(storage_path),
                        binary_path,
                    )

            fetch.assert_not_called()

    def test_automatic_update_fetches_when_no_local_binary_exists(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            self.plugin.write_last_update_check_at(storage_path, 1000)

            with mock.patch.object(self.plugin.time, "time", return_value=1001):
                with mock.patch.object(self.plugin, "fetch_latest_release", return_value=self.release("v0.0.25")) as fetch:
                    with mock.patch.object(self.plugin, "download_file", side_effect=self.download):
                        binary_path = self.plugin.install_or_find_laravel_lsp(storage_path)

            fetch.assert_called_once()
            self.assertEqual(binary_path.name, self.plugin.platform_asset_name("v0.0.25"))
            self.assertTrue(binary_path.is_file())

    def test_automatic_update_fetches_when_metadata_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            self.write_binary(storage_path, "v0.0.25")

            with mock.patch.object(self.plugin, "fetch_latest_release", return_value=self.release("v0.0.26")) as fetch:
                with mock.patch.object(self.plugin, "download_file", side_effect=self.download):
                    binary_path = self.plugin.install_or_find_laravel_lsp(storage_path)

            fetch.assert_called_once()
            self.assertEqual(binary_path.parent.name, "v0.0.26")

    def test_automatic_update_fetches_when_metadata_is_expired(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            self.write_binary(storage_path, "v0.0.25")
            self.plugin.write_last_update_check_at(storage_path, 1000)

            with mock.patch.object(self.plugin.time, "time", return_value=1000 + self.plugin.UPDATE_CHECK_INTERVAL_SECONDS):
                with mock.patch.object(self.plugin, "fetch_latest_release", return_value=self.release("v0.0.26")) as fetch:
                    with mock.patch.object(self.plugin, "download_file", side_effect=self.download):
                        binary_path = self.plugin.install_or_find_laravel_lsp(storage_path)

            fetch.assert_called_once()
            self.assertEqual(binary_path.parent.name, "v0.0.26")

    def test_automatic_update_falls_back_to_local_binary_after_failed_check(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            binary_path = self.write_binary(storage_path, "v0.0.25")

            with mock.patch.object(self.plugin.time, "time", return_value=2000):
                with mock.patch.object(
                    self.plugin,
                    "fetch_latest_release",
                    side_effect=FakePluginStartError("network failed"),
                ):
                    self.assertEqual(self.plugin.install_or_find_laravel_lsp(storage_path), binary_path)

            self.assertEqual(self.plugin.read_last_update_check_at(storage_path), 2000)

    def test_manual_update_forces_fetch_when_metadata_is_fresh(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            self.write_binary(storage_path, "v0.0.25")
            self.plugin.write_last_update_check_at(storage_path, 1000)

            with mock.patch.object(self.plugin.time, "time", return_value=1001):
                with mock.patch.object(self.plugin, "fetch_latest_release", return_value=self.release("v0.0.26")) as fetch:
                    with mock.patch.object(self.plugin, "download_file", side_effect=self.download):
                        binary_path = self.plugin.install_or_find_laravel_lsp(storage_path, force_update=True)

            fetch.assert_called_once()
            self.assertEqual(binary_path.parent.name, "v0.0.26")

    def test_newest_local_binary_uses_directory_mtime(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            old_binary = self.write_binary(storage_path, "v0.0.24")
            new_binary = self.write_binary(storage_path, "v0.0.25")
            os.utime(old_binary.parent, (1000, 1000))
            os.utime(new_binary.parent, (2000, 2000))

            self.assertEqual(self.plugin.find_latest_local_laravel_lsp(storage_path), new_binary)


class ManualUpdateCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = load_plugin()

    def test_manual_update_restarts_lsp_server_after_success(self) -> None:
        window = FakeWindow()
        command = self.plugin.LspLaravelUpdateServerCommand(window)

        with mock.patch.object(
            self.plugin,
            "install_or_find_laravel_lsp",
            return_value=Path("/tmp/LSP-Laravel/v0.0.25/server"),
        ) as install:
            command.run()

        install.assert_called_once_with(self.plugin.LspLaravelPlugin.plugin_storage_path, force_update=True)
        self.assertEqual(window.commands, ["lsp_restart_server"])
        self.assertEqual(self.plugin.sublime.error_messages, [])


class CleanupOldVersionsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = load_plugin()

    def test_cleanup_keeps_only_active_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage_path = Path(directory)
            active = storage_path / "v0.0.25"
            old = storage_path / "v0.0.24"
            old_file = storage_path / "orphan"
            active.mkdir()
            old.mkdir()
            old_file.write_text("old", encoding="utf-8")
            self.plugin.write_last_update_check_at(storage_path, 1000)

            self.plugin.cleanup_old_versions(storage_path, "v0.0.25")

            self.assertTrue(active.exists())
            self.assertFalse(old.exists())
            self.assertFalse(old_file.exists())
            self.assertTrue((storage_path / self.plugin.UPDATE_METADATA_FILE).is_file())


if __name__ == "__main__":
    unittest.main()

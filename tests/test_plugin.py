from __future__ import annotations

from pathlib import Path
from types import ModuleType
from types import SimpleNamespace
from unittest import mock
import importlib.util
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


class FakeSublime(ModuleType):
    def __init__(self) -> None:
        super().__init__("sublime")
        self._platform = "osx"
        self._arch = "arm64"

    def platform(self) -> str:
        return self._platform

    def arch(self) -> str:
        return self._arch


def load_plugin() -> ModuleType:
    fake_sublime = FakeSublime()
    fake_lsp_package = ModuleType("LSP")
    fake_lsp_plugin = ModuleType("LSP.plugin")
    fake_lsp_plugin.LspPlugin = FakeLspPlugin
    fake_lsp_plugin.OnPreStartContext = object
    fake_lsp_plugin.PluginStartError = FakePluginStartError

    with mock.patch.dict(
        sys.modules,
        {
            "sublime": fake_sublime,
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

            self.plugin.cleanup_old_versions(storage_path, "v0.0.25")

            self.assertTrue(active.exists())
            self.assertFalse(old.exists())
            self.assertFalse(old_file.exists())


if __name__ == "__main__":
    unittest.main()

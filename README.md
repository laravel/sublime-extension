# Laravel Sublime Text Extension

The Laravel Sublime Text extension integrates the [Laravel LSP](https://github.com/laravel/lsp) server with Sublime Text, providing completions, hover information, diagnostics, links, and code actions for your PHP and Blade files.

## Installation

Install the `LSP` package from Package Control, then search for "LSP-Laravel" and select **Install**.

For Blade files, also install the `Laravel Blade` package from Package Control.

## Configuration

No configuration is required by default. The extension automatically downloads the latest standalone Laravel LSP server binary and starts it for PHP and Blade files. The following platforms are supported:

- macOS arm64 and x64
- Linux arm64 and x64
- Windows x64

### Initialization Options

To pass initialization options directly to the Laravel LSP server, open **Preferences → Package Settings → LSP → Servers → LSP-Laravel** and configure `initialization_options`:

```json
{
  "initialization_options": {
    "phpEnvironment": "sail"
  }
}
```

For the full list of available configuration options, see the [Laravel LSP repository](https://github.com/laravel/lsp).

## Force-Updating the Laravel LSP

The extension checks for Laravel LSP updates at most once every two hours. To force an update check without waiting, run `LSP-Laravel: Update Laravel LSP Server` from the command palette.

The extension will immediately check for the latest `laravel/lsp` release, download it if a newer version is available, and restart the language server.

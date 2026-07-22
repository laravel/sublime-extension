# LSP-Laravel

Sublime Text helper package for Laravel LSP.

## Installation

Install the `LSP` package from Package Control.

For Blade files, install the `Laravel Blade` package from Package Control. This package activates Laravel LSP for the `text.html.blade` scope provided by that syntax package.

For local development, clone or symlink this directory into Sublime Text's `Packages` directory as `LSP-Laravel`. The package name matters because Sublime LSP derives the session name and settings filename from the installed package directory.

## Configuration

No configuration is required by default. The package checks the latest `laravel/lsp` GitHub release at most once every 2 hours, downloads the matching standalone Laravel LSP binary, and starts it for PHP and Blade files. Laravel LSP server defaults are used unless you explicitly add `initialization_options`.

Open package settings from **Preferences → Package Settings → LSP → Servers → LSP-Laravel**.

### LSP Server

Downloaded LSP server binaries are stored in Sublime Text package storage under `LSP-Laravel`. Old managed versions are removed after a newer version is installed.

To check for updates immediately, run `LSP-Laravel: Update Laravel LSP Server` from the Command Palette.

Supported standalone binaries:

- macOS arm64 and x64
- Linux arm64 and x64
- Windows x64

To use a local or custom Laravel LSP server instead, set `server_path`:

```json
{
  "server_path": "/path/to/laravel-lsp"
}
```

To override Laravel LSP options, add `initialization_options`:

```json
{
  "initialization_options": {
    "routeCompletion": false,
    "phpEnvironment": "sail",
    "phpCommand": ["./vendor/bin/sail", "php"]
  }
}
```

Project-specific overrides can be added to a `.sublime-project` file:

```json
{
  "folders": [
    {
      "path": "."
    }
  ],
  "settings": {
    "LSP": {
      "LSP-Laravel": {
        "initialization_options": {
          "phpEnvironment": "sail"
        }
      }
    }
  }
}
```

### Recommended setting

Laravel LSP provides document links for framework-specific strings such as Inertia pages, views, route references, middleware aliases, translations, and configuration keys. Sublime's `LSP` package does not underline these links by default.

To make clickable Laravel strings immediately visible, open **Preferences → Package Settings → LSP → Settings** and add this global LSP setting:

```json
{
  "link_highlight_style": "underline"
}
```

This setting applies to document links from every language server. Hover an underlined string to follow its link, or place the caret inside it and run `LSP: Follow Link` from the Command Palette.

## Requirements

- Sublime Text 4
- The `LSP` package
- A Laravel project opened as a Sublime folder
- PHP and Composer available to the Laravel project as required by Laravel LSP

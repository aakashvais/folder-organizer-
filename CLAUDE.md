# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Folder Organizer** is a Windows-only desktop application (Python 3.10+, tkinter/ttkbootstrap) that organizes files by type and/or date into a folder hierarchy. It is a single-file application (`file_organizer.py`, ~2200 lines).

## Running the Application

```bash
# With modern dark theme UI
pip install ttkbootstrap
python file_organizer.py

# Without ttkbootstrap (falls back to default tkinter)
python file_organizer.py
```

No build step, no tests, no linter configured. The app has zero required dependencies beyond Python 3.10+ stdlib.

## Architecture

Single-file architecture (`file_organizer.py`) with these classes:

- **FileOrganizer** — Core logic: file scanning (`os.scandir`), category detection via `EXTENSION_CATEGORIES` dict, date extraction, duplicate handling
- **BackupManager** — JSON-based backup/restore of file moves
- **Tooltip** / **CollapsibleSection** — Reusable UI widgets (work with or without ttkbootstrap)
- **FileOrganizerApp** — Main GUI application, uses threading + `queue.Queue` for non-blocking operations

Data structures use **dataclasses** (`FileMove`, `FolderMove`, `SkippedFile`, `OrganizeResult`, `BackupInfo`, `ScanOptions`) and **enums** (`SortMode`, `SkipReason`).

## Code Conventions

- **`_bootstyle()`** helper — wraps ttkbootstrap style kwargs; returns empty dict when ttkbootstrap is unavailable. All themed widget creation must use this.
- **`_icon()`** helper — returns Unicode icon or text alternative based on accessibility mode. Use `ICONS` dict for icon definitions.
- **Background work** — use `_run_in_thread()` which spawns a thread and polls `_task_queue` via `after()` for UI updates. Never update tkinter widgets from background threads directly.
- **Progress callbacks** — batch updates at 50-100ms intervals for performance.
- **Paths** — use `pathlib.Path` throughout, not string manipulation.

## Common Modification Patterns

### Adding a new file category
Add extensions to `EXTENSION_CATEGORIES` dict (key: extension with dot, value: category name). The category name becomes the destination folder name.

### Adding a new user option
1. Add `tk.BooleanVar` in `FileOrganizerApp.__init__`
2. Add checkbox in `_create_options_section`
3. Add field to `ScanOptions` dataclass
4. Wire it in `_get_scan_options`
5. Handle in `FileOrganizer.scan_files`

### Adding UI sections
1. Create `_create_*_section` method in `FileOrganizerApp`
2. Call it from `_create_widgets`
3. Use `_bootstyle()` for conditional theming

## MCP Server (Claude Integration)

`mcp_server.py` exposes the core organizer as an MCP server with 4 tools: `scan_folder`, `organize_folder`, `list_backups`, `restore_backup`. It imports directly from `file_organizer.py` — no changes to the main file are needed. The server uses stdio transport and `FastMCP` from the official `mcp` SDK.

**Install dependency:**
```bash
pip install "mcp[cli]"
```

### Claude Code CLI

Register the server (user scope, saved to `~/.claude.json`):
```bash
claude mcp add --transport stdio folder-organizer -- python C:\folder-organizer-main\mcp_server.py
```

The 4 tools then appear in any Claude Code session. Verify with:
```bash
claude mcp list
```

For project-scoped setup (so collaborators get the server automatically), create `.mcp.json` in the project root:
```json
{
  "mcpServers": {
    "folder-organizer": {
      "command": "python",
      "args": ["C:\\folder-organizer-main\\mcp_server.py"]
    }
  }
}
```

### Claude Desktop

Add to `%APPDATA%\Claude\claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "folder-organizer": {
      "command": "python",
      "args": ["C:\\folder-organizer-main\\mcp_server.py"]
    }
  }
}
```

Then restart Claude Desktop.

## Platform Notes

- Uses Windows-specific APIs: `ctypes` for file attributes (`FILE_ATTRIBUTE_HIDDEN`, `FILE_ATTRIBUTE_SYSTEM`), `os.path.getctime()` for creation dates
- `MAX_PATH_LENGTH = 260` — warns when destination paths would exceed this
- `SYSTEM_FOLDERS` set — triggers warning when user selects protected directories

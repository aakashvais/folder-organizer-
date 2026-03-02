"""MCP server exposing Folder Organizer tools for Claude Desktop."""

import sys
from pathlib import Path

# Ensure file_organizer is importable from the same directory
sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.fastmcp import FastMCP

from file_organizer import (
    BackupManager,
    FileOrganizer,
    ScanOptions,
    SortMode,
    delete_empty_folders,
)

mcp = FastMCP("folder-organizer")

MODE_MAP = {
    "by-type": SortMode.BY_TYPE,
    "by-date": SortMode.BY_DATE,
    "by-type-and-date": SortMode.BY_BOTH,
}


@mcp.tool()
def scan_folder(
    folder_path: str,
    mode: str = "by-type-and-date",
    include_hidden: bool = False,
    include_symlinks: bool = False,
    flatten_folders: bool = False,
    preserve_folders: bool = False,
) -> str:
    """Preview how files would be organized without moving anything.

    Scans a folder and returns planned moves grouped by destination category.

    Args:
        folder_path: Absolute path to the folder to scan.
        mode: Organization mode — "by-type", "by-date", or "by-type-and-date".
        include_hidden: Include hidden files in the scan.
        include_symlinks: Include symlinks/shortcuts in the scan.
        flatten_folders: Ignore subfolder structure and sort all files individually.
        preserve_folders: Move folders as units instead of individual files (only works with by-date mode).
    """
    sort_mode = MODE_MAP.get(mode)
    if sort_mode is None:
        return f"Invalid mode '{mode}'. Use: by-type, by-date, or by-type-and-date"

    folder = Path(folder_path)
    if not folder.is_dir():
        return f"Folder not found: {folder_path}"

    options = ScanOptions(
        include_hidden=include_hidden,
        include_symlinks=include_symlinks,
        flatten_folders=flatten_folders,
        preserve_folders=preserve_folders,
    )
    organizer = FileOrganizer(folder_path, sort_mode, options)
    planned_moves, skipped_files, planned_folder_moves, folders_detected = (
        organizer.scan_files()
    )

    # Build summary
    lines = [f"Scan results for: {folder_path}", f"Mode: {mode}", ""]

    # Group moves by category
    if planned_moves:
        categories: dict[str, list] = {}
        for move in planned_moves:
            categories.setdefault(move.category, []).append(move)

        lines.append(f"Files to move: {len(planned_moves)}")
        lines.append("")
        for category, moves in sorted(categories.items()):
            lines.append(f"  {category} ({len(moves)} files):")
            for move in moves[:10]:
                lines.append(f"    {move.source.name} -> {move.destination}")
            if len(moves) > 10:
                lines.append(f"    ... and {len(moves) - 10} more")
            lines.append("")
    else:
        lines.append("No files to move.")
        lines.append("")

    # Folder moves
    if planned_folder_moves:
        lines.append(f"Folders to move: {len(planned_folder_moves)}")
        for fm in planned_folder_moves:
            lines.append(
                f"  {fm.source.name} ({fm.file_count} files) -> {fm.destination}"
            )
        lines.append("")

    # Skipped files
    if skipped_files:
        lines.append(f"Skipped: {len(skipped_files)}")
        for sf in skipped_files[:10]:
            detail = f" — {sf.details}" if sf.details else ""
            lines.append(f"  {sf.path.name}: {sf.reason.value}{detail}")
        if len(skipped_files) > 10:
            lines.append(f"  ... and {len(skipped_files) - 10} more")
        lines.append("")

    if folders_detected and not preserve_folders and not flatten_folders:
        lines.append(
            "Note: Subfolders were detected. Use flatten_folders=True to sort "
            "their contents, or preserve_folders=True to move them as units."
        )

    return "\n".join(lines)


@mcp.tool()
def organize_folder(
    folder_path: str,
    mode: str = "by-type-and-date",
    include_hidden: bool = False,
    include_symlinks: bool = False,
    flatten_folders: bool = False,
    preserve_folders: bool = False,
    delete_empty: bool = False,
) -> str:
    """Organize files in a folder by moving them into categorized subfolders.

    This MOVES files. Use scan_folder first to preview changes.

    Args:
        folder_path: Absolute path to the folder to organize.
        mode: Organization mode — "by-type", "by-date", or "by-type-and-date".
        include_hidden: Include hidden files.
        include_symlinks: Include symlinks/shortcuts.
        flatten_folders: Ignore subfolder structure and sort all files individually.
        preserve_folders: Move folders as units (only works with by-date mode).
        delete_empty: Delete empty folders after organizing.
    """
    sort_mode = MODE_MAP.get(mode)
    if sort_mode is None:
        return f"Invalid mode '{mode}'. Use: by-type, by-date, or by-type-and-date"

    folder = Path(folder_path)
    if not folder.is_dir():
        return f"Folder not found: {folder_path}"

    options = ScanOptions(
        include_hidden=include_hidden,
        include_symlinks=include_symlinks,
        flatten_folders=flatten_folders,
        preserve_folders=preserve_folders,
    )
    organizer = FileOrganizer(folder_path, sort_mode, options)
    planned_moves, skipped_files, planned_folder_moves, _ = organizer.scan_files()

    if not planned_moves and not planned_folder_moves:
        return "No files to organize."

    result = organizer.execute_moves(planned_moves, planned_folder_moves)

    # Save backup
    all_move_log = result.move_log + result.folder_move_log
    backup_path = None
    if all_move_log:
        backup_path = BackupManager.save_backup(
            folder_path, all_move_log, sort_mode.value, result.skipped_files
        )

    # Delete empty folders if requested
    deleted_folders = 0
    if delete_empty:
        deleted_folders = delete_empty_folders(folder)

    # Build summary
    lines = [f"Organization complete: {folder_path}", ""]
    lines.append(f"Files moved: {result.moved}")
    if result.folders_moved:
        lines.append(f"Folders moved: {result.folders_moved}")
    lines.append(f"Skipped: {result.skipped}")
    lines.append(f"Errors: {result.errors}")
    if deleted_folders:
        lines.append(f"Empty folders deleted: {deleted_folders}")
    if backup_path:
        lines.append(f"Backup saved: {backup_path}")

    if result.error_messages:
        lines.append("")
        lines.append("Errors:")
        for err in result.error_messages[:10]:
            lines.append(f"  {err}")
        if len(result.error_messages) > 10:
            lines.append(f"  ... and {len(result.error_messages) - 10} more")

    return "\n".join(lines)


@mcp.tool()
def list_backups() -> str:
    """List all available backups that can be restored.

    Shows timestamp, source folder, and file count for each backup.
    Use the index number with restore_backup to restore.
    """
    backups = BackupManager.list_backups()

    if not backups:
        return "No backups found."

    lines = ["Available backups:", ""]
    for i, backup in enumerate(backups, 1):
        lines.append(
            f"  {i}. {backup.timestamp.strftime('%Y-%m-%d %H:%M:%S')} — "
            f"{backup.source_folder} ({backup.file_count} files)"
        )

    lines.append("")
    lines.append("Use restore_backup with the index number to restore.")
    return "\n".join(lines)


@mcp.tool()
def restore_backup(backup_index: int) -> str:
    """Restore files to their original locations from a backup.

    Args:
        backup_index: 1-based index from list_backups output.
    """
    backups = BackupManager.list_backups()

    if not backups:
        return "No backups found."

    if backup_index < 1 or backup_index > len(backups):
        return f"Invalid index {backup_index}. Use list_backups to see available backups (1-{len(backups)})."

    backup_info = backups[backup_index - 1]
    backup_data = BackupManager.load_backup(backup_info.filepath)
    result = BackupManager.execute_restore(backup_data)

    lines = [
        f"Restore complete from backup {backup_index}:",
        f"  Source folder: {backup_info.source_folder}",
        f"  Files restored: {result.moved}",
        f"  Skipped: {result.skipped}",
        f"  Errors: {result.errors}",
    ]

    if result.error_messages:
        lines.append("")
        lines.append("Errors:")
        for err in result.error_messages[:10]:
            lines.append(f"  {err}")
        if len(result.error_messages) > 10:
            lines.append(f"  ... and {len(result.error_messages) - 10} more")

    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run(transport="stdio")

# Terminal Disk Explorer

Run `./explorer.py --read-only` in a Linux terminal. Python 3.8+ with curses is required. Omit `--read-only` to enable removal. Use `--disks` to start at the mount selector.

| Control | Action |
| --- | --- |
| ↑ / ↓ or j / k | Select an entry |
| Enter or click disclosure arrow | Expand or collapse |
| c | Collapse all folders, clear search, and return to the root |
| / | Find scanned paths as you type. Use ↑/↓ to select matches, Enter to keep results, and Esc to cancel editing or clear the filter |
| a / s / h | Switch size mode, sibling sort or hidden visibility |
| D / o / r | Select a mount, open a directory or refresh |
| t / X | Review Trash or permanent removal |
| ? / q | Show controls or quit |

With an explicit directory argument, scanning stays within the selected mount and counts hidden entries even when hidden from view. Content counts regular file lengths per name. Allocation includes directory metadata and credits each hard-linked inode to its first encountered name. Shared blocks, snapshots and compression affect reclaimable space. Percentages use the current known root total. Read errors and skipped mounts mark totals incomplete.

Trash uses GIO. Restore through your desktop Trash interface. Trashed items usually occupy space until emptied. Permanent removal has no application undo. Directory removal may partially succeed before an error. The app refreshes after either operation. Identity checks reduce stale-selection mistakes. Path-based operations can race with concurrent directory changes.

Run tests with `python3 -m unittest discover -s tests`. Run `npm pack` to create a local package, then install its tarball with npm. The installed command is `disk-explorer`. On Arch, run `makepkg` in the project directory to build the local package.

At 80 columns and 23 rows the dashboard shows live system information beside the tree. In smaller windows, press `i` for system readings. Press `i` for the scrollable system overview and again to return. Use `--no-motion` to disable scan animation and folder reveals.

### Test on your own Linux PC

Open a terminal in the directory containing `explorer.py` and run
`python3 explorer.py --read-only "$HOME"`. The tree scans that directory. Press
`i` to inspect hardware, block devices, graphics drivers, network counters,
power, temperature and mounted filesystems. Use Page Down to browse the report.
Values come from the running Linux system. Containers and virtual machines
expose their own view, so launch from your desktop terminal to inspect the PC.
Unavailable sensors are identified in the report. Folder, document and link
icons use your terminal's Unicode font.

### Browse the whole PC

Run `python3 explorer.py` (or use `--system`) to start at Linux's filesystem root and include mounted storage. Use `--system --read-only` for inspection alone. The scanner skips virtual and memory-backed mounts, reports unreadable entries, and avoids repeated directory identities. Account permissions apply. Whole-system scans can take time and memory on large disks.

Select a regular file and press **v** for a text or hexadecimal preview (first 64 KiB). Press **Esc** to return. Once scanning finishes, **t** moves the selected item to Trash and **X** permanently removes it after typed confirmation. Removing a directory includes its contents. The browsing root, mount points and directories containing mounts are protected.

Press Enter on a directory labeled as an excluded mount to browse its names one level at a time. This read-only listing stays outside disk usage totals. Left goes to its parent and Esc returns to the disk tree. “Access denied by Linux” means the current user cannot read that entry. “Some entries excluded” means a folder total covers only the scanned contents.

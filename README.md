# EraseDisk

EraseDisk is an interactive Linux terminal app for finding what takes up disk space. Browse your filesystem, search scanned paths, preview files, and remove selected items. A live system dashboard sits alongside the file tree.

## Terminal interface

This annotated preview uses example values. The running app scans your actual filesystem and reads live system metrics.

```text
 ◆ EraseDisk / Whole system / Read only
 Browsing /
 Scan finished · partial totals

 ╭─ File tree ───────────────────────╮    ╭─ System ───────────────────╮
 │ Name              Allocated Share │    │ CPU      12%  ━━━┄┄┄┄┄┄┄  │
 │ ▾ 📂 /              50.3 GiB 100% │    │ Memory   58%  ━━━━━━┄┄┄┄   │
 │   ▸ 📁 usr          19.6 GiB  39% │    ╰────────────────────────────╯
 │   ▸ 📁 home         13.5 GiB  27% │    Disk space    Selection
 │   ▸ 📁 var           1.3 GiB   3% │    Runtime       Help
 ╰───────────────────────────────────╯
 Selected  /home
 ? All controls   q Quit
```

## Quick start

You need Linux, Python 3.8 or later with curses, and an interactive terminal. GIO (`gio`) is needed for moving items to your desktop Trash.

```bash
git clone https://github.com/santhoshdodo2721/EraseDisk.git
cd EraseDisk
python3 explorer.py --read-only
```

With no directory argument, EraseDisk starts at `/` and scans mounted storage that your account can access. Sizes update as the scan progresses.

| Command | Opens |
| --- | --- |
| `python3 explorer.py --read-only "$HOME"` | Your home folder with removal disabled |
| `python3 explorer.py` | The whole-system tree with removal enabled |
| `python3 explorer.py --disks` | The mounted-filesystem selector |
| `python3 explorer.py --no-motion` | The whole-system tree with animations disabled |

## Browse, search, and inspect

| Key | Action |
| --- | --- |
| **↑ / ↓** or **j / k** | Move through tree entries |
| **Enter** | Expand or collapse a folder, or preview a regular file |
| **v** | Preview up to 64 KiB as text or hexadecimal |
| **/** | Search scanned paths, including collapsed folders. Use **↑ / ↓** to select matches and **Enter** to keep the filter |
| **Esc** | Leave a preview, cancel editing Find, or clear an active filter |
| **c** | Collapse every folder, clear Find, and select the root |
| **s** / **a** / **h** | Switch sort order, size mode, or dotfile visibility |
| **D** / **o** / **r** | Browse mounts, open a directory by path, or rescan |
| **i** | Open EraseDisk Fastfetch |
| **?** / **q** | Open keyboard help or quit |

Press **i** for **EraseDisk Fastfetch**, the built-in animated system dashboard. It reads Linux metrics directly. Use **← / →** or **1–5** to switch between **Overview**, **Hardware**, **Storage**, **Network**, and **Power**. Use **↑ / ↓** or **Page Up / Page Down** to scroll. The main tree shows a system sidebar when the terminal has at least 80 columns and 23 rows. Sensor readings depend on what Linux exposes.

## Remove files or folders

Once scanning finishes, select an item and choose an action.

- **t** shows a confirmation. Type `TRASH` to move the item to desktop Trash using GIO. Restore it from your desktop Trash if needed.
- **X** shows a confirmation. Type `DELETE` to permanently remove the item. Deleting a directory includes its contents and has no undo in EraseDisk.

Both confirmations show the selected path. The browsing root, mount points, and directories containing mounts are protected. The tree refreshes after an attempted operation.

## Read the size and scan columns

- **Allocated** measures disk blocks and counts hard-linked storage once. **Content** measures regular file lengths. **Share** shows the item's portion of the scanned root total.
- A **partial total** covers the entries the scanner could measure. **Access denied by Linux** means your account lacks access. You can still expand a parent with readable children.
- Virtual and memory-backed mounts such as `/proc` and `/sys` stay outside disk totals. Press **Enter** on an excluded mount to browse its names in read-only mode.
- When you pass an explicit directory, scanning stays on its filesystem. Press **D** to browse other mounts. Snapshots, compression, and shared blocks can affect how much space removal frees.

## Build packages and run tests

Run `python3 -m unittest discover -s tests` to run the test suite. Use `npm pack` to create a local npm tarball or `makepkg` on Arch Linux to build a local package. Both packages provide the `disk-explorer` command.

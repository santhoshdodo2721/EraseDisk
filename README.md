# EraseDisk

EraseDisk is an interactive Linux terminal app for finding what takes up disk space. Browse your filesystem, search scanned paths, preview files, and remove selected items. A live system dashboard sits alongside the file tree.

## Terminal interface

![EraseDisk demo showing the Linux root tree with icons, allocated sizes, share bars, and scan notes](docs/erasedisk-demo.png)

This demo capture shows an earlier build of the whole-system tree. The current release has the compact EraseDisk header, blinking robot, and **EraseDisk Fastfetch** dashboard. Values come from the computer running the app.

## Install with npm

Requires Linux, npm, and Python 3.8 or later with curses. Moving files to desktop Trash also requires GIO (`gio`).

```bash
npm install erasedisk
npm exec -- EraseDisk --read-only
```

Run these commands from the folder where you want to install the package. Reuse `npm exec -- EraseDisk` from that folder to launch with file removal enabled. With no directory argument, EraseDisk opens at `/`.

To type `EraseDisk` directly from any directory, install it globally instead:

```bash
npm install -g erasedisk
EraseDisk --read-only
```

The public npm package is `erasedisk`. The scoped name `@santhoshdodo2721/erasedisk` is hosted on GitHub Packages and returns a 404 when requested from npmjs.org. Use `npm install erasedisk@0.1.1` to install that specific public release.

[EraseDisk on npm](https://www.npmjs.com/package/erasedisk)

## Run from source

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

Run `./configure` from the cloned repository to link `EraseDisk` into `~/.local/bin`. With that directory on your PATH, you can launch it from anywhere.

On Arch Linux, run `makepkg -si` from the repository to install the native package and launch it with `EraseDisk`.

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

- **t** opens a Yes/No dialog to move the selected item to desktop Trash using GIO. Restore it from your desktop Trash if needed.
- **Delete** or **X** opens a Yes/No dialog for permanent removal. Deleting a directory includes its contents and has no undo in EraseDisk.

Review the path in the dialog. Use **← / →** and **Enter** or press **y** or **n**. **No** is selected by default, and **Esc** cancels. The tree updates in place after a successful operation. The browsing root, mount points, and directories containing mounts are protected.

## Read the size and scan columns

- **Allocated** measures disk blocks and counts hard-linked storage once. **Content** measures regular file lengths. **Share** shows the item's portion of the scanned root total.
- A **partial total** covers the entries the scanner could measure. **Access denied by Linux** means your account lacks access. You can still expand a parent with readable children.
- Virtual and memory-backed mounts such as `/proc` and `/sys` stay outside disk totals. Press **Enter** on an excluded mount to browse its names in read-only mode.
- When you pass an explicit directory, scanning stays on its filesystem. Press **D** to browse other mounts. Snapshots, compression, and shared blocks can affect how much space removal frees.

## Common workflows

### Find a large file and inspect it

1. Start with `python3 explorer.py --read-only "$HOME"`.
2. Expand a directory with **Enter**, or press **/** and type part of its path.
3. Move with **↑ / ↓**. In Find, press **Enter** to keep the selected result and filter.
4. Select a regular file and press **v**. Scroll with **↑ / ↓** or **Page Up / Page Down**, then press **Esc** to return.
5. Press **c** to clear Find, collapse the tree, and return to its root.

### Inspect another drive

Press **D**, select a mount, and press **Enter**. Press **o** to enter a directory path directly. Press **r** to reread the active directory, mount list, and storage capacity from disk. Use it after connecting a drive or changing files outside EraseDisk. The mount selector lists filesystems already mounted by Linux.

### Review your machine

Press **i** and use **1–5** or **← / →** to switch views.

| View | What you can inspect |
| --- | --- |
| Overview | Live CPU and memory gauges, CPU history, machine details, disk space, and power summary |
| Hardware | Machine model, processor, firmware, and graphics adapters |
| Storage | Block devices and filesystem mount points |
| Network | Interface state and cumulative received and sent bytes |
| Power | Battery, power supply, and temperature readings Linux exposes |

### Troubleshooting

| What you see | What to do |
| --- | --- |
| The file list is still filling in | Browse while the scan runs. Search covers entries discovered so far. Removal becomes available after the scan finishes |
| A folder says **Some entries excluded** | Expand it to browse readable entries. Its total covers only scanned contents |
| A mount has a dash in the size column | Press **Enter** to browse its directory names outside disk accounting. Press **←** for the parent or **Esc** to return |
| Trash reports an error | Check that `gio` is installed and the filesystem supports Trash. The app reports the failure. Press **r** to refresh |
| The sidebar is hidden | Widen the terminal or press **i** for the full Fastfetch screen |
| The animation is distracting | Pass `--no-motion` at launch |

## Build packages and run tests

Run `python3 -m unittest discover -s tests` to run the test suite. Use `npm pack` to create a local npm tarball or `makepkg` on Arch Linux to build a local package. Both packages provide the `EraseDisk` command.

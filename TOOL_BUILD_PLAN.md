# Terminal Disk Explorer — Build Plan

Status: planning only. No application has been implemented or published.

The product name, npm package name, command name, repository, and license remain to be chosen. Commands below use `disk-explorer` as a placeholder; name availability has not been checked.

## 1. What we are building

A Linux terminal application for exploring files, understanding disk usage, and removing unwanted files or folders. Users can expand a folder tree with the mouse or keyboard, inspect sizes including hidden files, and choose between moving an item to Trash and permanently deleting it.

The application runs locally on the user's machine. It does not require a browser, server, account, cloud service, database, or Docker to operate.

Initial platform: Linux, with Arch Linux packaging through the AUR and JavaScript distribution through npm. Publishing on npm does not imply Windows or macOS support. Those platforms require separate filesystem, Trash, and terminal validation before we advertise support.

## 2. First-release scope

| Capability | Planned behavior |
| --- | --- |
| Disk overview | List mounted filesystems with capacity, used, available, and filesystem type where available. |
| Folder tree | Expand and collapse directories using mouse clicks or keyboard controls. |
| Hidden files | Include dotfiles and hidden directories by default; offer a visibility toggle that does not change scan totals. |
| Size information | Show file content size and allocated disk usage as separate modes; aggregate directory totals. |
| Progressive scanning | Show results and progress while scanning; label unfinished and incomplete totals. |
| Details | Show full path, type, modification time, permissions, and known file/directory counts. |
| Sorting | Sort siblings by size or name. |
| Search | Search names and paths in the scanned tree, including collapsed folders. Indicate when the scan is incomplete. |
| Trash | Move one selected file or directory to the system Trash after confirmation. |
| Permanent deletion | Remove one selected file or directory after explicit typed confirmation. |
| Refresh | Rescan on demand and after file operations. |
| Help | Display keyboard controls and explanations of size accounting. |
| Read-only mode | Disable all file-changing actions. |

Multi-selection, moving, renaming, duplicate detection, automatic cleanup, historical growth tracking, and project/app grouping are later features. The first release should finish the explorer and its two removal actions before adding those capabilities.

## 3. User flow

```text
Launch with an optional directory
    → Open the current directory or requested directory
    → Show filesystem capacity and start scanning
    → Browse progressively populated results
    → Select a file or folder
        → Inspect details
        → Expand/collapse a folder
        → Choose Move to Trash
            → Review full path and known contents
            → Confirm or cancel
        → Choose Permanently Delete
            → Review full path and known contents
            → Type DELETE or cancel
    → Show operation result
    → Rescan affected information and update disk capacity
```

A disk selector allows switching the scan root to another mounted filesystem. A path input allows opening another directory. Changing roots cancels the previous scan and discards stale worker updates.

### Planned commands

```sh
disk-explorer                      # Browse the current directory
disk-explorer ~/Downloads          # Browse a specific directory
disk-explorer --disks               # Start on the disk selector
disk-explorer --read-only /home     # Browse with removal disabled
disk-explorer --help
disk-explorer --version
```

Non-interactive output is outside the first release. When no interactive terminal is available, show a useful message rather than emitting terminal control sequences.

### Interface layout

```text
 TOOL NAME                             /home/user
 Filesystem: /home   Capacity: …   Used: …   Available: …

 NAME                               SIZE       SHARE
 ▾ Projects                         …          …
   ▾ my-app                         …          …
     ▸ node_modules                 …          …
     ▸ dist                         …          …
       package.json                 …          …
 ▸ Downloads                        …          …
 ▸ .cache                           …          …

 Selected: /home/user/Projects/my-app
 Directory • Known files: … • Scan: complete/incomplete

 [Move to Trash] [Permanently Delete] [Refresh]
 ↑↓ Navigate  Enter Expand  / Search  D Disks  ? Help
```

Click a row to select it; click its disclosure arrow to expand or collapse. All essential actions must also work without a mouse. The layout must adapt to resizing and provide a useful compact mode for small terminals.

## 4. Technology choices

These are proposed implementation choices, not dependencies already installed in this workspace.

| Layer | Choice | Why |
| --- | --- | --- |
| Language | TypeScript | Explicit file-tree, scan-event, and operation types; easier maintenance. |
| Runtime | Node.js 24 or newer supported release | Natural npm distribution and built-in filesystem/process APIs. Validate the minimum supported version in CI. |
| Terminal UI | Terminal Kit | Keyboard and mouse input, screen buffers, widgets, and terminal rendering. Validate compatibility in the first prototype. |
| CLI arguments | Node `util.parseArgs` | Small option set without another runtime dependency. |
| Filesystem access | Node `fs/promises` | Directory traversal, `lstat`, metadata, and `statfs`. |
| Background scanning | Node `worker_threads` | Isolate scan state and aggregation from UI rendering. |
| Disk discovery | Linux `/proc/self/mountinfo` plus `statfs` | Discover mount points and read filesystem capacity without parsing human-readable `df` output. |
| Trash integration | `gio trash`, invoked with argument arrays | Use Linux's system Trash behavior rather than implementing the Trash specification ourselves. |
| Permanent deletion | Node filesystem APIs | Direct path handling without constructing shell commands. |
| Compilation | TypeScript compiler (`tsc`) | Produce JavaScript for users; TypeScript is a development dependency. |
| Tests | Node test runner plus temporary filesystem fixtures | Test scanner and destructive behavior without touching personal data. |
| Package manager | npm with committed lockfile | Repeatable dependency installation. |
| CI | GitHub Actions if hosted on GitHub | Automated checks and release-artifact validation. |
| Distribution | npm package and Arch `PKGBUILD` | One versioned codebase for both channels. |

Use a terminal library rather than writing our own escape-sequence parser. Keep runtime dependencies limited, pin resolved versions through the lockfile, and review dependency licenses before release.

No React, Electron, web frontend, backend API, or database is planned for version one.

## 5. Architecture

```text
CLI entry point
    ├── Argument parsing and environment checks
    └── Application controller
          ├── Terminal UI and input handling
          ├── Application state
          ├── Scanner worker
          │     ├── Bounded directory traversal
          │     ├── Size aggregation
          │     └── Batched progress/errors/results
          ├── Disk discovery and capacity service
          ├── Search and sorting
          └── File-operation service
                ├── Target validation
                ├── Move to Trash adapter
                └── Permanent-delete adapter
```

The UI sends commands to the controller. The controller owns scan lifecycle and operation state. The scanner reports data; it never deletes anything. Removal operations run only after a completed confirmation flow.

Use explicit states such as `scanning`, `ready`, `confirming`, `operating`, and `error` to prevent overlapping actions. Give every scan a generation ID so cancelled scans cannot overwrite current results.

### Suggested project structure

```text
bin/
  disk-explorer.js           # Executable launcher with Node shebang
src/
  cli.ts
  app.ts
  types.ts
  ui/
    screen.ts
    tree.ts
    details.ts
    dialogs.ts
  scanner/
    worker.ts
    traverse.ts
    aggregate.ts
  services/
    disks.ts
    operations.ts
    trash.ts
    target-validation.ts
  utils/
    format.ts
    terminal-text.ts
test/
  scanner.test.ts
  operations.test.ts
  disks.test.ts
  terminal.test.ts
packaging/
  aur/
    PKGBUILD
    .SRCINFO
docs/
  release.md
package.json
package-lock.json
tsconfig.json
README.md
LICENSE
```

This structure is a proposal; none of these application files exist yet.

## 6. Filesystem scanning and size rules

### Traversal

- Resolve the selected root and validate that it is a readable directory.
- Use `lstat` so symbolic links can be shown without following their targets.
- Include hidden files in traversal.
- Use a bounded work queue; do not launch a promise for every file simultaneously.
- Stay on the selected filesystem by default. Mark nested mounts as boundaries and offer opening them as separate roots.
- Batch worker messages and throttle redraws so large scans do not flood the UI.
- Cancel promptly on root changes or application exit.
- Render only visible rows. During implementation, benchmark tree memory usage separately from rendering; row virtualization alone does not solve scanner memory growth.

### Accounting

- Content size means logical file length.
- Allocated disk usage uses filesystem block accounting when available.
- Directory totals include descendants according to the chosen accounting mode; document treatment of directory metadata.
- Account for hard links without repeatedly adding the same inode to allocated totals. Explain that assigning shared bytes to one displayed entry is an attribution convention.
- Sparse files can have a large logical size and much smaller allocated usage.
- Reflinks, compression, snapshots, and shared filesystem blocks mean displayed allocation is not a promise of reclaimable space.
- Capacity, used, and available values come from filesystem statistics. Reserved space means these values do not always add up as users expect; label them accurately.
- Do not claim that a directory scan fully explains all filesystem usage.

### Incomplete results

Permission errors, files disappearing during scans, and unreadable paths must remain visible. Show known totals with an incomplete indicator rather than presenting them as exact. Treat a scan as a changing view, not an atomic filesystem snapshot.

Escape control characters in filenames and paths before displaying them so filenames cannot inject terminal commands or formatting. Unicode names need width-aware truncation.

## 7. Trash and permanent deletion

### Shared checks

1. Require an explicit selected target and an operation-specific confirmation.
2. Show the absolute path, item type, known size, and recursive impact for directories.
3. Disable operations in read-only mode, during a scan, and while another operation is running.
4. Block the active browsing root, `/`, and mounted-filesystem roots. Reject directories containing nested mount points.
5. Revalidate target identity and ancestor paths before execution. If the target changed since selection, stop and require a refresh.
6. Never follow a selected symbolic link to remove its target.
7. Do not automatically elevate privileges.
8. Display failures and rescan after both successful and partially completed operations.

Path revalidation reduces accidental stale-target operations but does not eliminate all filesystem races. Node's path-based recursive deletion is not a security boundary against hostile concurrent directory changes. Do not advertise such a guarantee.

### Move to Trash

- Invoke `gio trash` without a shell and capture errors.
- Confirm before moving a file or directory.
- If `gio` is missing or Trash is unsupported for the location, leave the target untouched and explain the failure.
- Never fall back to permanent deletion automatically.
- Explain that moving to Trash generally retains disk usage until Trash is emptied.
- Restoration is through the system Trash interface in version one; a built-in restore browser is later work.

### Permanently Delete

- Require typing `DELETE` after showing the target.
- Use direct filesystem APIs; do not interpolate paths into `rm` commands.
- No application undo is available.
- Say "removed" after success; do not promise immediate space recovery.
- If a directory operation fails partway through, explain that some entries may already have been removed and refresh the view.

## 8. Do we need Docker?

**Docker is optional for development and testing. It is not how users should run this tool.**

The application needs the user's real files, mount information, and desktop Trash environment. A container sees its own mount namespace and only explicitly mounted host paths. Its capacity view and Trash behavior may differ from the host. Giving a container broad writable access to the host would also undermine the isolation we want for tests.

### Native development — primary workflow

Use Node.js, npm, a terminal, and Linux `gio`. This is the main way to validate the real user experience, disk discovery, mouse input, and Trash integration.

### Optional container workflow

Use a Node development/test image for clean dependency installation, compilation, and unit/integration tests against synthetic files. If included, a development Dockerfile should:

- Run as a non-root user.
- Use the lockfile with `npm ci`.
- Use temporary fixture directories for mutation tests.
- Avoid mounting the user's home or `/` for deletion tests.
- Allow an interactive terminal only for limited UI smoke testing.

Containers do not replace native Trash tests, real-terminal checks, or Arch packaging validation. Docker Compose is unnecessary because there are no application services to coordinate.

An Arch clean chroot is the preferred environment for verifying the AUR package and its declared dependencies. Container checks may supplement it.

## 9. Development and verification flow

Proposed scripts:

```sh
npm ci
npm run dev -- /path/to/test-folder
npm run typecheck
npm test
npm run build
npm pack --dry-run
npm pack
```

The development command will compile/watch TypeScript and launch the executable through a small development runner. The published command runs compiled JavaScript and does not require TypeScript tools.

### Automated checks

- Nested trees, empty directories, hidden files, and names with spaces or control characters.
- Correct logical/allocated totals, hard links, sparse files, and symlink loops.
- Permission failures, disappearing entries, and cancellation.
- Mount-table parsing, including escaped paths and duplicate/bind mount entries.
- Search results from collapsed folders and incomplete scans.
- Read-only enforcement and deletion of files versus directories.
- Changed-target rejection, root protection, and mount-boundary protection.
- Trash failure without deletion fallback.
- Partial-operation error handling.
- CLI help/version and non-interactive behavior.

Destructive tests use disposable fixtures only. Tests that need special permissions or mount setup must be explicitly separated from ordinary tests. Mocked Trash tests do not count as end-to-end verification; also test an actual disposable item with `gio` in a native user session.

### Manual and release checks

- Mouse, keyboard-only navigation, scrolling, resize, and narrow terminal layouts.
- Terminal restoration after quit, cancellation, and errors.
- Unicode paths and multiple commonly used Linux terminal emulators.
- Synthetic large trees: record scan duration, peak memory, and responsiveness; define performance targets from measured results.
- Install the packed npm tarball in an isolated prefix and run the installed command.
- Build and install the Arch package in a clean environment.

## 10. npm distribution

Publish a package containing the executable launcher, compiled JavaScript, production dependencies as declared in the manifest, README, and license. Use the package `bin` field to expose the final command name. Include the compiled worker entry point in package-content validation.

Ship precompiled JavaScript so installation does not invoke a compiler or download build tools through lifecycle scripts. Declare the minimum Node version. Do not publish credentials, fixtures, local caches, or unrelated files.

Before publishing:

1. Choose an available name or user-owned scope.
2. Decide the license and repository URL.
3. Pass tests, compilation, package-content inspection, and isolated installation checks.
4. Verify README commands against the actual artifact.
5. Tag the release and publish with the package owner's authentication.

Example installation after publication:

```sh
npm install --global <final-package-name>
<final-command-name>
```

Linux npm users install `gio` through their distribution if they want Trash support. Browsing remains usable without it; the Trash action explains the missing dependency.

## 11. AUR distribution

The AUR contains a reviewed build recipe, not the uploaded application binary. The recipe should install the same application version released through npm and expose the same executable.

Planned runtime dependencies are Node.js and the Arch package providing `gio` (`glib2`, to be verified in the packaging environment). Build dependencies depend on the final artifact strategy.

Prefer a versioned release archive containing compiled application code and its reviewed production dependency closure. Assemble and test that archive in CI. The `PKGBUILD` downloads declared, checksummed sources and installs them without fetching undeclared dependencies during `build()` or `package()`.

Install application files under `/usr/lib/<final-package-name>/`, expose a launcher under `/usr/bin/`, and install license/documentation files in their standard locations. The exact dependency layout and launcher resolution must be tested from the installed Arch package.

Before AUR submission:

1. Set the final package name, description, URL, version, license, dependencies, and source checksums.
2. Build in a clean Arch environment.
3. Inspect package contents and run package linting.
4. Test installed help, browsing, scanning, and both removal actions on disposable fixtures.
5. Generate `.SRCINFO` from the final `PKGBUILD`.
6. Publish the recipe through the maintainer's AUR account.

No placeholder URLs, skipped release checksums, or untested install paths should be submitted as a finished release.

## 12. Implementation milestones

### Milestone 1 — Terminal prototype

Validate Terminal Kit with a sample tree: keyboard and mouse input, selection, expansion, dialogs, resizing, Unicode, and terminal cleanup. Finalize the layout and interaction rules before connecting destructive operations.

### Milestone 2 — Read-only explorer

Implement the worker scanner, filesystem totals, disk selector, hidden files, size accounting, sorting, search, cancellation, and incomplete-result indicators.

### Milestone 3 — Removal operations

Implement target validation, Trash integration, typed permanent-deletion confirmation, operation feedback, and rescanning. Complete destructive-operation tests before exposing these actions by default.

### Milestone 4 — Reliability and usability

Validate large trees, terminal compatibility, permission errors, symlinks, mount boundaries, stale targets, and partial failures. Fix performance bottlenecks based on measurements.

### Milestone 5 — Release preparation

Finalize branding and license; prepare npm artifacts, release documentation, Arch recipe, and CI. Verify both installation channels before publishing.

## 13. Later differentiation

Once the first release is reliable, investigate:

- Project storage grouping across source, dependencies, build outputs, and related caches.
- Evidence-based explanations of recognized directories, with uncertainty shown.
- Scan history and explanations of which folders grew.
- Reviewable cleanup plans with user-selected actions.

These are possible product directions, not claims of uniqueness. Validate competitor coverage and user demand before committing to them. Automatic deletion is not part of this plan.

## 14. Decisions still open

- Final product, npm package, and command names.
- Repository owner and hosting location.
- License and contributor policy.
- Terminal Kit compatibility results from the initial prototype.
- Measured performance targets and acceptable memory use.

The proposed defaults are Linux-first, TypeScript on Node.js, Terminal Kit for the interface, native execution, optional Docker for isolated tests, and npm/AUR distribution from one versioned codebase.

## Reference documentation

- Terminal Kit: https://github.com/cronvel/terminal-kit/blob/master/doc/documentation.md
- Node filesystem APIs: https://nodejs.org/api/fs.html
- Node worker threads: https://nodejs.org/api/worker_threads.html
- Node release schedule: https://github.com/nodejs/Release
- npm publishing: https://docs.npmjs.com/cli/publish/
- Arch Node.js packaging guidelines: https://wiki.archlinux.org/title/Node.js_package_guidelines
- Arch package creation: https://wiki.archlinux.org/title/Creating_packages

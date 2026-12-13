#!/usr/bin/env python3
import argparse
import curses
from functools import lru_cache
import os
import pwd
import platform
import time
import unicodedata
import queue
import re
import shutil
import stat
import subprocess
import sys
import threading
import textwrap
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path


def robot_face(now, motion):
    eyes = '- -' if motion and now % 4 < .16 else 'o o'
    return ('╭───────╮', f'│  {eyes}  │', '╰──┬─┬──╯')


def mounts():
    result = {}
    for line in Path('/proc/self/mountinfo').read_text(errors='surrogateescape').splitlines():
        left, right = line.split(' - ', 1)
        path = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), left.split()[4])
        result[Path(path)] = right.split()[0]
    return result


def capacity(path):
    s = os.statvfs(path)
    return ' / '.join(size(n * s.f_frsize) for n in (s.f_blocks, s.f_blocks-s.f_bfree, s.f_bavail))


def size(n):
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if n < 1024 or unit == 'TiB':
            return f'{n:.1f} {unit}'
        n /= 1024


@dataclass
class Entry:
    path: Path
    info: object = None
    children: list = field(default_factory=list)
    logical: int = 0
    allocated: int = 0
    directories: int = 0
    count: int = 0
    error: str = ''
    mount_type: str = ''
    scan_index: int = -1


VIRTUAL_FILESYSTEMS = {
    'autofs', 'bpf', 'cgroup', 'cgroup2', 'configfs', 'debugfs', 'devpts',
    'devtmpfs', 'efivarfs', 'fusectl', 'hugetlbfs', 'mqueue', 'nsfs',
    'proc', 'pstore', 'ramfs', 'rpc_pipefs', 'securityfs', 'sysfs',
    'tmpfs', 'tracefs', 'binfmt_misc',
}


class ScanQueue(queue.Queue):
    """Bound scanner memory and wake a blocked producer when a scan is replaced."""
    def __init__(self, stop):
        super().__init__(maxsize=4096)
        self.stop = stop

    def put(self, event):
        while not self.stop.is_set():
            try:
                return super().put(event, timeout=.05)
            except queue.Full:
                continue


def scan(root, out, stop, system=False):
    directories = set()
    seen = set()
    def visit(path, parent, pending, directory_entry=None):
        if stop.is_set():
            return
        node = Entry(path)
        try:
            s = node.info = (directory_entry.stat(follow_symlinks=False)
                             if directory_entry is not None else path.lstat())
            is_dir = stat.S_ISDIR(s.st_mode)
            identity = s.st_dev, s.st_ino
            if path != root and path in boundaries and (not system or boundaries[path] in VIRTUAL_FILESYSTEMS):
                node.mount_type = boundaries[path]
                node.error = f'{node.mount_type} mount · Enter to browse' if is_dir else f'{node.mount_type} mount'
            elif system and is_dir and identity in directories:
                node.error = 'directory already visited'
            else:
                if system and is_dir:
                    directories.add(identity)
                node.logical = s.st_size if stat.S_ISREG(s.st_mode) else 0
                if s.st_nlink == 1 or identity not in seen:
                    node.allocated = s.st_blocks * 512
                    if s.st_nlink > 1:
                        seen.add(identity)
                out.put(('add', parent, node))
                if stat.S_ISDIR(s.st_mode):
                    with os.scandir(path) as it:
                        for item in it:
                            if stop.is_set():
                                return
                            pending.append((path / item.name, node, item))
                return
        except OSError as e:
            reason = 'Access denied by Linux' if isinstance(e, PermissionError) else e.strerror or str(e)
            if node.info is not None:
                out.put(('error', node, reason))
                return
            node.error = reason
        out.put(('add', parent, node))
    try:
        boundaries = mounts()
        first_level = []
        visit(root, None, first_level)
        pending = []
        for path, parent, item in first_level:
            if stop.is_set():
                return
            visit(path, parent, pending, item)
        while pending:
            if stop.is_set():
                return
            path, parent, item = pending.pop()
            visit(path, parent, pending, item)
        if stop.is_set():
            return
        out.put(('done', None, None))
    except Exception as e:
        out.put(('failed', None, str(e)))


def remove(node, root, parents, trash, readonly):
    if readonly or node.path == root or root not in node.path.parents:
        raise ValueError('Protected selection')
    path = node.path
    if any(m == path or path in m.parents for m in mounts()):
        raise ValueError('Selection contains a mount point')
    current = node
    while current:
        s = current.path.lstat()
        if not current.info or not os.path.samestat(s, current.info) or stat.S_IFMT(s.st_mode) != stat.S_IFMT(current.info.st_mode):
            raise ValueError('Selection changed. Refresh and select again.')
        current = parents.get(current.path)
    if root.resolve(strict=True) != root:
        raise ValueError('Root path changed')
    if trash:
        subprocess.run(['gio', 'trash', '--', path], check=True, capture_output=True)
    elif stat.S_ISDIR(node.info.st_mode):
        shutil.rmtree(path)
    else:
        path.unlink()


def remove_multiple(paths, root, trash, use_sudo=False, password=None):
    """Remove multiple paths, optionally with sudo."""
    protected = {root}
    for m in mounts():
        protected.add(m)
        for p in m.parents:
            protected.add(p)
    
    for path in paths:
        if path in protected or root not in path.parents:
            raise ValueError(f'Protected selection: {path}')
        if any(m == path or path in m.parents for m in mounts()):
            raise ValueError(f'Selection contains a mount point: {path}')
    
    if use_sudo and password:
        sudo_prefix = ['sudo', '-S', '-p', '']
        def run_sudo(cmd):
            proc = subprocess.run(sudo_prefix + cmd, input=password + '\n', 
                                  capture_output=True, text=True, check=True)
            return proc
    else:
        def run_sudo(cmd):
            return subprocess.run(cmd, check=True, capture_output=True)
    
    for path in paths:
        if trash:
            run_sudo(['gio', 'trash', '--', str(path)])
        elif path.is_dir():
            run_sudo(['rm', '-rf', str(path)])
        else:
            run_sudo(['rm', '-f', str(path)])


def preview(node):
    if not node.info or not stat.S_ISREG(node.info.st_mode):
        raise ValueError('Select a regular file to preview')
    fd = os.open(node.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not os.path.samestat(info, node.info):
            raise ValueError('File changed. Refresh before previewing.')
        data = os.read(fd, 65537)
    finally:
        os.close(fd)
    truncated = len(data) > 65536
    data = data[:65536]
    if b'\x00' in data:
        lines = [f'{i:08x}  {data[i:i+16].hex(" ")}' for i in range(0,len(data),16)]
    else:
        lines = data.decode('utf-8', errors='replace').splitlines()
    return (lines or ['Empty file']) + (['… Preview limited to 64 KiB'] if truncated else [])


def clean(value):
    return ''.join(c if c.isprintable() else ascii(c)[1:-1] for c in str(value))


@lru_cache(maxsize=2048)
def cells(value, limit):
    value = str(value)
    if value.isascii() and value.isprintable():
        return value[:limit]
    result = []
    for char in clean(value):
        width = 0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in 'WF' else 1
        if width > limit:
            break
        result.append(char)
        limit -= width
    return ''.join(result)


def reading(path):
    try:
        return Path(path).read_text(errors='replace').strip()
    except OSError:
        return ''


def devices(directory, pattern='*'):
    try:
        return sorted(Path(directory).glob(pattern))
    except OSError:
        return []


def hardware_inventory():
    groups = {}
    def section(title, items):
        groups[title] = [item for item in items if item] or ['Unreported by this system']

    dmi = Path('/sys/class/dmi/id')
    system = ' '.join(filter(None, [reading(dmi/'sys_vendor'), reading(dmi/'product_name')]))
    board = reading(dmi/'board_name')
    firmware = reading(dmi/'bios_version')
    section('Machine', [system, 'Board  '+board if board else '', 'Firmware  '+firmware if firmware else ''])
    cpu = {}
    for line in reading('/proc/cpuinfo').splitlines():
        key, _, value = line.partition(':')
        cpu.setdefault(key.strip(), value.strip())
    section('Processor', [cpu.get('model name') or cpu.get('Hardware'), platform.machine(),
                           f'{os.cpu_count()} logical CPUs'])
    storage = []
    for disk in devices('/sys/block'):
        if disk.name.startswith(('loop', 'ram')):
            continue
        sectors = reading(disk/'size')
        capacity_label = size(int(sectors)*512) if sectors.isdecimal() else ''
        storage.append('  '.join(filter(None, [disk.name, reading(disk/'device/model'), capacity_label])))
    section('Block devices', storage)
    graphics = []
    for card in devices('/sys/class/drm', 'card[0-9]*'):
        if not re.fullmatch(r'card\d+', card.name):
            continue
        device = card/'device'
        driver = (device/'driver').resolve().name if (device/'driver').exists() else ''
        graphics.append('  '.join(filter(None, [card.name, driver, reading(device/'vendor'), reading(device/'device')])))
    section('Graphics adapters', graphics)
    return groups


def live_devices():
    network = []
    for interface in devices('/sys/class/net'):
        fields = [interface.name, reading(interface/'operstate')]
        for label, key in [('↓', 'rx_bytes'), ('↑', 'tx_bytes')]:
            count = reading(interface/'statistics'/key)
            if count.isdecimal():
                fields.append(f'{label} {size(int(count))}')
        network.append((fields[1] != 'up', '  '.join(filter(None, fields))))
    network.sort()
    sensors = []
    for supply in devices('/sys/class/power_supply'):
        percent = reading(supply/'capacity')
        online = reading(supply/'online')
        sensors.append('  '.join(filter(None, [supply.name, reading(supply/'status'),
                       percent+'%' if percent else '', {'1':'online','0':'offline'}.get(online,'')])))
    for zone in devices('/sys/class/thermal', 'thermal_zone*'):
        temp = reading(zone/'temp')
        if temp.lstrip('-').isdigit():
            sensors.append(f'{reading(zone/"type") or zone.name}  {int(temp)/1000:.1f} °C')
    return [line for _,line in network] or ['No interfaces reported'], sensors or ['No readings exposed']


class SystemView:
    def __init__(self):
        self.host = platform.node()
        self.os = platform.system()
        try:
            for line in Path('/etc/os-release').read_text().splitlines():
                if line.startswith('PRETTY_NAME='):
                    self.os = line.partition('=')[2].strip('"')
        except OSError:
            pass
        self.previous = None
        self.history = ''
        self.busy = None
        self.memory = None
        self.swap = self.uptime = self.load = 'Unavailable'
        self.lines = []
        self.updated = -10

    def sample(self, now):
        if now - self.updated < 1:
            return
        self.updated = now
        lines = [self.host, self.os, platform.release(), platform.machine()]
        self.summary = self.host
        try:
            with open('/proc/stat') as stream:
                ticks = list(map(int, stream.readline().split()[1:9]))
            total, idle = sum(ticks), sum(ticks[3:5])
            busy = None
            if self.previous and total > self.previous[0]:
                busy = max(0, min(100, 100*(1-(idle-self.previous[1])/(total-self.previous[0]))))
            self.busy = busy
            self.previous = total, idle
            if busy is not None:
                self.history = (self.history + '▁▂▃▄▅▆▇█'[round(busy*7/100)])[-20:]
            cpu = '…' if busy is None else f'{busy:.0f}%'
            mem = {line.split(':')[0]: int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines()}
            used = mem['MemTotal']-mem['MemAvailable']
            minutes = int(float(Path('/proc/uptime').read_text().split()[0]))//60
            self.memory = used, mem['MemTotal']
            self.swap = size(mem['SwapTotal']-mem['SwapFree'])
            self.uptime = f'{minutes//1440}d {minutes//60%24}h {minutes%60}m'
            self.load = f'{os.getloadavg()[0]:.2f}'
            self.summary = f'CPU {cpu}   RAM {size(used)} / {size(mem["MemTotal"])}'
            lines += ['', f'CPU   {cpu}   {os.cpu_count()} threads', self.history,
                      f'Load  {os.getloadavg()[0]:.2f} (1 min)', '', 'Memory',
                      f'{size(used)} / {size(mem["MemTotal"])}',
                      '▰'*round(18*used/mem['MemTotal'])+'▱'*(18-round(18*used/mem['MemTotal'])),
                      f'Swap  {size(mem["SwapTotal"]-mem["SwapFree"])}',
                      '', f'Uptime  {minutes//1440}d {minutes//60%24}h {minutes%60}m']
        except (OSError, ValueError, KeyError, IndexError):
            lines.append('Some metrics unavailable')
        self.lines = lines


def ui(win, args):
    curses.curs_set(0)
    curses.mousemask(curses.ALL_MOUSE_EVENTS)
    win.keypad(True)
    curses.mouseinterval(0)
    if hasattr(curses, "set_escdelay"):
        curses.set_escdelay(35)
    win.timeout(16)
    ink = accent = curses.A_BOLD
    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_YELLOW, -1)
        ink, accent = curses.color_pair(1), curses.color_pair(2)
    system = SystemView()
    motion = not args.no_motion
    reveal = time.monotonic()
    reveal_path = None
    details = False
    inventory = dict.fromkeys(('Machine','Processor','Block devices','Graphics adapters'), ['Reading hardware…'])
    telemetry = (['Reading interfaces…'],['Reading sensors…'])
    report_updates = queue.SimpleQueue()
    report_loading = hardware_ready = False
    def read_report(include_hardware):
        try:
            if include_hardware:
                report_updates.put(('inventory', hardware_inventory()))
            report_updates.put(('telemetry', live_devices()))
        finally:
            report_updates.put(('finished', None))
    telemetry_at = -10
    opened = reveal
    focus_path = None
    focus_since = reveal
    root = args.directory.resolve(strict=True)
    expanded = {root}
    hidden, logical, byname = True, False, False
    query = message = ''
    finding = False
    previous_find = ('',0)
    scanned = []
    search_key = view_key = None
    matches = []
    searched = 0
    last_build = 0
    rows = []
    disks = args.disks
    index = 0
    viewport = 0
    manual_refresh = False
    stop = threading.Event()
    selected_paths = set()

    events = parents = tree = done = volumes = space = None
    disk_values = disk_updates = disk_started = None

    def read_capacities(paths, updates, cancelled):
        for path in paths:
            if cancelled.is_set():
                return
            try:
                value = capacity(path)
            except OSError:
                value = 'unavailable'
            updates.put((path,value))

    def refresh():
        nonlocal events, stop, parents, tree, done, volumes, space
        nonlocal search_key, view_key, disk_values, disk_updates, disk_started
        scanned.clear()
        search_key = view_key = None
        stop.set()
        stop = threading.Event()
        events, parents, tree, done = ScanQueue(stop), {}, None, False
        volumes = mounts()
        disk_values, disk_updates, disk_started = {}, queue.SimpleQueue(), False
        space = "Reading…"
        threading.Thread(target=read_capacities,args=([root],disk_updates,stop),daemon=True).start()
        threading.Thread(target=scan, args=(root, events, stop, args.system), daemon=True).start()

    def ask_password(prompt):
        """Prompt for sudo password in a secure curses dialog."""
        win.erase()
        h, w = win.getmaxyx()
        if h < 6 or w < 40:
            return None
        span = min(50, w-4)
        rows = 6
        top, left = (h-rows)//2, (w-span)//2
        popup = curses.newwin(rows, span, top, left)
        popup.keypad(True)
        popup.box()
        popup.addstr(1, 2, prompt, accent|curses.A_BOLD)
        popup.addstr(2, 2, 'Password:', ink)
        popup.addstr(4, 2, 'Enter=OK  Esc=Cancel', curses.A_DIM)
        curses.echo()
        popup.move(3, 2)
        popup.noutrefresh()
        win.noutrefresh()
        curses.doupdate()
        try:
            pwd = popup.getstr(3, 2, 64).decode('utf-8', errors='replace')
        except (curses.error, UnicodeDecodeError):
            pwd = ''
        curses.noecho()
        return pwd if pwd else None

    def confirm_removal(paths, trash):
        if not paths:
            return False
        yes = False
        opened_at = time.monotonic()
        changed_at = opened_at
        count = len(paths)
        while True:
            height, width = win.getmaxyx()
            if height < 10 or width < 24:
                return False
            span = min(66, width-2)
            lines = [f'{count} item{"s" if count>1 else ""} selected']
            for p in sorted(paths)[:5]:
                lines.extend(textwrap.wrap(clean(p), max(1,(span-4)//2)))
            if count > 5:
                lines.append(f'... and {count-5} more')
            if len(lines)+7 > height:
                return False
            rows = len(lines)+7
            center = (height-rows)//2
            now = time.monotonic()
            entrance = min(1,(now-opened_at)/.22) if motion else 1
            offset = round(5*(1-entrance)**2)
            focus_flash = motion and now-changed_at < .14
            top, left = min(center+offset,height-rows), (width-span)//2
            popup = curses.newwin(rows,span,top,left)
            popup.keypad(True)
            popup.timeout(16 if entrance < 1 or focus_flash else -1)
            win.touchwin()
            win.noutrefresh()
            popup.attrset(ink | (curses.A_BOLD if entrance < 1 else 0))
            popup.box()
            popup.attrset(0)
            title = 'Move to Trash?' if trash else 'Delete permanently?'
            popup.addstr(1,2,title,accent|curses.A_BOLD)
            for row,line in enumerate(lines,2):
                popup.addstr(row,2,line)
            focus = (accent if focus_flash else ink) | curses.A_REVERSE | curses.A_BOLD
            popup.addstr(rows-4,1,'─'*(span-2),ink|curses.A_DIM)
            popup.addstr(rows-3,span-16,'  Yes  ',focus if yes else curses.A_DIM)
            popup.addstr(rows-3,span-8,'  No  ',focus if not yes else curses.A_DIM)
            popup.addstr(rows-2,2,'← →   Enter   Esc',curses.A_DIM)
            popup.noutrefresh()
            curses.doupdate()
            key = popup.getch()
            if key == curses.KEY_MOUSE:
                try:
                    _, x, y, _, state = curses.getmouse()
                except curses.error:
                    continue
                if y == top+rows-3 and state & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                    if left+span-16 <= x < left+span-9:
                        return True
                    if left+span-8 <= x < left+span-2:
                        return False
            elif key in (curses.KEY_LEFT,curses.KEY_RIGHT,9):
                yes = not yes
                changed_at = time.monotonic()
            elif key in (10,13,curses.KEY_ENTER):
                return yes
            elif key in (ord('y'),ord('Y')):
                return True
            elif key in (27,ord('n'),ord('N')):
                return False

    removal_results = queue.SimpleQueue()
    removing = False

    def remove_in_background(node, location, ancestry, trash):
        try:
            remove(node, location, ancestry, trash, args.read_only)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            reason = getattr(exc, 'stderr', None) or exc
            removal_results.put((None, f'Operation failed: {reason}. Press r to refresh.'))
        else:
            removal_results.put((node, 'Moved to Trash' if trash else 'Removed'))

    def remove_multiple_in_background(paths, location, trash, use_sudo=False):
        password = None
        if use_sudo:
            password = ask_password('Sudo password for protected files:')
            if password is None:
                removal_results.put((None, 'Sudo canceled. Operation aborted.'))
                return
        try:
            remove_multiple(paths, location, trash, use_sudo, password)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            reason = getattr(exc, 'stderr', None) or exc
            removal_results.put((None, f'Operation failed: {reason}. Press r to refresh.'))
        else:
            removal_results.put((paths, f'Moved {len(paths)} to Trash' if trash else f'Removed {len(paths)}'))

    def forget_multiple_removed(paths):
        nonlocal view_key
        for path in paths:
            if path not in parents:
                continue
            parent = parents[path]
            if parent:
                parent.children[:] = [child for child in parent.children if child.path not in paths]
            directories = 0
            count = 0
            logical = 0
            allocated = 0
            for p in paths:
                if p in parents:
                    node = parents[p]
                    directories += node.directories + bool(node.info and stat.S_ISDIR(node.info.st_mode))
                    count += node.count + 1
                    logical += node.logical
                    allocated += node.allocated
            while parent is not None:
                parent.count -= count
                parent.directories -= directories
                parent.logical -= logical
                parent.allocated -= allocated
                parent = parents.get(parent.path)
            for p in paths:
                if p in parents:
                    pending = [parents[p]]
                    while pending:
                        entry = pending.pop()
                        pending.extend(entry.children)
                        del parents[entry.path]
                        scanned[entry.scan_index] = None
                        expanded.discard(entry.path)
            matches[:] = [match for match in matches if match[0].path in parents]
            selected_paths.clear()
            view_key = None

    def forget_removed(node):
        nonlocal view_key
        parent = parents[node.path]
        parent.children[:] = [child for child in parent.children if child is not node]
        directories = node.directories + bool(node.info and stat.S_ISDIR(node.info.st_mode))
        while parent is not None:
            parent.count -= node.count+1
            parent.directories -= directories
            parent.logical -= node.logical
            parent.allocated -= node.allocated
            parent = parents[parent.path]
        pending = [node]
        while pending:
            entry = pending.pop()
            pending.extend(entry.children)
            del parents[entry.path]
            scanned[entry.scan_index] = None
            expanded.discard(entry.path)
        matches[:] = [match for match in matches if match[0].path in parents]
        view_key = None

    def ask(label):
        nonlocal h, w
        win.erase()
        value = ''
        while True:
            h, w = win.getmaxyx()
            lines = textwrap.wrap(clean(label), max(1,(w-1)//2))
            win.erase()
            for y, line in enumerate(lines):
                put(y, line)
            row = min(h-1,len(lines)+1)
            put(row-1, "Enter accepts • Esc cancels")
            win.move(row, 0)
            win.clrtoeol()
            put(row, value)
            try:
                k = win.get_wch()
            except curses.error:
                continue
            if k in ('\n', '\r'):
                return value
            if k == '\x1b':
                return None
            if k in (curses.KEY_BACKSPACE, '\x7f', '\b'):
                value = value[:-1]
            elif isinstance(k, str) and k.isprintable():
                value += k

    def put(y, value, attr=0, x=0, width=None):
        if 0 <= y < h:
            try:
                win.addstr(y, x, cells(value, max(0, min(w-x-1, width if width is not None else w))), attr)
            except curses.error:
                pass

    def browse_mount(path):
        nonlocal h, w
        # Inspect one level at a time, outside disk accounting.
        history = []
        cursor = 0
        dirty = True
        while True:
            h, w = win.getmaxyx()
            if dirty:
                notice = ''
                items = []
                try:
                    with os.scandir(path) as listing:
                        for entry in listing:
                            items.append((entry.name,entry.is_dir(follow_symlinks=False)))
                    items.sort(key=lambda item: (not item[1],item[0].casefold()))
                except OSError as exc:
                    notice = exc.strerror or str(exc)
                dirty = False
            win.erase()
            put(0,'Mount browser · Read only',ink | curses.A_BOLD)
            put(1,path)
            page = max(1,h-5)
            start = max(0,cursor-page+1)
            for row,(name,is_dir) in enumerate(items[start:start+page],3):
                put(row,('📁 ' if is_dir else '· ')+name,curses.A_REVERSE if row-3+start==cursor else 0)
            put(h-2,notice or (f'{len(items):,} entries' if items else 'Empty directory'),accent)
            put(h-1,'↑↓ Move   Enter Folder   ← Parent   Esc Back',ink)
            key = win.getch()
            if key in (27,ord('q')):
                return
            if key in (curses.KEY_UP,curses.KEY_DOWN):
                cursor = max(0,min(len(items)-1,cursor+(1 if key==curses.KEY_DOWN else -1)))
            elif key in (10,13) and items:
                name,is_dir = items[cursor]
                if is_dir:
                    history.append((path,cursor))
                    path,cursor,dirty = path/name,0,True
                else:
                    notice = 'Mount browser lists directory entries only'
            elif key in (curses.KEY_LEFT,curses.KEY_BACKSPACE):
                if not history:
                    return
                path,cursor = history.pop()
                dirty = True

    refresh()
    input_frame = False
    last_scan_update = 0
    while True:
        if not removal_results.empty():
            node, message = removal_results.get()
            removing = False
            if node is not None:
                forget_removed(node)
                threading.Thread(target=read_capacities,args=([root],disk_updates,stop),daemon=True).start()
        # Paint the result of a user action before spending another slice on scan events.
        frame_start = time.monotonic()
        budget = .016 if not input_frame else .008 if frame_start-last_scan_update >= .05 else 0
        if budget:
            last_scan_update = frame_start
        deadline = frame_start+budget
        while time.monotonic() < deadline:
            try:
                event, p, n = events.get_nowait()
            except queue.Empty:
                break
            if event == 'done':
                done = True
            elif event == 'failed':
                message = n
            elif event == 'error':
                p.error = n
                while (p := parents.get(p.path)):
                    p.error = p.error or 'Some entries excluded'
            else:
                parents[n.path] = p
                n.scan_index = len(scanned)
                scanned.append(n)
                if p:
                    p.children.append(n)
                else:
                    tree = n
                while p:
                    p.logical += n.logical
                    p.allocated += n.allocated
                    p.count += 1
                    p.directories += bool(n.info and stat.S_ISDIR(n.info.st_mode))
                    if n.error:
                        p.error = p.error or 'Some entries excluded'
                    p = parents[p.path]
        h, w = win.getmaxyx()
        amount = lambda n: n.logical if logical else n.allocated
        searching = bool(query) and not disks
        if searching:
            # Append matches in discovery order so scan updates never move the highlighted result.
            key = (query,hidden)
            if key != search_key:
                matches, searched, search_key = [], 0, key
            needle = query.casefold()
            deadline = time.monotonic()+(.003 if input_frame else .008)
            while searched < len(scanned) and time.monotonic() < deadline:
                node = scanned[searched]
                searched += 1
                if node is not None and needle in str(node.path).casefold():
                    if hidden or not any(part.startswith('.') for part in node.path.relative_to(root).parts):
                        matches.append((node,0))
            rows = matches
            view_key = None
        else:
            key = (disks,hidden,logical,byname,frozenset(expanded))
            stamp = (key,len(scanned),done)
            now = time.monotonic()
            if view_key is None or key != view_key[0] or (stamp != view_key and (done or now-last_build >= .2)):
                rows = []
                stack = [(tree, 0)] if tree and not disks else []
                while stack:
                    n, depth = stack.pop()
                    rows.append((n, depth))
                    if n.path in expanded:
                        children = sorted(n.children, key=lambda c: (0 if byname else -amount(c), c.path.name))
                        stack.extend((c,depth+1) for c in reversed(children) if hidden or not c.path.name.startswith('.'))
                view_key, last_build = stamp, now
        paths = list(volumes) if disks else []
        if disks and not disk_started:
            disk_started = True
            threading.Thread(target=read_capacities,args=(paths,disk_updates,stop),daemon=True).start()
        while not disk_updates.empty():
            path,value = disk_updates.get()
            disk_values[path] = value
            if path == root:
                space = value
        length = len(paths) if disks else len(rows)
        index = max(0, min(index, length-1))
        now = time.monotonic()
        system.sample(now)
        side = min(54,max(30,w//3)) if w >= 80 and h >= 23 else 0
        edge = w-side-2
        banner = edge >= 48 and h >= 20
        top = 5
        visible = max(1, h-top-4)
        viewport = max(0,min(viewport,index,length-visible))
        if index >= viewport+visible:
            viewport = index-visible+1
        start = viewport
        selected = rows[index][0] if rows and not disks else None
        if not details:
            win.erase()
            mode = 'Read only' if args.read_only else 'Manage files'
            scope = 'Mounted disks' if disks else 'Whole system' if args.system and root == Path('/') else 'Folder'
            label_x = 13 if banner else 1
            if banner:
                for y,line in enumerate(robot_face(now,motion)):
                    put(y,line,accent if y == 1 else ink,1)
            put(0,'EraseDisk 0.1.2',ink | curses.A_BOLD,label_x)
            put(0,f'  {scope} · {mode}',curses.A_DIM,label_x+15)
            put(1,f'Browsing  {root}',0,label_x,edge-label_x)
            status = 'Scan complete' if done else 'Rescanning disk' if manual_refresh else 'Scanning'
            if done and tree and tree.error:
                status = 'Scan finished · partial totals'
            if motion and not done:
                status = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[int(now*10)%10]+' '+status
            put(2, f'{status}   {len(parents):,} entries', accent,label_x,edge-label_x)
            title = 'Find · type a path or name' if finding and not query else f'Find: {query}  ({len(rows):,} matches)' if query else 'Mounted disks' if disks else 'File tree'
            heading = f'╭─ {title} '
            put(3, cells(heading,edge)+'─'*max(0,edge-len(heading))+'╮', ink)
            col = max(10,min(58,edge-17,edge*52//100))
            bars = min(12,max(0,edge-col-19))
            put(4,'Mount · filesystem · capacity / used / available' if disks else 'Name',curses.A_BOLD,2,edge-3)
            if not disks and edge >= 24:
                put(4,'  Content' if logical else 'Allocated',curses.A_BOLD,col,9)
                put(4,'Share',curses.A_BOLD,col+11)
                if edge-col > 40:
                    put(4,'Scan note',curses.A_BOLD,col+19+bars)
            for y in range(4,h-4):
                put(y,'│',ink,edge)
                put(y,'│',ink)
            put(h-4, '╰'+'─'*max(0,edge-1)+'╯',ink)
            help_top = None
            if side:
                x = edge+3
                panel = w-x-2
                def section(y,title):
                    put(y,'╭─ '+title+' '+'─'*max(0,panel-len(title)-5)+'╮',ink|curses.A_BOLD,x)
                def field(y,label,value):
                    put(y,label,curses.A_DIM,x+2)
                    put(y,value,curses.A_BOLD,x+13,panel-14)
                def meter(y,percent):
                    length = max(1,panel-5)
                    filled = round(length*min(100,max(0,percent))/100)
                    put(y,'━'*filled,ink|curses.A_BOLD,x+2)
                    put(y,'┄'*(length-filled),curses.A_DIM,x+2+filled)
                section(3,'EraseDisk Fastfetch')
                for y in range(4,min(17,h-4)):
                    put(y,'│',ink,x)
                    put(y,'│',ink,x+panel-1)
                put(4,'◆  '+system.host,ink|curses.A_BOLD,x+2,panel-4)
                put(5,system.os+' · '+platform.machine(),0,x+2,panel-4)
                put(6,platform.release(),curses.A_DIM,x+2,panel-4)
                cpu = '…' if system.busy is None else f'{system.busy:.0f}%'
                field(8,'CPU',cpu)
                meter(9,system.busy or 0)
                put(10,'History  '+system.history,accent,x+2,panel-4)
                if system.memory:
                    used,total = system.memory
                    field(12,'Memory',f'{100*used/total:.0f}%')
                    meter(13,100*used/total)
                    put(14,f'{size(used)} of {size(total)}',0,x+2,panel-4)
                if h >= 23:
                    put(16,'i  EraseDisk Fastfetch',accent,x+2,panel-4)
                    put(17,'╰'+'─'*(panel-2)+'╯',ink,x)
                if h >= 32:
                    section(19,'Disk space')
                    for row,(label,value) in enumerate(zip(('Capacity','Used','Available'),space.split(' / ')),20):
                        field(row,label,value)
                select_y = 25 if h >= 32 else 19
                if select_y < h-5:
                    section(select_y,'Selection')
                selection = ['Select an entry']
                if selected:
                    selection = [str(selected.path)]
                    if selected.info:
                        selection.extend([f'Permissions  {stat.filemode(selected.info.st_mode)}',
                            f'Modified     {datetime.fromtimestamp(selected.info.st_mtime):%Y-%m-%d %H:%M}'])
                        if stat.S_ISDIR(selected.info.st_mode):
                            selection.append(f'{selected.directories:,} folders · {selected.count-selected.directories:,} other entries')
                    if selected.error:
                        selection.append(selected.error)
                for y,line in enumerate(selection,select_y+1):
                    if y < h-4:
                        put(y,line,accent if selected and line==selected.error else 0,x+2,panel-3)
                if h >= 40:
                    row = select_y+len(selection)+3
                    section(row,'Runtime')
                    field(row+1,'Uptime',system.uptime)
                    field(row+2,'Load (1m)',system.load)
                    field(row+3,'Swap used',system.swap)
                after_panels = row+5 if h >= 40 else max(19,select_y+len(selection)+2)
                shortcuts = [('↑ / ↓','Move selection'),('Enter','Open folder or file'),
                             ('c','Collapse all'),('/','Find'),('i','Fastfetch'),
                             ('Space','Toggle select'),('Ctrl+A','Select all visible')]
                if not args.read_only:
                    shortcuts.extend([('t','Trash selected'),('Del','Sudo delete'),('X','Delete')])
                shortcuts.extend([('q','Quit'),('?','All keys')])
                # Keep the guide above the footer, even as selection details change height.
                room = h-3-after_panels
                if room >= 2:
                    shown = shortcuts if room >= len(shortcuts)+1 else shortcuts[:room-2]+shortcuts[-1:]
                    help_top = h-4-len(shown)
                    section(help_top,'Help')
                    for y,(key,label) in enumerate(shown,help_top+1):
                        put(y,key,ink|curses.A_BOLD,x+2,7)
                        put(y,label,0,x+10,panel-11)
            if not length:
                put(top,('Searching…' if searched < len(scanned) or not done else 'No matching entries') if query else 'Reading directory…', accent,2)
            for i in range(start, min(length, start+visible)):
                y = top+i-start
                focus = curses.A_REVERSE if i == index else 0
                if disks:
                    usage = disk_values.get(paths[i],'Reading…')
                    line = f'{paths[i]}   {volumes[paths[i]]}   {usage}'
                    put(y,line,focus,2,edge-3)
                else:
                    n, depth = rows[i]
                    directory = n.info and stat.S_ISDIR(n.info.st_mode)
                    is_selected = n.path in selected_paths
                    if directory:
                        mark = '▾ 📂' if n.path in expanded else '▸ 📁'
                    elif n.info and stat.S_ISLNK(n.info.st_mode):
                        mark = '  🔗'
                    else:
                        mark = '  📄'
                    indent = min(depth, max(0,(edge-22)//2))
                    # Show selection indicator
                    sel_mark = ' ✓' if is_selected else ''
                    name = '│ '*indent+mark+' '+(n.path.name or '/')+sel_mark
                    if motion and now-reveal < .35 and reveal_path and reveal_path in n.path.parents:
                        name = cells(name, max(4,int((now-reveal)*180)))
                    put(y, ' '*max(0,edge-2),focus,1)
                    put(y,name,focus | (ink if directory else 0),2,max(1,col-3))
                    if i == index:
                        if focus_path != n.path:
                            focus_path, focus_since = n.path, now
                        if motion and now-focus_since < .32:
                            put(y,'▏▎▍▌'[min(3,int((now-focus_since)*13))],accent,1)
                    if edge >= 24:
                        percent = 100*amount(n)/max(1,amount(tree))
                        unknown = n.mount_type or (n.error and not n.children and not amount(n))
                        put(y,'        —     —' if unknown else f'{size(amount(n)):>9}  {percent:3.0f}%',focus,col)
                        if bars and not unknown:
                            filled = round(bars*percent/100)
                            put(y,'━'*filled+'─'*(bars-filled),focus|ink,col+16,bars)
                        if n.error:
                            if edge-col > 40:
                                put(y,n.error,focus|accent,col+19+bars,edge-col-20-bars)
                            else:
                                put(y,'!',focus|accent,edge-1)
            if selected:
                put(h-3, f' Selected   {selected.path}')
            if not done:
                hint = 'Sizes update as folders are scanned.'
            elif tree and tree.error:
                hint = 'Partial totals include readable entries. Select a marked folder for details.'
            else:
                hint = 'Select a folder to explore its contents.'
            if selected and selected.error:
                hint = f'Scan note · {selected.error}'
            put(h-2, 'Removing item…' if removing else message or hint, accent)
            controls = '↑↓ Move   Enter Open   c Collapse all   r Rescan   / Find   i System   ? Keys   q Quit'
            if w >= 99 and not args.read_only:
                controls += '     t Trash   Del Delete'
            if help_top is not None:
                controls = 'r Rescan   ? All controls   q Quit'
            if finding:
                controls = 'Type to find   ↑↓ Select   Enter Keep results   Esc Cancel'
            put(h-1,controls,ink|curses.A_BOLD)
        if details:
            win.erase()
            while not report_updates.empty():
                kind,value = report_updates.get()
                if kind == 'inventory':
                    inventory,hardware_ready = value,True
                elif kind == 'telemetry':
                    telemetry = value
                else:
                    report_loading = False
            if not report_loading and now-telemetry_at >= 2:
                report_loading,telemetry_at = True,now
                threading.Thread(target=read_report,args=(not hardware_ready,),daemon=True).start()
            interfaces, sensors = telemetry
            left = max(1,(w-126)//2)
            width = max(8,min(w-2,124))
            tabs = ('Overview','Hardware','Storage','Network','Power')
            if width >= 49:
                for y,line in enumerate(robot_face(now,motion)):
                    put(y,line,accent if y == 1 else ink,left+width-9)
            put(0,'EraseDisk Fastfetch',ink|curses.A_BOLD,left)
            put(1,f'{login} @ {system.host}   ·   {system.os}   ·   {platform.machine()}',curses.A_BOLD,left,width-12 if width >= 49 else width)
            tab_x = left
            for number,name in enumerate(tabs):
                label = f' {number+1} {name} ' if w >= 58 else f' {number+1} '
                put(3,label,curses.A_REVERSE|curses.A_BOLD if number==tab else ink,tab_x)
                tab_x += len(label)+1
            # Build a scrollable canvas. Stack the same cards vertically on narrow terminals.
            canvas = []
            height = 0
            def card(y,x,span,title,items):
                canvas.append((y,x,'╭─ '+title+' '+'─'*max(0,span-len(title)-5)+'╮',ink|curses.A_BOLD,span))
                for value,style in items:
                    for line in textwrap.wrap(clean(value),max(1,span-4),replace_whitespace=False) or ['']:
                        y += 1
                        canvas.append((y,x,'│',ink,1))
                        canvas.append((y,x+2,line,style,span-4))
                        canvas.append((y,x+span-1,'│',ink,1))
                canvas.append((y+1,x,'╰'+'─'*(span-2)+'╯',ink,span))
                return y+3
            def panel_pair(title_a,items_a,title_b,items_b):
                nonlocal height
                if width >= 76:
                    half = (width-2)//2
                    height = max(card(height,0,half,title_a,items_a),
                                 card(height,half+2,width-half-2,title_b,items_b))
                else:
                    height = card(height,0,width,title_a,items_a)
                    height = card(height,0,width,title_b,items_b)
            def entries(values):
                return [(value,0) for value in values]
            if tab == 0:
                span = (width-2)//2 if width >= 76 else width
                gauge_width = min(40,max(4,span-6))
                def gauge(percent):
                    progress = min(1,max(0,(now-opened)/.32)) if motion else 1
                    filled = round(gauge_width*min(100,max(0,percent))*progress/100)
                    return '━'*filled+'┄'*(gauge_width-filled)
                cpu = 'Sampling…' if system.busy is None else f'{system.busy:.0f}% busy'
                memory = [('Unavailable',0)]
                if system.memory:
                    used,total = system.memory
                    percent = 100*used/total
                    memory = [(f'{percent:.0f}% used',curses.A_BOLD),(gauge(percent),accent),
                              (f'{size(used)} of {size(total)}',0),(f'Swap used   {system.swap}',0)]
                machine = inventory['Machine'] + [f'Kernel   {platform.release()}',f'Uptime   {system.uptime}']
                height = card(height,0,width,'Machine',entries(machine))
                panel_pair('CPU',[(cpu,curses.A_BOLD),(gauge(system.busy or 0),ink),
                           ('History   '+system.history,accent),(f'Load (1 min)   {system.load}',0)],
                           'Memory',memory)
                height = card(height,0,width,'Processor',entries(inventory['Processor']))
                panel_pair('Disk space',entries([f'{label:<12}{value}' for label,value in zip(('Capacity','Used','Available'),space.split(' / '))]),
                           'Power',entries(sensors[:3]))
            elif tab == 1:
                panel_pair('Machine',entries(inventory['Machine']), 'Processor',entries(inventory['Processor']))
                height = card(height,0,width,'Graphics adapters',entries(inventory['Graphics adapters']))
            elif tab == 2:
                height = card(0,0,width,'Block devices',entries(inventory['Block devices']))
                height = card(height,0,width,'Mounted filesystems',entries([f'{fs:<12} {path}' for path,fs in volumes.items()]))
            elif tab == 3:
                height = card(0,0,width,'Network interfaces · received / sent',entries(interfaces))
            else:
                height = card(0,0,width,'Power and temperature',entries(sensors))
            page = max(1,h-7)
            scroll = min(scroll,max(0,height-1-page))
            for y,x,value,style,span in canvas:
                if scroll <= y < scroll+page:
                    put(5+y-scroll,value,style,left+x,span)
            put(h-1,'← → Tabs   1–5 Jump   ↑↓ Scroll   Esc Back' if w>=45 else '←→ Tabs   ↑↓ Scroll   Esc Back',accent,left)
        # A frame with queued work should poll for input without waiting a full idle interval.
        pending_work = not events.empty() or (searching and searched < len(scanned))
        win.timeout(1 if pending_work else 16)
        if finding:
            try:
                key = win.get_wch()
            except curses.error:
                input_frame = False
                continue
            input_frame = True
            if key in (curses.KEY_DOWN,curses.KEY_UP,curses.KEY_NPAGE,curses.KEY_PPAGE):
                step = {curses.KEY_DOWN:1,curses.KEY_UP:-1,curses.KEY_NPAGE:visible,curses.KEY_PPAGE:-visible}
                index = max(0,min(length-1,index+step[key]))
            elif key in ('\n','\r',curses.KEY_ENTER):
                finding = False
            elif key == '\x1b':
                query,index = previous_find
                finding = False
            elif key in (curses.KEY_BACKSPACE,'\x7f','\b'):
                query,index = query[:-1],0
            elif isinstance(key,str) and key.isprintable():
                query,index = query+key,0
            continue
        k = win.getch()
        input_frame = k != -1
        if details and k != ord('q'):
            if k in (27, ord('i')):
                details = False
            elif k in (curses.KEY_LEFT,curses.KEY_RIGHT,9) or ord('1') <= k <= ord('5'):
                tab = k-ord('1') if ord('1') <= k <= ord('5') else (tab+(-1 if k==curses.KEY_LEFT else 1))%len(tabs)
                scroll,opened = 0,time.monotonic()
            elif k in (curses.KEY_DOWN, curses.KEY_UP, curses.KEY_NPAGE, curses.KEY_PPAGE):
                delta = {curses.KEY_DOWN:1, curses.KEY_UP:-1, curses.KEY_NPAGE:page, curses.KEY_PPAGE:-page}[k]
                scroll = max(0,min(max(0,height-1-page),scroll+delta))
            continue
        if k == ord('i'):
            try:
                login = pwd.getpwuid(os.geteuid()).pw_name
            except KeyError:
                login = str(os.geteuid())
            tab = 0
            telemetry_at = -10
            details, scroll, opened = True, 0, time.monotonic()
        if k == ord('q'):
            if removing:
                continue
            stop.set()
            return
        if k == curses.KEY_MOUSE:
            try:
                _, x, y, _, state = curses.getmouse()
                if help_top is not None and x > edge and help_top <= y <= h-4 and state & (curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED):
                    k = ord('?')
                if x < edge and top <= y < top+min(visible,length-start) and state & (curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED):
                    index = start+y-top
                    selected = rows[index][0] if not disks else None
                    k = 10 if disks or x == 2+2*min(rows[index][1], max(0,(edge-22)//2)) else -1
            except curses.error:
                pass
        if k in (curses.KEY_DOWN,curses.KEY_UP,ord('j'),ord('k')):
            message = ''
        if k in (curses.KEY_DOWN, ord('j')):
            index += 1
        elif k in (curses.KEY_UP, ord('k')):
            index -= 1
        elif k == ord('c') and not disks:
            expanded.clear()
            query = ''
            index = 0
            reveal_path = None
        elif k == ord('D'):
            disks, index = not disks, 0
        elif k in (10,13) and selected and selected.info and stat.S_ISDIR(selected.info.st_mode):
            if selected.mount_type:
                browse_mount(selected.path)
                continue
            if selected.error == 'Access denied by Linux' and not selected.children:
                message = f'Your account cannot list {selected.path}'
                continue
            expanded.symmetric_difference_update([selected.path])
            reveal, reveal_path = time.monotonic(), selected.path
        elif (disks and k == 10 and paths) or k == ord('o'):
            if removing:
                continue
            raw = str(paths[index]) if disks and k == 10 else ask('Directory path')
            if raw:
                try:
                    target = Path(raw).expanduser().resolve(strict=True)
                    if not target.is_dir():
                        raise ValueError('Choose a directory')
                    root, expanded, disks, index, query = target, {target}, False, 0, ''
                    refresh()
                except (OSError, ValueError) as e:
                    message = str(e)
        elif k in (ord('v'),10,13) and selected:
            try:
                lines = preview(selected)
                offset = 0
                while True:
                    h, w = win.getmaxyx()
                    page = max(1,h-2)
                    win.erase()
                    put(0, selected.path, ink | curses.A_BOLD)
                    for y, line in enumerate(lines[offset:offset+page],1):
                        put(y,line)
                    put(h-1,'↑↓ Scroll   PgUp/PgDn Page   Esc Back',accent)
                    key = win.getch()
                    if key in (27, ord('v'), ord('q')):
                        break
                    delta = {curses.KEY_DOWN:1, curses.KEY_UP:-1, curses.KEY_NPAGE:page, curses.KEY_PPAGE:-page}
                    offset = max(0,min(max(0,len(lines)-page),offset+delta.get(key,0)))
            except (ValueError,OSError) as e:
                message = str(e)
        elif k == ord('/') and not disks:
            previous_find = query,index
            finding,query,index = True,'',0
        elif k == 27 and query:
            query,index = '',0
        elif k == ord('h'):
            hidden = not hidden
        elif k == ord('s'):
            byname = not byname
        elif k == ord('a'):
            logical = not logical
        elif k == ord('r'):
            if removing:
                continue
            manual_refresh = True
            message = ''
            refresh()
        elif k == ord('?'):
            keys = [
                'Navigation', '↑ / ↓     Select an entry', 'Enter     Expand folder or preview file',
                'c         Collapse all folders and select root',
                '/         Find a path', 'o         Open a directory', 'D         Browse mounted disks',
                '', 'Selection', 'Space     Toggle select current item', 'Ctrl+A    Select all visible items',
                '', 'Display', 's         Sort by name or size', 'a         Switch content / allocated size',
                'h         Show or hide dotfiles', 'r         Rescan', 'i         EraseDisk Fastfetch',
                '', 'File actions', 'v         Preview file', 't         Move selected to Trash',
                'Del       Sudo delete selected (prompts password)', 'X         Permanently delete selected',
                '', 'Share is the percentage of the scanned root.',
                'Allocated size counts disk blocks. Content size counts file lengths.']
            offset = 0
            while True:
                h,w = win.getmaxyx()
                win.erase()
                put(0,' Keyboard controls',ink|curses.A_BOLD)
                for y,line in enumerate(keys[offset:offset+max(1,h-3)],2):
                    put(y,line,curses.A_BOLD if line in ('Navigation','Display','File actions') else 0,1)
                put(h-1,'↑↓ Scroll   Esc / ? Back',accent)
                key = win.getch()
                if key in (27,ord('?'),ord('q'),10):
                    break
                if key in (curses.KEY_DOWN,curses.KEY_UP):
                    offset = max(0,min(max(0,len(keys)-max(1,h-3)),offset+(1 if key==curses.KEY_DOWN else -1)))
        elif k in (curses.KEY_DC, ord('X'), ord('t')) and (selected or selected_paths):
            if removing:
                continue
            if args.read_only:
                message = 'Read-only mode. Relaunch without --read-only to remove items.'
                continue
            if not done:
                message = 'Wait for the scan to finish before removing items.'
                continue
            
            # Build list of paths to remove
            paths_to_remove = set(selected_paths)
            if selected and selected.path != root and root in selected.path.parents:
                paths_to_remove.add(selected.path)
            
            # Filter out protected paths
            protected_paths = {p for p in paths_to_remove if p == root or root not in p.parents}
            paths_to_remove -= protected_paths
            
            if not paths_to_remove:
                message = 'Select a file or folder below the browsing root.'
                continue
            
            trash = k == ord('t')
            use_sudo = k == curses.KEY_DC  # Delete key = use sudo
            
            if not confirm_removal(paths_to_remove, trash):
                message = 'Removal canceled'
                continue
            
            removing = True
            if len(paths_to_remove) == 1 and not use_sudo:
                # Single item without sudo - use original path
                threading.Thread(target=remove_in_background, 
                                args=(selected, root, parents, trash)).start()
            else:
                # Multiple items or sudo - use new multi-remove
                threading.Thread(target=remove_multiple_in_background,
                                args=(paths_to_remove, root, trash, use_sudo)).start()

        elif k == ord(' ') and selected and not finding and not disks:
            # Space to toggle multi-selection
            if selected.path != root and root in selected.path.parents:
                if selected.path in selected_paths:
                    selected_paths.remove(selected.path)
                else:
                    selected_paths.add(selected.path)
                message = f'{len(selected_paths)} item{"s" if len(selected_paths)!=1 else ""} selected'

        elif k == 1 and selected and not finding and not disks:  # Ctrl+A
            # Select all visible items
            for n, _ in rows:
                if n.path != root and root in n.path.parents:
                    selected_paths.add(n.path)
            message = f'{len(selected_paths)} items selected'


def main():
    parser = argparse.ArgumentParser(description='EraseDisk · Browse Linux disk usage and live system information.')
    parser.add_argument('directory', nargs='?', type=Path, default=None)
    parser.add_argument('--no-motion', action='store_true', help='Disable animated transitions and scan indicator')
    parser.add_argument('--system', action='store_true', help='Browse / and traverse mounted storage (default without a directory)')
    parser.add_argument('--disks', action='store_true')
    parser.add_argument('--read-only', action='store_true')
    parser.add_argument('--version', action='version', version='0.1.2')
    args = parser.parse_args()
    if args.system and args.directory is not None:
        parser.error('--system starts at / and takes no directory argument')
    args.system = args.directory is None
    if args.system:
        args.directory = Path('/')
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.exit(2, 'disk-explorer requires an interactive terminal.\n')
    if not args.directory.is_dir():
        parser.error('Choose an existing directory')
    curses.wrapper(ui, args)


if __name__ == '__main__':
    main()

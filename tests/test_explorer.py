import os
import queue
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from explorer import remove, scan


class FilesystemTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / '.hidden'
        self.path.write_bytes(b'abc')

    def snapshot(self):
        events = queue.Queue()
        scan(self.root, events, threading.Event())
        self.nodes, self.parents = {}, {}
        while True:
            event, parent, node = events.get_nowait()
            if event == 'done':
                return
            self.assertEqual(event, 'add')
            self.nodes[node.path] = node
            self.parents[node.path] = parent

    def delete(self, path, trash=False, readonly=False):
        remove(self.nodes[path], self.root, self.parents, trash, readonly)

    def test_accounting(self):
        os.link(self.path, self.root / 'alias')
        (self.root / 'loop').symlink_to(self.root)
        with (self.root / 'sparse').open('wb') as f:
            f.truncate(1 << 24)
        self.snapshot()
        aliases = [self.nodes[self.path], self.nodes[self.root / 'alias']]
        self.assertEqual(sum(n.logical for n in aliases), 6)
        self.assertEqual(sum(n.allocated for n in aliases), self.path.stat().st_blocks*512)
        self.assertLess(self.nodes[self.root / 'sparse'].allocated, 1 << 24)
        self.delete(self.root / 'loop')
        self.assertTrue(self.path.exists())

    def test_protection(self):
        self.snapshot()
        with self.assertRaises(ValueError):
            self.delete(self.path, readonly=True)
        with self.assertRaises(ValueError):
            self.delete(self.root)
        with patch('explorer.mounts', return_value={self.path: 'bind'}), self.assertRaises(ValueError):
            self.delete(self.path)
        self.path.rename(self.root / 'old')
        self.path.touch()
        with self.assertRaises(ValueError):
            self.delete(self.path)
        self.assertTrue(self.path.exists())

    def test_trash_failure(self):
        self.snapshot()
        with patch('explorer.subprocess.run', side_effect=FileNotFoundError), self.assertRaises(FileNotFoundError):
            self.delete(self.path, trash=True)
        self.assertTrue(self.path.exists())

    def test_real_trash(self):
        self.snapshot()
        with patch.dict(os.environ, HOME=str(self.root), XDG_DATA_HOME=str(self.root/'data')):
            self.delete(self.path, trash=True)
        self.assertFalse(self.path.exists())
        self.assertEqual((self.root/'data/Trash/files/.hidden').read_bytes(), b'abc')

    def test_directory_removal(self):
        directory = self.root / 'folder'
        directory.mkdir()
        (directory / 'link').symlink_to(self.path)
        self.snapshot()
        self.delete(directory)
        self.assertFalse(directory.exists())
        self.assertTrue(self.path.exists())

    def test_cancel(self):
        stop = threading.Event()
        stop.set()
        events = queue.Queue()
        scan(self.root, events, stop)
        self.assertTrue(events.empty())

    def test_cli(self):
        cli = Path(__file__).resolve().parents[1] / 'explorer.py'
        for option in ('--version', '--help'):
            subprocess.run([cli, option], check=True, capture_output=True)
        result = subprocess.run([cli], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b'interactive terminal', result.stderr)

    def test_system_mounts(self):
        storage = self.root/'storage'
        virtual = self.root/'kernel'
        for folder in [storage, virtual]:
            folder.mkdir()
            (folder/'file').touch()
        for system in (True, False):
            events = queue.Queue()
            with patch('explorer.mounts', return_value={storage:'ext4',virtual:'proc'}):
                scan(self.root, events, threading.Event(), system)
            paths = {n.path for event, _, n in events.queue if event == 'add'}
            self.assertEqual(storage/'file' in paths, system)
            self.assertNotIn(virtual/'file', paths)

    def test_preview(self):
        from explorer import preview
        self.snapshot()
        self.assertEqual(preview(self.nodes[self.path]), ['abc'])
        self.path.write_bytes(bytes(range(16)))
        self.assertIn('00 01 02', preview(self.nodes[self.path])[0])

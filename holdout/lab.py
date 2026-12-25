"""Helpers for the holdout checks: tiny projects, the tool from outside, and answers that do not come from it."""
import codecs
import fcntl
import hashlib
import json
import os
import pty
import re
import select
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# An explicit list, so that no token of the owner can reach a check or its output.
PATH = os.pathsep.join([os.path.dirname(os.path.realpath(sys.executable)), '/usr/bin', '/bin', '/usr/sbin', '/sbin'])
OUTCOMES = {'caught', 'missed', 'invalid', 'timeout', 'harmless'}
PROFILE = '''(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath (param "BOX")) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/dtracehelper") (regex #"^/dev/fd/"))
(deny file-read* (subpath (param "SRC")))
(deny signal)
(allow signal (target same-sandbox))
(deny appleevent-send)
'''


def git(folder, *args, check=True):
    env = {'PATH': PATH, 'HOME': '/var/empty', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_SYSTEM': '/dev/null'}
    settings = ['-c', 'user.name=Holdout', '-c', 'user.email=holdout@example.invalid', '-c', 'init.defaultBranch=main']
    done = subprocess.run(['git', *settings, *args], cwd=folder, env=env, capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError(f'git {args}: {done.stdout}{done.stderr}')
    return done.stdout


def put(folder, files):
    for name, text in files.items():
        path = Path(folder, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def commit(folder, message, files=None):
    put(folder, files or {})
    git(folder, 'add', '-A')
    git(folder, 'commit', '-q', '--allow-empty', '-m', message)
    return git(folder, 'rev-parse', 'HEAD').strip()


def walk(top):
    """Every entry under top, .git included: kind and mode, time, and bytes or link target."""
    seen = {}
    for folder, folders, files in os.walk(top):
        for name in ['.', *folders, *files]:
            path = os.path.join(folder, name)
            info = os.lstat(path)
            body = ''
            if os.path.islink(path):
                body = os.readlink(path)
            elif os.path.isfile(path):
                body = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            seen[os.path.relpath(path, top)] = (info.st_mode, info.st_mtime_ns, body)
    return seen


def processes(mark):
    return [int(pid) for pid in subprocess.run(['/usr/bin/pgrep', '-f', mark], capture_output=True, text=True).stdout.split()]


def gone(mark, seconds=10):
    end = time.time() + seconds
    while processes(mark) and time.time() < end:
        time.sleep(0.5)
    return not processes(mark)


class Lab(unittest.TestCase):
    source = None  # each class says where its expected answers come from

    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        # The words spec and test, and the space, are here on purpose: only the path inside the project decides what is a test.
        self.base = Path(tempfile.mkdtemp(prefix='spec test ', dir=ROOT / 'tmp'))
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.temp = self.base / 'temp'
        self.home = self.base / 'home'
        self.temp.mkdir()
        self.home.mkdir()
        self.record = self.base / 'record.jsonl'

    def project(self, files, name='project'):
        folder = self.base / name
        folder.mkdir()
        git(folder, 'init', '-q')
        commit(folder, 'Start', files)
        return folder

    def start(self, project, *options, cwd=None):
        # HOME is ours, so that a default record never reaches the owner's.
        env = {'PATH': PATH, 'HOME': str(self.home), 'TMPDIR': str(self.temp), 'LANG': 'en_US.UTF-8',
               'PYTHONPATH': str(ROOT), 'PYTHONDONTWRITEBYTECODE': '1', 'HOLDOUT_LEAK': 'leaked'}
        return subprocess.Popen([sys.executable, '-m', 'fault_planter', str(project), *map(str, options)], cwd=cwd or self.base,
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)

    def plant(self, project, *options, code=None, cwd=None, record=True):
        """Runs the tool. Returns exit status, JSON (None without --json), standard output, standard error."""
        if record:
            options += ('--record', self.record)
        run = self.start(project, *options, cwd=cwd)
        try:
            out, err = run.communicate(timeout=300)
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            self.fail(f'fault_planter did not end in 300 seconds: {options}')
        finally:
            run.stdout.close()
            run.stderr.close()
        self.there(err)
        self.assertNotIn('Traceback', err)
        self.assertIn(run.returncode, (0, 1) if code is None else (code,), f'exit status, standard error was:\n{err}\nstandard output was:\n{out}')
        data = json.loads(out) if '--json' in options and code != 2 else None
        return run.returncode, data, out, err

    def there(self, err):
        if re.search(r'No module named .?fault_planter', err):
            self.fail('the program fault_planter does not exist yet')

    def shell(self, folder, command, source, seconds=60):
        """Runs a command in a folder that is alone in its box, contained. Returns exit status (None when it hangs) and output."""
        box = Path(folder).parent
        self.assertTrue(box.is_relative_to(self.base) and box != self.base)
        for name in ('home', 'temp'):
            (box / name).mkdir(exist_ok=True)
        env = {'PATH': PATH, 'HOME': str(box / 'home'), 'TMPDIR': str(box / 'temp'), 'LANG': 'en_US.UTF-8'}
        run = subprocess.Popen(['/usr/bin/sandbox-exec', '-D', f'BOX={box}', '-D', f'SRC={source}', '-p', PROFILE, '/bin/sh', '-c', command],
                               cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            output = run.communicate(timeout=seconds)[0]
            return run.returncode, output
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            run.communicate()
            return None, ''

    def fresh(self, project):
        """A new copy without .git and without what a build left, so that no cache can hide an edit."""
        box = Path(tempfile.mkdtemp(prefix='hand ', dir=self.base))
        shutil.copytree(project, box / 'copy', symlinks=True, ignore=shutil.ignore_patterns('.git', 'build', '__pycache__', 'runs'))
        return box / 'copy'

    def by_hand(self, project, fault, checks=('make test',), build='python3 -m compileall -q .', seconds=60):
        """Makes the reported edit in a fresh copy and runs the project's own checks: outcome, failing names, failing commands."""
        copy = self.fresh(project)
        lines = (copy / fault['file']).read_text().split('\n')
        old = lines[fault['line'] - 1]
        self.assertEqual(old.strip(), fault['before'], f"{fault['file']}:{fault['line']} is not the line that the tool reports")
        self.assertNotEqual(fault['before'], fault['after'])
        lines[fault['line'] - 1] = old[:len(old) - len(old.lstrip())] + fault['after']
        (copy / fault['file']).write_text('\n'.join(lines))
        return self.judge(copy, project, checks, build, seconds)

    def judge(self, copy, project, checks=('make test',), build='python3 -m compileall -q .', seconds=60):
        if self.shell(copy, build, project)[0] != 0:
            return 'invalid', set(), []
        names, failed = set(), []
        for command in checks:
            status, output = self.shell(copy, command, project, seconds)
            if status is None:
                return 'timeout', set(), []
            names |= set(re.findall(r'^not ok \d+ - (.+)$', output, re.M))
            if status:
                failed.append(command)
        return 'caught' if failed else 'missed', names, failed

    def agree(self, project, data, **how):
        """Every reported outcome is what the same edit by hand gives."""
        self.assertTrue(data['faults'], 'nothing was planted')
        for fault in data['faults']:
            outcome, names, failed = self.by_hand(project, fault, **how)
            told = fault['outcome'], set(fault['checks']), fault['commands']
            self.assertEqual(told, (outcome, names, failed), fault)
        for key in OUTCOMES:
            self.assertEqual(data['summary'][key], sum(f['outcome'] == key for f in data['faults']), key)


def quote(path):
    return shlex.quote(str(path))


class Screen:
    """What a terminal shows after some bytes: a very small reading of escapes. Rows that scroll away are kept."""
    TOKEN = re.compile(r'\x1b\[([?\d;:]*)([@-~])|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[^\[\]]|[^\x1b]')

    def __init__(self, width, height=24):
        self.width, self.height, self.rows, self.row, self.col, self.top = width, height, [{}], 0, 0, 0
        self.fg = self.bg = None
        self.cursor, self.rest, self.decode = True, '', codecs.getincrementaldecoder('utf-8')('replace').decode
        self.colours, self.odd, self.over = set(), set(), []  # all ever set, what is not understood, what is too wide

    def feed(self, data):
        text, at = self.rest + self.decode(data), 0
        while at < len(text) and (found := self.TOKEN.match(text, at)):
            at = found.end()
            if found[2]:
                self.escape(found[1], found[2], found[0])
            elif len(found[0]) > 1:
                self.odd.add(found[0])
            else:
                self.put(found[0])
        self.rest = text[at:]  # an escape that is cut in two by a read
        return self

    def put(self, char):
        if char == '\n':
            self.move(self.row + 1, self.col, scroll=True)
        elif char == '\r':
            self.col = 0
        elif char == '\b':
            self.col = max(0, self.col - 1)
        elif char < ' ':
            self.odd.add(char)
        elif not unicodedata.combining(char):
            size = 2 if unicodedata.east_asian_width(char) in 'WF' else 1
            if self.col + size > self.width:
                self.over.append(self.text(self.row))
                self.move(self.row + 1, 0, scroll=True)
            for part in range(size):  # the second half of a wide letter is a cell without text
                self.rows[self.row][self.col + part] = ('' if part else char, self.fg, self.bg)
            self.col += size

    def move(self, row, col, scroll=False):
        last = self.top + self.height - 1
        if scroll and row > last:
            self.top, last = self.top + 1, last + 1
        self.row, self.col = min(max(row, self.top), last), min(max(col, 0), self.width - 1)
        self.rows += [{} for _ in range(self.row + 1 - len(self.rows))]

    def escape(self, given, kind, whole):
        if kind == 'm':
            return self.paint([int(n or 0) for n in re.split('[;:]', given)], whole)
        if given[:1] == '?':
            if given == '?25':
                self.cursor = kind == 'h'
            elif given not in ('?7', '?2026'):  # wrapping, which over sees anyway, and frames shown at once
                self.odd.add(whole)
            return
        numbers = [int(n or 0) for n in given.split(';')]
        first = max(numbers[0], 1)
        if kind in 'ABEF':
            self.move(self.row + (first if kind in 'BE' else -first), 0 if kind in 'EF' else self.col)
        elif kind in 'CD':
            self.move(self.row, self.col + (first if kind == 'C' else -first))
        elif kind == 'G':
            self.move(self.row, first - 1)
        elif kind == 'H':
            self.move(self.top + first - 1, max([*numbers, 1][1], 1) - 1)
        elif kind == 'K' or kind == 'J' and numbers[0] in (0, 2):
            start = 0 if numbers[0] else self.col
            for col in range(0 if numbers[0] == 2 else start, self.col + 1 if numbers[0] == 1 else self.width):
                self.rows[self.row].pop(col, None)
                if self.bg:
                    self.rows[self.row][col] = (' ', None, self.bg)
            if kind == 'J':
                self.rows[self.top if numbers[0] else self.row + 1:] = [{} for _ in range(self.row + 1 - self.top)] if numbers[0] else []
        else:
            self.odd.add(whole)

    def paint(self, numbers, whole):
        while numbers:
            n = numbers.pop(0)
            if n in (0, 39):
                self.fg = None
            if n in (0, 49):
                self.bg = None
            if n in (38, 48):
                colour = tuple(numbers[1:4]) if numbers[:1] == [2] and len(numbers) > 3 else whole
                del numbers[:4 if numbers[:1] == [2] else 2]
            elif 30 <= n < 48 and n != 39 or 90 <= n < 108:
                colour = whole  # one of the 16 colours that the terminal chooses
            else:
                if n not in (0, 1, 3, 4, 22, 23, 24, 39, 49):
                    self.odd.add(whole)  # faint and reverse change a colour
                continue
            self.colours.add(colour)
            if n < 40 or 90 <= n < 98:
                self.fg = colour
            else:
                self.bg = colour

    def text(self, row):
        cells = self.rows[row]
        return ''.join(cells.get(col, (' ',))[0] for col in range(max(cells, default=-1) + 1)).rstrip()

    def lines(self):
        return [self.text(row) for row in range(len(self.rows))]


def on_terminal(command, env, folder, out=None, err=None, width=80, height=24, then=None, seconds=300):
    """Runs a program with a real terminal of its own. out and err name a stream that does not go there: 'pipe' or 'file'.

    then(bytes so far) gives keys to type, once. Returns the exit status, the bytes of terminal, out and err, and the timed reads."""
    ours, theirs = pty.openpty()
    fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack('HHHH', height, width, 0, 0))
    sinks, reads, got = {}, [], {ours: b''}
    for name, kind in ('out', out), ('err', err):
        if kind == 'pipe':
            sinks[name] = os.pipe()
            got[sinks[name][0]] = b''
        elif kind == 'file':
            path = Path(folder, name + '.txt')
            sinks[name] = (path, os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY))

    def own():
        # The terminal belongs to the program, so a typed Ctrl-C becomes a real signal. The one who runs us may ignore it.
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        signal.signal(signal.SIGINT, signal.SIG_DFL)

    run = subprocess.Popen(command, cwd=folder, env=env, stdin=theirs, stdout=sinks.get('out', (0, theirs))[1],
                           stderr=sinks.get('err', (0, theirs))[1], start_new_session=True, preexec_fn=own)
    end, live = time.monotonic() + seconds, list(got)
    try:
        while True:
            ended = run.poll() is not None
            ready = select.select(live, [], [], 0 if ended else 0.05)[0]
            for source in ready:
                data = os.read(source, 65536)
                got[source] += data
                if not data:  # macOS takes the terminal away when the program ends
                    live.remove(source)
                if source == ours:
                    reads.append((time.monotonic(), data))
            if then and (keys := then(got[ours])):
                os.write(ours, keys)
                then = None
            if ended and not ready:
                break
            if time.monotonic() > end:
                raise AssertionError(f'the program did not end in {seconds} seconds')
    finally:
        if run.poll() is None:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
        for fd in ours, theirs, *(s[1] for s in sinks.values()), *(s[0] for s in sinks.values() if isinstance(s[0], int)):
            os.close(fd)
    streams = {name: Path(s[0]).read_bytes() if isinstance(s[0], Path) else got[s[0]] for name, s in sinks.items()}
    return {'code': run.returncode, 'tty': got[ours], 'reads': reads, **streams}

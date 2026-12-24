"""Helpers for the holdout checks: tiny projects, the tool from outside, and answers that do not come from it."""
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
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

"""The copy of the project, the sandbox, and the commands that run in it."""
import hashlib, os, shutil, signal, stat, subprocess, tempfile, time

from . import drawing

PROFILE = """(version 1)
(allow default)
(deny network*)
(allow network-outbound (remote ip "localhost:*"))
(allow network-bind network-inbound (local ip "localhost:*"))
(allow network* (local unix-socket (subpath (param "BOX"))) (remote unix-socket (subpath (param "BOX"))))
(deny file-write*)
(allow file-write* (subpath (param "BOX")) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/dtracehelper") (regex #"^/dev/fd/"))
(deny file-read* (subpath (param "PROJECT")))
CLOSED(allow file-read* (subpath (param "BOX")))
(deny signal)
(allow signal (target same-sandbox))
(deny appleevent-send)
"""
# A fault can print without end, and that must not fill the disk before the time limit ends it.
MOST_OUTPUT = 64 * 1024 * 1024


class Stop(Exception):
    """The run cannot be made or trusted: status 2."""


def witness(top):
    """Content, mode and time of every entry, so that any change to the project shows."""
    seen = {}
    for folder, folders, files in os.walk(top):
        for path in [folder] + [os.path.join(folder, name) for name in folders + files]:
            try:
                info = os.lstat(path)
                content = ''
                if stat.S_ISLNK(info.st_mode):
                    content = os.readlink(path)
                elif stat.S_ISREG(info.st_mode):
                    with open(path, 'rb') as f:
                        content = hashlib.file_digest(f, 'sha256').hexdigest()
                seen[path] = info.st_mode, info.st_mtime_ns, content
            except OSError as error:
                seen[path] = error.errno
    return seen


def git(folder, *words, given=''):
    """git without the user's configuration, hooks or signing. The text goes to its standard input."""
    env = {'PATH': os.environ.get('PATH', os.defpath), 'LC_ALL': 'C', 'GIT_OPTIONAL_LOCKS': '0',
           'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}
    config = ['core.hooksPath=/dev/null', 'core.fsmonitor=false', 'commit.gpgSign=false', 'gc.auto=0',
              'maintenance.auto=false', 'user.name=fault-planter', 'user.email=fault-planter@localhost']
    done = subprocess.run(['git', '-C', folder, *[w for c in config for w in ('-c', c)], *words], env=env,
                          input=os.fsencode(given), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode:
        raise Stop(f'git {words[0]} fails: {os.fsdecode(done.stderr).strip()}')
    return os.fsdecode(done.stdout)


def main_checkout(project):
    """What git does not ignore in the main checkout of a linked worktree. An editable install that points there would
    make every fault look missed. What git ignores stays open, since tools such as .venv are there."""
    first, second, *_ = git(project, 'worktree', 'list', '--porcelain').split('\n')
    main = os.path.realpath(first.removeprefix('worktree '))
    if main == project or second == 'bare' or not os.path.lexists(main + '/.git'):
        return []
    names = git(main, 'ls-files', '-z', '--cached', '--others', '--exclude-standard').split('\0')
    tops = [f'{main}/{top}' for top in sorted({name.split('/')[0] for name in names if name})]
    # The sandbox looks at where a link leads, so closing the link itself does nothing.
    return [top for top in tops if not os.path.islink(top)]


def commands_env(home, tmp, extra):
    """Only what a toolchain needs, so no token of the user reaches faulty code."""
    real = os.path.expanduser('~')
    env = {'PATH': os.environ.get('PATH', os.defpath), 'LANG': os.environ.get('LANG', 'en_US.UTF-8'),
           'HOME': home, 'TMPDIR': tmp, 'PYTHONDONTWRITEBYTECODE': '1'}
    go = os.environ.get('GOPATH', real + '/go').split(os.pathsep)[0]
    for name, usual in (('PYENV_ROOT', real + '/.pyenv'), ('RUSTUP_HOME', real + '/.rustup'),
                        ('GOMODCACHE', go + '/pkg/mod')):
        place = os.environ.get(name, usual)
        if os.path.isdir(place):
            env[name] = place
    return env | extra


def make_box(project, extra_env, sandbox):
    """Copies the project, with its history, into a new folder that also holds HOME and TMPDIR."""
    temp = os.path.realpath(tempfile.gettempdir())
    if (temp + '/').startswith(project + '/'):
        raise Stop('the temporary folder is inside the project, set TMPDIR to another place')
    path = tempfile.mkdtemp(prefix='fp-', dir=temp)
    box = {'path': path, 'src': path + '/src', 'project': project, 'sandbox': sandbox, 'ran': 0,
           'env': commands_env(path + '/home', path + '/tmp', extra_env)}
    try:
        box['closed'] = main_checkout(project) if sandbox else []
        os.mkdir(path + '/home')
        os.mkdir(path + '/tmp')
        shutil.copytree(project, box['src'], symlinks=True, ignore=not_copied)
        git(project, 'clone', '-q', '--no-hardlinks', '--no-checkout', '--template=', project, path + '/clone')
        os.rename(path + '/clone/.git', box['src'] + '/.git')
        git(box['src'], 'remote', 'remove', 'origin')
        # The clone does not bring the project's private ignore list along.
        private = os.path.join(project, git(project, 'rev-parse', '--git-path', 'info/exclude').strip())
        if os.path.isfile(private):
            os.makedirs(box['src'] + '/.git/info', exist_ok=True)
            shutil.copyfile(private, box['src'] + '/.git/info/exclude')
        # reset fills the index first, so that files which are tracked and also ignored stay tracked.
        git(box['src'], 'reset', '-q')
        git(box['src'], 'add', '-A')
        git(box['src'], 'commit', '-q', '--no-verify', '--allow-empty', '-m', 'the project as found')
        box['tracked'] = [name for name in git(box['src'], 'ls-files', '-z').split('\0') if name]
    except BaseException as error:
        remove_box(box)
        if isinstance(error, OSError):
            raise Stop(f'the project cannot be copied: {error}')
        raise
    return box


def not_copied(folder, names):
    """History is cloned instead, and a socket or a pipe cannot be copied."""
    def odd(name):
        mode = os.lstat(os.path.join(folder, name)).st_mode
        return not (stat.S_ISREG(mode) or stat.S_ISDIR(mode) or stat.S_ISLNK(mode))
    return [name for name in names if name == '.git' or odd(name)]


def ignore_signals():
    for number in signal.SIGINT, signal.SIGTERM, signal.SIGHUP:
        signal.signal(number, signal.SIG_IGN)


def remove_box(box):
    ignore_signals()
    try:
        shutil.rmtree(box['path'])
    except OSError:
        # Go's module cache and some projects hold read-only folders.
        for folder, folders, files in os.walk(box['path']):
            for path in [os.path.join(folder, name) for name in folders + files]:
                if hasattr(os, 'lchflags'):
                    os.lchflags(path, 0)
                if not os.path.islink(path):
                    os.chmod(path, 0o700)
        shutil.rmtree(box['path'], ignore_errors=True)
    if os.path.exists(box['path']):
        drawing.error(f"fault-planter: could not remove {box['path']}")


def run(box, command, limit=None, network=False):
    """Runs one command in the copy. Gives its exit status, or None when it ran too long, its time and its output."""
    words = ['/bin/sh', '-c', command]
    if box['sandbox']:
        profile = ''.join(line for line in PROFILE.splitlines(True) if not (network and 'network' in line))
        closed = {f'CLOSED{number}': path for number, path in enumerate(box['closed'])}
        profile = profile.replace('CLOSED', ''.join(f'(deny file-read* (subpath (param "{key}")))\n' for key in closed))
        words = ['/usr/bin/sandbox-exec', '-p', profile, '-D', 'BOX=' + box['path'],
                 '-D', 'PROJECT=' + box['project'],
                 *[word for key, path in closed.items() for word in ('-D', f'{key}={path}')], *words]
    start = time.monotonic()
    # In the box, so that an interrupt before its name is gone leaves nothing behind.
    with tempfile.TemporaryFile(dir=box['path']) as out:
        process = subprocess.Popen(['nice', *words], cwd=box['src'], env=box['env'], stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            while process.poll() is None:
                if limit is not None and time.monotonic() - start > limit or os.fstat(out.fileno()).st_size > MOST_OUTPUT:
                    break
                time.sleep(0.02)
            code = process.returncode
            took = time.monotonic() - start
        finally:
            end_all(box, process)
            box['ran'] = int(time.time())
        out.seek(0)
        return code, took, out.read(MOST_OUTPUT).decode('utf-8', 'replace')


def end_all(box, process):
    """Ends the process group, then whatever left the group but still works in the box."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    process.wait()
    lsof = shutil.which('lsof', path='/usr/sbin:/usr/bin')
    for _ in range(5 if lsof else 0):
        listed = subprocess.run([lsof, '-w', '-u', str(os.getuid()), '-a', '-d', 'cwd', '-Fpn'],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
        found, pid = [], None
        for line in os.fsdecode(listed).splitlines():
            if line[0] == 'p':
                pid = int(line[1:])
            elif line[0] == 'n' and line[1:].startswith(box['path'] + '/'):
                found.append(pid)
        if not found:
            return
        for pid in found:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def prove_sandbox(box):
    """Tries a forbidden write and a forbidden read, because a profile that looks right can still be wrong."""
    outside = tempfile.mkdtemp(prefix='fp-', dir=os.path.dirname(box['path']))
    try:
        box['env'] |= {'FP_OUT': outside, 'FP_PROJECT': box['project'], 'FP_MAIN': (box['closed'] or [box['project']])[-1]}
        output = run(box, 'echo works > "$TMPDIR/probe" && cat "$TMPDIR/probe"; echo x > "$FP_OUT/probe"; '
                          'ls "$FP_PROJECT" && echo leaks; ls "$FP_MAIN" && echo leaks')[2]
        if 'works' not in output.splitlines():
            raise Stop(f'the sandbox does not start here: {output.strip()}')
        if os.listdir(outside) or 'leaks' in output.splitlines():
            raise Stop('the sandbox does not hold: a forbidden write or read worked')
    finally:
        for name in 'FP_OUT', 'FP_PROJECT', 'FP_MAIN':
            del box['env'][name]
        shutil.rmtree(outside)


def state(box, name):
    """Content and mode of a file in the copy, or None when it is no plain file."""
    path = os.path.join(box['src'], name)
    try:
        info = os.lstat(path)
        if stat.S_ISREG(info.st_mode):
            with open(path, 'rb') as f:
                return f.read(), stat.S_IMODE(info.st_mode)
    except OSError:
        pass
    return None


def put(box, files):
    """Writes files into the copy, or removes those with None. Build caches compare times, so a write waits until the
    whole second in which the last command ended is over."""
    while files and int(time.time()) <= box['ran']:
        time.sleep(0.01)
    for name, kept in files.items():
        path = os.path.join(box['src'], name)
        # This write is not in the sandbox. A check may have left a link here that points outside.
        if os.path.realpath(os.path.dirname(path)) != os.path.dirname(path):
            raise Stop(f'a check replaced the folder of {name} with a link')
        if os.path.isdir(path) and not os.path.islink(path):
            raise Stop(f'a check replaced {name} with a folder')
        if os.path.lexists(path):
            os.unlink(path)
        if kept:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(kept[0])
            os.chmod(path, kept[1])
        else:
            try:
                os.removedirs(os.path.dirname(path))
            except OSError:
                pass  # the folder is in use


def put_back(box, wanted):
    put(box, {name: kept for name, kept in wanted.items()
              if (state(box, name) != kept if kept else os.path.lexists(os.path.join(box['src'], name)))})

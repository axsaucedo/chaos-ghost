"""Small projects in a temporary folder, and the real program started on them."""
import errno, os, shutil, signal, subprocess, sys, tempfile, threading, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = ['git', '-c', 'user.name=t', '-c', 'user.email=t@localhost', '-c', 'commit.gpgSign=false']


def contained():
    """Whether a sandbox holds us already. It is tried and not asked, because anybody can set a variable."""
    try:
        tempfile.TemporaryFile(dir='/tmp').close()
    except PermissionError as error:
        return error.errno == errno.EPERM  # what a sandbox says, while a file's mode gives EACCES
    return False


# macOS refuses a sandbox inside another one with a different box. Then the outer one contains the faults.
CONTAINED = contained()
outside_only = unittest.skipIf(CONTAINED, 'about containment, and a sandbox cannot start inside this one')


class Case(unittest.TestCase):
    def setUp(self):
        # The system's temporary folder. In a sandbox a repository made inside the project's own folder is refused.
        self.dir = tempfile.mkdtemp(prefix='check-')
        self.addCleanup(shutil.rmtree, self.dir)
        self.boxes = self.dir + '/boxes'
        os.mkdir(self.boxes)

    def git(self, folder, *words):
        env = os.environ | {'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1'}
        return subprocess.run([*GIT, '-C', folder, *words], env=env, check=True, capture_output=True, text=True).stdout

    def project(self, files, name='project'):
        """A repository with these files, or with a copy of an example folder."""
        path = f'{self.dir}/{name}'
        if isinstance(files, str):
            shutil.copytree(f'{ROOT}/examples/{files}', path)
        else:
            for file, text in files.items():
                os.makedirs(os.path.dirname(f'{path}/{file}'), exist_ok=True)
                with open(f'{path}/{file}', 'w') as f:
                    f.write(text)
        self.git(self.dir, 'init', '-q', '-b', 'main', path)
        self.git(path, 'add', '-A')
        self.git(path, 'commit', '-q', '-m', 'start')
        return path

    def start(self, project, *options, env={}, **more):
        # Never the user's own record. A new one for each run, unless the check asks for one.
        if not {'--record', 'HOME'} & {*options, *env}:
            options += '--record', tempfile.mkdtemp(dir=self.dir) + '/record.jsonl'
        if CONTAINED:
            options += '--no-sandbox',
        usual = {'text': True, 'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE}
        process = subprocess.Popen([sys.executable, '-m', 'fault_planter', project, *options], cwd=ROOT,
                                   env=os.environ | {'TMPDIR': self.boxes} | env, stdin=subprocess.DEVNULL, **usual | more)
        # A fault in our own code can make the tool wait for ever. None takes a third of this, also on a busy machine.
        late = []

        def end(number):
            if process.poll() is None:
                late.append(number)
                process.send_signal(number)
        self.addCleanup(self.assertEqual, late, [], 'the tool did not end in five minutes')
        for seconds, number in (300, signal.SIGTERM), (330, signal.SIGKILL):
            timer = threading.Timer(seconds, end, [number])
            timer.start()
            self.addCleanup(timer.cancel)
        return process

    def tool(self, project, *options, env={}):
        process = self.start(project, *options, env=env)
        out, err = process.communicate()
        return process.returncode, out, err

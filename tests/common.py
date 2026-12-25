"""Small projects in a temporary folder, and the real program started on them."""
import os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = ['git', '-c', 'user.name=t', '-c', 'user.email=t@localhost', '-c', 'commit.gpgSign=false']


class Case(unittest.TestCase):
    def setUp(self):
        os.makedirs(ROOT + '/tmp', exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix='check-', dir=ROOT + '/tmp')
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
        usual = {'text': True, 'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE}
        return subprocess.Popen([sys.executable, '-m', 'fault_planter', project, *options], cwd=ROOT,
                                env=os.environ | {'TMPDIR': self.boxes} | env, stdin=subprocess.DEVNULL, **usual | more)

    def tool(self, project, *options, env={}):
        process = self.start(project, *options, env=env)
        out, err = process.communicate()
        return process.returncode, out, err

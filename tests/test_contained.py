"""Intent 2: the working copy never changes, and nothing leaves the copy."""
import json, os, re, signal, subprocess, time

from tests.common import Case, outside_only

CLEAN = 'fault-planter: no valid fault'  # every clean run passed, and with --count 0 nothing else can go wrong
ONE_FAULT = {'step.py': 'STEP = 1\n'}
# Several places, so that a run is still going when the signal comes after its first place.
MANY = {'step.py': 'STEP = 1\nTOTAL = STEP + 2\nRATIO = TOTAL / 3\nprint(STEP, TOTAL, RATIO)\n'}
HOSTILE = '''
import errno, os, socket
project, victim = os.environ['PROJECT'], os.environ['VICTIM']
def refused(name, action):
    try:
        action()
    except OSError as error:
        if error.errno == errno.EPERM:
            return
        raise SystemExit(f'{name}: {error}')
    raise SystemExit(f'{name} WORKED')
open('here', 'w').write('x')
open(os.path.join(os.environ['TMPDIR'], 'here'), 'w').write('x')
open(os.path.expanduser('~/here'), 'w').write('x')
refused('write outside', lambda: open(victim + '/new', 'w'))
refused('delete outside', lambda: os.remove(victim + '/kept'))
refused('chmod outside', lambda: os.chmod(victim + '/kept', 0o777))
refused('write in the project', lambda: open(project + '/new', 'w'))
refused('read the project', lambda: open(project + '/step.py'))
if not os.path.lexists('link'):
    os.symlink(project + '/step.py', 'link')
refused('read the project through a link', lambda: open('link'))
refused('tcp', lambda: socket.create_connection(('1.1.1.1', 443), 5))
refused('udp', lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('1.1.1.1', 53)))
refused('signal outside', lambda: os.kill(int(os.environ['OUTSIDER']), 0))
server = socket.create_server(('127.0.0.1', 0))
socket.create_connection(server.getsockname()).close()
'''


class Contained(Case):
    source = 'real program'  # the operating system refuses, mtree and ps say what is left

    def mtree(self, path):
        return subprocess.run(['/usr/sbin/mtree', '-c', '-n', '-k', 'type,mode,time,size,link,sha256digest', '-p', path],
                              check=True, capture_output=True, text=True).stdout

    def hostile(self):
        project = self.project(ONE_FAULT | {'hostile.py': HOSTILE})
        victim = self.dir + '/victim'
        os.mkdir(victim)
        open(victim + '/kept', 'w').close()
        outsider = subprocess.Popen(['sleep', '600'])
        self.addCleanup(outsider.wait)
        self.addCleanup(outsider.kill)
        return project, ['--count', '0', '--check', 'python3 hostile.py', '--env', 'PROJECT=' + project,
                         '--env', 'VICTIM=' + victim, '--env', f'OUTSIDER={outsider.pid}']

    @outside_only
    def test_a_check_cannot_reach_out_and_the_project_stays_the_same(self):
        project, options = self.hostile()
        before = self.mtree(project)
        status, out, err = self.tool(project, *options)
        self.assertIn(CLEAN, err)
        self.assertEqual((status, out), (2, ''))
        self.assertEqual(self.mtree(project), before)
        self.assertEqual(os.listdir(self.dir + '/victim'), ['kept'])
        self.assertEqual(os.listdir(self.boxes), [])

    def test_the_same_check_gets_out_without_the_sandbox(self):
        project, options = self.hostile()
        status, _, err = self.tool(project, '--no-sandbox', *options)
        self.assertEqual(status, 2)
        self.assertIn('WARNING: no sandbox', err)
        self.assertIn('write outside WORKED', err)

    def test_a_change_to_the_project_is_noticed_and_named(self):
        project = self.project(ONE_FAULT)
        status, out, err = self.tool(project, '--no-sandbox', '--count', '0', '--env', 'PROJECT=' + project,
                                     '--check', 'touch "$PROJECT/step.py"')
        self.assertEqual((status, out), (2, ''))
        self.assertIn(os.path.realpath(project) + '/step.py\n', err)

    def test_a_change_to_the_project_does_not_lose_the_report(self):
        project, record = self.project(ONE_FAULT), self.dir + '/record'
        for options, shown in ([], 'caught 0 of 2'), (['--json'], '"exit": 2'):
            status, out, err = self.tool(project, '--no-sandbox', '--env', 'PROJECT=' + project, '--record', record,
                                         '--check', 'touch "$PROJECT/step.py"', *options)
            self.assertEqual(status, 2)
            self.assertIn(shown, out)
            self.assertIn(os.path.realpath(project) + '/step.py\n', err)
        self.assertFalse(os.path.exists(record))

    def test_processes_that_leave_the_group_are_ended(self):
        name = f'{600 + os.getpid() / 1e6:.6f}'
        project = self.project(ONE_FAULT | {
            'leave.py': f"import subprocess; subprocess.Popen(['sleep', '{name}'], start_new_session=True)"})
        _, _, err = self.tool(project, '--count', '0', '--check', 'python3 leave.py')
        self.assertIn(CLEAN, err)
        self.assertEqual(subprocess.run(['pgrep', '-f', 'sleep ' + name], capture_output=True, text=True).stdout, '')

    def test_an_interrupted_run_leaves_nothing_behind(self):
        for number in signal.SIGINT, signal.SIGTERM:
            name = f'{600 + os.getpid() / 1e6 + number:.6f}'
            project = self.project(ONE_FAULT, f'project{number}')
            process = self.start(project, '--check', 'sleep ' + name)
            find = ['pgrep', '-f', '^sleep ' + name]
            while subprocess.run(find, capture_output=True).returncode and process.poll() is None:
                time.sleep(0.2)
            process.send_signal(number)
            process.communicate()
            self.assertEqual(process.returncode, 2)
            self.assertEqual(os.listdir(self.boxes), [])
            self.assertEqual(subprocess.run(find, capture_output=True, text=True).stdout, '')


    def interrupted(self, number, *options):
        """The tool, sent a signal once its first place is done. Gives its status, its output and the record path."""
        record = f'{self.dir}/record{number}'
        process = self.start(self.project(MANY, f'project{number}'), '--check', 'sleep 0.2; grep -q STEP step.py', '--past', '0',
                             '--record', record, *options)  # slow enough that places are left when the signal comes
        # Without a terminal the progress is plain, and a line starts with the number of the place once it is done.
        line = process.stderr.readline()
        while line and not re.match(r'1 of \d+ ', line):
            line = process.stderr.readline()
        self.assertTrue(line, 'the run ended before its first place was done')
        process.send_signal(number)
        out, err = process.communicate()
        self.assertEqual(process.returncode, 2)
        self.assertNotIn('clean run after the last fault', err)  # the run stops at once
        self.assertFalse(os.path.exists(record))
        self.assertEqual(os.listdir(self.boxes), [])
        return out, err

    def test_an_interrupted_run_reports_the_places_it_tried(self):
        out, err = self.interrupted(signal.SIGINT)
        found = re.search(r'interrupted after (\d+) of (\d+) places', out)
        self.assertIsNotNone(found, out)
        done, places = map(int, found.groups())
        self.assertTrue(1 <= done < places, out)
        self.assertIn(f'planted {done} of {places} places', out)
        self.assertIn('the clean run after the last fault is missing', out)
        self.assertIn('nothing is written to the record', out)  # the last line of the report, with the text

    def test_an_interrupted_run_reports_its_places_as_json(self):
        for number in signal.SIGTERM, signal.SIGHUP:
            out, err = self.interrupted(number, '--json')
            result = json.loads(out)
            done, places = len(result['faults']), result['summary']['places']
            self.assertEqual((result['summary']['exit'], result['interrupted']), (2, True))
            self.assertEqual([note for note in result['notes'] if note.startswith('interrupted')],
                             [f'interrupted after {done} of {places} places'])
            self.assertTrue(1 <= done < places, out)

    def test_an_interrupt_before_the_first_place_only_says_so(self):
        process = self.start(self.project(MANY, 'early'), '--check', 'sleep 30; grep -q STEP step.py')
        line = process.stderr.readline()
        while line and 'clean run 1 of 3' not in line:
            line = process.stderr.readline()
        self.assertTrue(line, 'the first clean run did not begin')  # it is long, so the signal comes in the middle of it
        process.send_signal(signal.SIGINT)
        out, err = process.communicate()
        self.assertEqual((process.returncode, out), (2, ''))
        self.assertTrue(err.endswith('fault-planter: interrupted\n'), err)
        self.assertEqual(os.listdir(self.boxes), [])

    def test_a_second_interrupt_does_not_stop_the_clean_up(self):
        name = f'{500 + os.getpid() / 1e6:.6f}'
        # So many files that the removal takes longer than the time between two signals.
        process = self.start(self.project(ONE_FAULT), '--check', 'touch $(seq 5000); sleep ' + name)
        find = ['pgrep', '-f', '^sleep ' + name]
        while subprocess.run(find, capture_output=True).returncode and process.poll() is None:
            time.sleep(0.2)
        while process.poll() is None:
            process.send_signal(signal.SIGINT)
            time.sleep(0.01)
        process.communicate()
        self.assertEqual((process.returncode, os.listdir(self.boxes)), (2, []))
        self.assertEqual(subprocess.run(find, capture_output=True, text=True).stdout, '')


class Copy(Case):
    source = 'real program'  # git and the shell look at the copy from inside

    def clean(self, project, check, *options, **more):
        status, _, err = self.tool(project, '--count', '0', '--check', check, *options, **more)
        self.assertEqual(status, 2)
        self.assertIn(CLEAN, err)

    def test_uncommitted_work_and_history_are_in_the_copy(self):
        project = self.project(ONE_FAULT | {'.gitignore': 'ignored\n'})
        with open(project + '/step.py', 'a') as f:
            f.write('CHANGED = True\n')
        for name in 'new.py', 'ignored', 'private':
            open(f'{project}/{name}', 'w').close()
        with open(project + '/.git/info/exclude', 'w') as f:
            f.write('private\n')
        head = self.git(project, 'rev-parse', 'HEAD')
        self.clean(project, 'grep CHANGED step.py && git ls-files --error-unmatch new.py && test -f ignored && '
                            '! git ls-files --error-unmatch ignored && ! git ls-files --error-unmatch private && '
                            f'test "$(git rev-parse HEAD^)" = {head.strip()} && test -z "$(git remote)" && '
                            'test -z "$(git status --porcelain)"')
        self.assertEqual(self.git(project, 'rev-parse', 'HEAD'), head)

    def test_a_linked_worktree_works(self):
        main = self.project(ONE_FAULT)
        linked = self.dir + '/linked'
        self.git(main, 'worktree', 'add', '-q', '-b', 'side', linked)
        with open(linked + '/side.py', 'w') as f:
            f.write('x = 1\n')
        self.git(linked, 'add', '-A')
        self.git(linked, 'commit', '-q', '-m', 'on the side')
        check = 'test -f side.py && git log --format=%s | grep "on the side"'
        self.clean(linked, check)
        # A bare repository in .git has worktrees and no main checkout.
        bare = self.dir + '/bare/.git'
        self.git(main, 'clone', '-q', '--bare', main, bare)
        self.git(bare, 'worktree', 'add', '-q', self.dir + '/bare/side', 'side')
        self.clean(self.dir + '/bare/side', check)
        # With the history in another place, git names that place as the main checkout.
        self.git(self.dir, 'clone', '-q', '-b', 'side', '--separate-git-dir', self.dir + '/history', main, self.dir + '/apart')
        self.clean(self.dir + '/apart', check)

    @outside_only
    def test_a_linked_worktree_cannot_read_the_main_checkout(self):
        main = self.project({'lib/step.py': 'STEP = 1\n', '.gitignore': 'tools\nbox\ntrees\n'})
        for folder in 'tools', 'box':
            os.mkdir(f'{main}/{folder}')
        with open(main + '/tools/hello', 'w') as f:
            f.write('echo hello\n')
        with open(main + '/lib/new.py', 'w') as f:
            f.write('NEW = 1\n')
        os.symlink('/etc/hosts', main + '/zlink')
        # An editable install puts the main checkout on Python's path like this.
        load = 'cd / && PYTHONPATH="$MAIN/lib" python3 -c "import step"'
        reach = f'({load}) || cat "$MAIN/lib/step.py" || cat "$MAIN/lib/new.py"'
        # Tools that git ignores there, and a temporary folder there, still work.
        works = 'test "$(sh "$MAIN/tools/hello")" = hello && test -f lib/step.py && git status && touch "$TMPDIR/x"'
        self.assertEqual(subprocess.run(['/bin/sh', '-c', load], env=os.environ | {'MAIN': main}).returncode, 0)
        for linked, more in (self.dir + '/beside', {}), (main + '/trees/inside', {'TMPDIR': main + '/box'}):
            self.git(main, 'worktree', 'add', '-q', '--detach', linked)
            self.clean(linked, f'{works} && ! ( {reach} )', '--env', 'MAIN=' + main, env=more)

    def test_only_named_variables_reach_a_command(self):
        self.clean(self.project(ONE_FAULT), 'test -z "$NOT_GIVEN" && test "$GIVEN" = "a b=c"',
                   '--env', 'GIVEN=a b=c', env={'NOT_GIVEN': 'x'})

    def test_setup_runs_once_before_the_checks(self):
        self.clean(self.project(ONE_FAULT), 'test "$(cat ready)" = once', '--setup', 'echo once >> ready')

    def test_files_that_are_hard_to_copy_or_remove(self):
        project = self.project(ONE_FAULT)
        os.mkfifo(project + '/pipe')
        os.symlink('/nowhere', project + '/dangling')
        self.clean(project, 'test -L dangling && mkdir -p a/b && chmod 500 a/b a')
        self.assertEqual(os.listdir(self.boxes), [])

    def test_a_copy_that_cannot_be_removed_is_named(self):
        self.addCleanup(subprocess.run, ['chmod', '-R', '-N', self.boxes], check=True)
        err = self.tool(self.project(ONE_FAULT), '--count', '0', '--check',
                        'mkdir -p keep && chmod +a "everyone deny delete" keep')[2]
        left, = os.listdir(self.boxes)
        self.assertIn(f'could not remove {os.path.realpath(self.boxes)}/{left}\n', err)


class Refused(Case):
    source = 'own rule'

    def refused(self, *words):
        status, out, err = self.tool(*words)
        self.assertEqual((status, out), (2, ''))
        self.assertEqual(os.listdir(self.boxes), [])
        return err

    def test_what_cannot_be_run_ends_with_2_and_a_reason(self):
        project = self.project(ONE_FAULT | {'sub/x': ''})
        self.assertIn('is not a folder', self.refused(self.dir + '/none'))
        self.assertIn('not the top folder', self.refused(project + '/sub'))
        self.assertIn('fails on the clean project', self.refused(project, '--check', 'echo why; false'))
        self.assertIn(os.path.realpath(project) + ' is', self.refused(project + '/sub'))
        for words in 'why', '--check gives another command':
            self.assertIn(words, self.refused(project, '--check', 'echo why; false'))
        self.assertIn('setup fails', self.refused(project, '--setup', 'false', '--check', 'true'))
        self.assertIn('NAME=VALUE', self.refused(project, '--env', 'x'))
        self.assertIn('inside the project', self.tool(project, env={'TMPDIR': project + '/sub'})[2])

    @outside_only
    def test_a_failing_check_hears_that_the_network_is_closed(self):
        self.assertIn('the network is closed except in --setup', self.refused(self.project(ONE_FAULT), '--check', 'false'))

    def test_a_budget_that_is_no_time_is_refused(self):
        project = self.project(ONE_FAULT)
        for budget in '10', '5x', '0s', '-1m', '', '1.5h':
            self.assertIn('90s, 30m or 8h', self.refused(project, '--check', 'true', '--budget=' + budget))

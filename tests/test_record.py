"""Intent 11: a dated record of each run, and what changed since the last one."""
import json, os

from tests.common import Case

# A figure can change without a change to the commands: more.sh is a part of the checks.
CHECK = 'grep -q STEP step.py && sh more.sh'
FILES = {'step.py': 'STEP = 1\n', 'more.sh': 'true\n', 'old.py': 'old = 1\n'}


class Record(Case):
    source = 'own rule'  # ADR-002, git for the commit

    def lines(self, path):
        with open(path, errors='replace') as f:
            return f.read().splitlines()

    def last(self, project, *options, env={}):
        """The status, and the last line of the report."""
        status, out, err = self.tool(project, '--check', CHECK, '--build', 'true', *options, env=env)
        self.assertTrue(out, err)
        return status, out.splitlines()[-1]

    def test_the_second_run_shows_the_old_figures_beside_the_new_ones(self):
        project, record = self.project(FILES), self.dir + '/new/folder/record.jsonl'
        with open(project + '/old.py', 'w') as f:
            f.write('old = 3\n')
        self.git(project, 'commit', '-q', '-a', '-m', 'fix old')
        options = ['--record', record, '--env', 'TOKEN=secret-value']
        status, line = self.last(project, *options)
        self.assertEqual(status, 1)
        self.assertIn('no earlier record', line)
        first = json.loads(self.lines(record)[0])
        self.assertEqual(list(first), ['date', 'project', 'commit', 'settings', 'summary', 'past'])
        self.assertRegex(first['date'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$')
        self.assertEqual((first['project'], first['commit']),
                         (os.path.realpath(project), self.git(project, 'rev-parse', 'HEAD').strip()))
        self.assertEqual((first['summary']['caught'], first['summary']['missed']), (1, 3))
        self.assertEqual(first['past'], {'noticed': 0, 'total': 1})
        self.assertEqual(first['settings']['env'], ['TOKEN'])
        self.assertNotIn('secret-value', self.lines(record)[0])

        # Another writer left broken lines, the last one cut off in the middle.
        with open(record, 'ab') as f:
            f.write(b'{"project": \n[]\n\xff\n' + json.dumps(first | {'summary': {}}).encode() + b'\n'
                    + json.dumps(first | {'past': 3}).encode() + b'\n{"date"')
        with open(project + '/more.sh', 'w') as f:
            f.write('grep -q 3 old.py\n')
        status, line = self.last(project, *options)
        self.assertEqual(status, 1)
        self.assertIn(first['date'], line)
        self.assertIn('caught 3 of 4, was 1 of 4', line)
        self.assertIn('past bugs noticed 1 of 1, was 0 of 1', line)
        self.assertNotIn('harmless', line)
        self.assertEqual(json.loads(self.lines(record)[-1])['summary']['caught'], 3)

        # Other settings are not compared. With --json the line goes to standard error.
        count = len(self.lines(record))
        status, out, err = self.tool(project, '--check', CHECK, '--build', 'true', '--json', '--count', '1', *options)
        self.assertEqual(json.loads(out)['summary']['exit'], status)
        self.assertRegex(err, 'no earlier record.*\n$')
        self.assertEqual(len(self.lines(record)), count + 1)

    def test_a_budget_is_recorded_in_its_largest_whole_unit(self):
        project, options = self.project(FILES), ['--count', '1', '--record', self.dir + '/record']
        for budget, spelled, compared in ('90m', '90m', False), ('60m', '1h', False), ('1h', '1h', True):
            line = self.last(project, '--budget', budget, *options)[1]
            self.assertEqual(json.loads(self.lines(self.dir + '/record')[-1])['settings']['budget'], spelled)
            self.assertEqual(line.startswith('since '), compared, line)

    def test_the_record_is_in_the_home_folder_by_default(self):
        project, home = self.project(FILES), self.dir + '/home'
        os.mkdir(home)
        self.last(project, '--count', '1', env={'HOME': home})
        self.assertEqual(len(self.lines(home + '/.local/state/fault-planter/record.jsonl')), 1)

    def test_a_run_that_ends_with_2_leaves_no_record(self):
        project = self.project(FILES)
        os.symlink(project, self.dir + '/link')
        for path, check, reason in ((project + '/record', 'true', 'inside the project'), (self.dir, 'true', 'is a folder'),
                                    (self.dir + '/link/.git/record', 'true', 'inside the project'),
                                    (self.dir + '/record', 'false', 'fails on the clean project')):
            status, out, err = self.tool(project, '--check', check, '--record', path)
            self.assertEqual((status, out), (2, ''))
            self.assertIn(reason, err)
            self.assertFalse(os.path.isfile(path))
        self.assertEqual(self.git(project, 'status', '--porcelain'), '')

    def test_a_record_that_cannot_be_written_does_not_lose_the_report(self):
        project = self.project(FILES)
        with open(self.dir + '/file', 'w'):
            pass
        status, out, err = self.tool(project, '--check', CHECK, '--count', '1', '--record', self.dir + '/file/record')
        self.assertIn(status, (0, 1))
        self.assertIn('caught', out)
        self.assertIn('the record cannot be written', err)

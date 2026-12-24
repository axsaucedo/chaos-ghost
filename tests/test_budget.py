"""Intent 7: a run ends when its time is used, clean runs included."""
import json, re, subprocess, time

from tests.common import Case

# Time for what a busy machine does slowly: starting Python, copying, ending processes.
SLACK = 15


class Budget(Case):
    source = 'real program'  # a clock beside the run

    def timed(self, project, *options):
        """The status, the output, the lines on standard error with the second each came at, and the whole time."""
        start = time.monotonic()
        process = self.start(project, *options)
        lines = [(time.monotonic() - start, line.rstrip()) for line in process.stderr]
        out = process.stdout.read()
        process.wait()
        return process.returncode, out, lines, time.monotonic() - start

    def many(self):
        return self.project({f'{name}.py': ''.join(f'{name}{n} = {n}\n' for n in range(40)) for name in 'abc'})

    def test_the_run_ends_with_the_budget_and_says_how_far_it_came(self):
        status, out, lines, took = self.timed(self.many(), '--check', 'sleep 1', '--build', 'true', '--budget', '30s')
        self.assertEqual(status, 1)
        self.assertLess(took, 30 + SLACK)
        # Time that is left over would be waste: one fault and the last clean run take a few seconds.
        self.assertGreater(took, 30 - SLACK)
        reached = len([line for _, line in lines if ' missed ' in line])
        self.assertGreater(reached, 1)
        self.assertIn(f'\nplanted {reached} of 240 places, seed 1\n'
                      f'the budget of 30s ended the run after {reached} of 240 places\n', out)

    def test_past_fixes_get_a_quarter_or_all_with_count_0(self):
        project = self.many()
        for number in range(12):
            with open(f'{project}/fix{number}.py', 'w') as f:
                f.write('x = 1\n')
            self.git(project, 'add', '-A')
            self.git(project, 'commit', '-q', '-m', f'fix {number}')
        # Looking for the fixes counts in the quarter and is slow on a busy machine, so the first run looks for fewer.
        for options, seconds, fixes, least, most in ([], 40, 6, 1, 40 / 4), (['--count', '0'], 30, 12, 30 / 4, 30):
            status, out, lines, took = self.timed(project, '--json', '--check', 'sleep 1', '--build', 'true', '--budget',
                                                  f'{seconds}s', '--past', str(fixes), *options)
            result = json.loads(out)
            self.assertLess(took, seconds + SLACK)
            clean = max(at for at, line in lines if line.startswith('clean run 3'))
            past = [at for at, line in lines if line.startswith('past fix')]
            self.assertEqual(len(past), len(result['past']))
            self.assertTrue(least < past[-1] - clean < most + SLACK / 2, past)
            self.assertIn(f'past bugs: the budget left no time for {fixes - len(past)} more', '\n'.join(result['notes']))
            self.assertEqual(bool(result['faults']), not options)
            self.assertEqual(status, 0 if options else 1)

    def test_clean_runs_that_use_the_budget_end_with_the_budget_that_is_needed(self):
        project = self.project({'step.py': 'STEP = 1\n'})
        options = '--check', 'sleep 3', '--build', 'true', '--count', '1', '--budget'
        status, out, lines, took = self.timed(project, *options, '8s')
        self.assertEqual((status, out), (2, ''))
        self.assertLess(took, 8 + SLACK)
        said = lines[-1][1]
        self.assertIn('the clean runs alone use the budget of 8s', said)
        needed = re.search(r'--budget (\d+[smh])', said)[1]
        status, out, lines, _ = self.timed(project, *options, needed)
        self.assertEqual(status, 1, lines)

    def test_a_clean_run_that_hangs_is_ended(self):
        name = f'{700 + time.time() % 1:.6f}'
        project = self.project({'step.py': 'STEP = 1\n'})
        for option in '--check', '--setup', '--build':
            status, out, lines, took = self.timed(project, '--budget', '3s', option, 'sleep ' + name)
            self.assertEqual((status, out), (2, ''))
            self.assertLess(took, 3 + SLACK)
            self.assertIn('the budget of 3s', lines[-1][1])
            self.assertEqual(subprocess.run(['pgrep', '-f', '^sleep ' + name], capture_output=True, text=True).stdout, '')

"""Intent 9: faults that somebody marked as harmless, with a reason that a reviewer can see."""
import json, os

from tests.common import Case

CHECK = 'grep -q STEP step.py'


class Harmless(Case):
    source = 'real program'  # git says which marks are committed, and when. grep says which faults are missed

    def setUp(self):
        super().setUp()
        self.path = self.project({'step.py': 'STEP = 1\n'})

    def mark(self, text, commit=True):
        os.makedirs(self.path + '/.fault-planter', exist_ok=True)
        with open(self.path + '/.fault-planter/harmless.txt', 'w') as f:
            f.write(text)
        if commit:
            self.git(self.path, 'add', '-A')
            self.git(self.path, 'commit', '-q', '-m', 'marks')

    def run_json(self, *options):
        status, out, err = self.tool(self.path, '--json', '--check', CHECK, '--build', 'true', *options)
        self.assertTrue(out, err)
        result = json.loads(out)
        return status, {f['after']: (f['outcome'], f['id']) for f in result['faults']}, result, '\n'.join(result['notes'])

    def test_a_committed_mark_counts_and_an_edit_does_not(self):
        status, faults, _, notes = self.run_json()
        self.assertEqual((status, faults['STEP = 2'][0], faults['pass'][0]), (1, 'missed', 'caught'))
        self.assertNotIn('harmless', notes)
        missed, caught = faults['STEP = 2'][1], faults['pass'][1]

        text = f'# reviewed\n\n{missed} the number is only shown # twice\nffffffffffff is gone\n'
        self.mark(text, commit=False)
        status, faults, _, notes = self.run_json()
        self.assertEqual((status, faults['STEP = 2'][0]), (1, 'missed'))
        self.assertIn('not committed', notes)
        self.assertNotIn('cannot tell who', notes)

        self.mark(text)
        # The one turn goes to the other fault, whichever of the two comes first.
        status, faults, result, notes = self.run_json('--count', '1')
        self.assertEqual((status, faults), (0, {'STEP = 2': ('harmless', missed), 'pass': ('caught', caught)}))
        self.assertEqual(list(result['faults'][-1]), ['id', 'file', 'line', 'before', 'after', 'outcome', 'checks', 'commands'])
        self.assertEqual(result['summary'], {'caught': 1, 'missed': 0, 'invalid': 0, 'timeout': 0, 'harmless': 1,
                                             'places': 2, 'seed': 1, 'exit': 0})
        self.assertIn('cannot tell who', notes)
        self.assertIn('fits no fault: ffffffffffff', notes)
        self.assertNotIn('not committed', notes)

        self.mark(f'{missed} shown\n{caught} shown too\n')
        status, out, err = self.tool(self.path, '--check', CHECK, '--build', 'true')
        self.assertEqual((status, out), (2, ''))
        self.assertIn('no valid fault, all 2 are marked as harmless', err)

        for text in f'{missed}  # no reason\n', f'# fine\n{missed}\n':
            self.mark(text)
            status, out, err = self.tool(self.path, '--check', CHECK)
            self.assertEqual((status, out), (2, ''))
            self.assertIn('without a reason', err)
            self.assertIn(missed, err)

    def test_a_mark_from_an_earlier_version_still_counts(self):
        # A literal id, because marks are committed in other projects and must outlive a change of the tool.
        self.mark('a0b23b219886 the number is only shown\n')
        status, faults, _, notes = self.run_json()
        self.assertEqual((status, faults['STEP = 2'][0], faults['pass'][0]), (0, 'harmless', 'caught'))
        self.assertNotIn('fits no fault', notes)

    def test_with_since_only_a_mark_from_before_the_branch_counts(self):
        with open(self.path + '/more.py', 'w') as f:
            f.write('MORE = 1\nLAST = 1\n')
        ids = {name: number for name, (_, number) in self.run_json()[1].items()}
        os.remove(self.path + '/more.py')
        self.mark(f"{ids['MORE = 2']} agreed before\n{ids['STEP = 2']} in a file that stays the same\n")
        self.git(self.path, 'checkout', '-q', '-b', 'side')
        with open(self.path + '/more.py', 'w') as f:
            f.write('MORE = 1\nLAST = 1\n')
        status, faults, result, notes = self.run_json('--since', 'main')
        self.assertEqual({name: word for name, (word, _) in faults.items() if word == 'harmless'}, {'MORE = 2': 'harmless'})
        self.assertEqual(len(result['faults']), 4)
        for words in 'cannot tell who', 'fits no fault', 'after the merge base':
            self.assertNotIn(words, notes)

        with open(self.path + '/.fault-planter/harmless.txt') as f:
            self.mark(f.read() + f"{ids['LAST = 2']} says the builder\n")
        status, faults, _, notes = self.run_json('--since', 'main')
        self.assertEqual((faults['LAST = 2'][0], faults['MORE = 2'][0]), ('missed', 'harmless'))
        self.assertIn('after the merge base', notes)

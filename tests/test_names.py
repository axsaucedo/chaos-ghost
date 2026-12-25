"""Intents 4 and 10: which check caught a fault, and checks that are flaky or always fail."""
import json, os, re, shutil, unittest

from fault_planter import naming
from tests.common import ROOT, Case

SAMPLES = ROOT + '/.github/adrs/001-fault-planter/research/spikes/samples/'
# The totals that each runner prints: passed, failed. None where it does not name the checks that pass.
TOTALS = {
    'pytest': (r'(\d+) passed', r'(\d+) (?:failed|error)'),
    'unittest': (r'^Ran (\d+)', r'(?:failures|errors)=(\d+)'),
    'cargo': (r'^test result: .* (\d+) passed', r'^test result: .* (\d+) failed'),
    'cram': (r'^# Ran (\d+)', r'^# Ran .* (\d+) failed'),
    'node': (r'^[#ℹ] pass (\d+)', r'^[#ℹ] fail (\d+)'),
}
NAMES_PASSES = 'verbose', 'named-passes', 'cargo', 'node'
# node runs the same titles under two parents, and equal names are one check: 98 titles, 89 names.
NODE_REPEATS = {'node-pass.txt': (9, 0), 'node-fail.txt': (6, 3), 'node-fail-tap.txt': (6, 3)}


class Recorded(Case):
    source = 'recorded'
    # These look at the parser alone, because the recorded output is the real program's own answer.

    def names(self, sample):
        with open(SAMPLES + sample) as f:
            text = f.read()
        return text, naming.read(text)

    def test_the_names_add_up_to_the_totals_of_the_runner(self):
        seen = 0
        for sample in sorted(os.listdir(SAMPLES)):
            runner = sample.split('-')[0]
            if runner not in TOTALS or 'broken' in sample:
                continue
            with self.subTest(sample=sample):
                text, names = self.names(sample)
                passed, failed = (sum(map(int, re.findall(p, text, re.M))) for p in TOTALS[runner])
                if runner in ('unittest', 'cram'):  # they print how many ran
                    passed -= failed + sum(map(int, re.findall(r'^# Ran .* (\d+) skipped', text, re.M)))
                repeats = NODE_REPEATS.get(sample, (0, 0))
                self.assertEqual(sum(names.values()), failed - repeats[1])
                if any(word in sample for word in NAMES_PASSES):
                    self.assertEqual(len(names) - sum(names.values()), passed - repeats[0])
                seen += 1
        self.assertEqual(seen, 21)

    def test_go_names_every_test_that_it_says_it_runs(self):
        for sample in 'go-pass-verbose.txt', 'go-fail-verbose.txt':
            text, names = self.names(sample)
            self.assertEqual(set(names), set(re.findall(r'^=== RUN +(\S+)', text, re.M)))
        for sample in 'go-fail-verbose.txt', 'go-fail.txt', 'go-fail-first.txt':
            self.assertEqual([name for name, failed in self.names(sample)[1].items() if failed], ['TestOrdinals'])

    def test_no_check_is_named_where_the_runner_names_none(self):
        for sample in ('pytest-broken', 'cargo-broken', 'cram-broken', 'go-broken', 'make-c-broken', 'make-c-fail',
                       'make-c-pass', 'go-pass', 'cram-pass', 'pytest-pass', 'unittest-pass'):
            self.assertEqual(self.names(sample + '.txt')[1], {}, sample)


# TAP by hand. solid looks at the fault, shaky fails on the run numbers in FAILS, broken always fails.
TAP = '''
n=$(($(cat count 2>/dev/null) + 1)); echo $n >count
say() { if [ $1 = 0 ]; then echo "ok $2"; else echo "not ok $2"; status=1; fi; }
status=0
grep -q STEP step.py; say $? "1 - solid"
case " $FAILS " in *" $n "*) say 1 "2 - shaky";; *) say 0 "2 - shaky";; esac
[ -z "$BROKEN" ]; say $? "3 - other"
say 0 "4 - idle"
exit $status
'''


class Flaky(Case):
    source = 'real program'  # the shell counts the runs and grep looks at the file

    def shaky(self, fails, *options):
        project = self.project({'step.py': 'STEP = 1\n', 'tap.sh': TAP}, 'project' + fails.replace(' ', '-'))
        status, out, err = self.tool(project, '--json', '--check', 'sh tap.sh', '--env', 'FAILS=' + fails, *options)
        self.assertTrue(out, err)
        result = json.loads(out)
        return (status, {f['after']: (f['outcome'], f['checks']) for f in result['faults']},
                {c['name']: (c['state'], c['caught']) for c in result['checks']})

    def test_a_flaky_check_never_gets_a_catch(self):
        # Runs 1 to 3 are the clean ones, 4 and 5 are the fault that solid catches, 6 is the other fault, which runs
        # again as 7 when shaky fails there. The last run is clean again. In each case a catch by shaky is confirmed
        # first and must be taken back later.
        for fails in '4 5 6', '4 5 7', '6 7 8':
            with self.subTest(fails=fails):
                status, faults, checks = self.shaky(fails)
                self.assertEqual(faults, {'STEP = 2': ('missed', []), 'pass': ('caught', ['solid'])})
                self.assertEqual(checks, {'solid': ('steady', 1), 'shaky': ('flaky', 0), 'other': ('steady', 0),
                                          'idle': ('steady', 0)})
                self.assertEqual(status, 1)

    def test_a_check_that_always_fails_is_listed_and_the_others_count(self):
        status, faults, checks = self.shaky('', '--env', 'BROKEN=1')
        self.assertEqual(faults, {'STEP = 2': ('missed', []), 'pass': ('caught', ['solid'])})
        self.assertEqual(checks, {'solid': ('steady', 1), 'shaky': ('steady', 0), 'other': ('failing', 0),
                                  'idle': ('steady', 0)})
        self.assertEqual(status, 1)

    def test_a_failure_without_a_name_must_happen_twice(self):
        project = self.project({'step.py': 'STEP = 1\n', 'tap.sh': TAP})
        _, out, _ = self.tool(project, '--json', '--env', 'FAILS=4 6', '--check', 'sh tap.sh >quiet')
        result = json.loads(out)
        self.assertEqual({f['after']: (f['outcome'], f['checks'], f['commands']) for f in result['faults']},
                         {'STEP = 2': ('missed', [], []), 'pass': ('caught', [], ['sh tap.sh >quiet'])})
        self.assertEqual(result['checks'], [])
        self.assertIn('no check names found, results are per command', '\n'.join(result['notes']))
        self.assertIn('failed once and passed the second time', '\n'.join(result['notes']))


# The summary lines of pytest 9.1.1 for a project with one check that always fails.
OLD = 'FAILED test_old.py::T::test_always_fails - AssertionError: 1 != 2\n'
SUBTESTS = '''SUBFAILED(a=1) test_calc.py::S::test_add - AssertionError: -1 != 3
SUBFAILED[two words] (b='x) y') test_calc.py::S::test_msg - AssertionError: 0...
'''


class SubTests(Case):
    source = 'recorded'

    def test_a_failed_subtest_is_named_beside_a_check_that_always_fails(self):
        for old in OLD, '':
            project = self.project({'step.py': 'STEP = 1\n', 'old': old, 'new': SUBTESTS}, f'project{len(old)}')
            _, out, err = self.tool(project, '--json', '--check', 'cat old; grep -q STEP step.py || { cat new; false; }')
            self.assertTrue(out, err)
            result = json.loads(out)
            self.assertEqual({f['after']: f['checks'] for f in result['faults']}, {
                'STEP = 2': [], 'pass': ['test_calc.py::S::test_add', 'test_calc.py::S::test_msg']})
            self.assertEqual('cannot be told from' in '\n'.join(result['notes']), bool(old))


# Test points from the examples of the specification, each after "ok" or "not ok" and a number, and whether each can fail.
# Two rare ones are left out, because a simple pattern reads them differently: "a # b # todo" and an escaped backslash
# before the directive.
POINTS = r'''
yes plain
yes escaped \# todo
yes many \\\\\\\# todo
yes address http://localhost/#todo
no Summarized correctly # TODO Not written yet
no reason # todo hash # character
no # skip without a description
no later # Skipped
no mung the gums # SKIP leave gums unmunged for now
'''.strip()


class Tap(Case):
    source = 'specification'  # testanything.org, TAP version 14: directives and escaping

    def test_a_todo_or_a_skip_is_no_failure(self):
        project = self.project({'step.py': 'STEP = 1\n', 'points': POINTS + '\n', 'tap.sh':
                                'word=ok; grep -q STEP step.py || word="not ok"\n'
                                'while read -r fails point; do printf "%s 1 - %s\\n" "$word" "$point"; done <points\n'})
        _, out, err = self.tool(project, '--json', '--check', 'sh tap.sh', '--build', 'true')
        self.assertTrue(out, err)
        caught = {f['after']: f['checks'] for f in json.loads(out)['faults']}
        wanted = [line.split()[1] for line in POINTS.split('\n') if line.startswith('yes')]
        self.assertEqual(sorted(name.split()[0] for name in caught['pass']), sorted(wanted))
        self.assertEqual(caught['STEP = 2'], [])


class Trust(Case):
    source = 'own rule'  # ADR-001: a catch is confirmed until the check has three

    def test_a_check_is_trusted_after_three_confirmed_catches(self):
        project = self.project({'step.py': 'A = 1\nB = 1\nC = 1\n', 'same': 'A = 1\nB = 1\nC = 1\n'})
        log = self.dir + '/log'
        status, _, _ = self.tool(project, '--no-sandbox', '--env', 'LOG=' + log, '--count', '5', '--check',
                                 'echo run >>"$LOG"; cmp -s step.py same && echo "ok 1 - same" || { echo "not ok 1 - same"; false; }')
        self.assertEqual(status, 0)
        with open(log) as f:
            self.assertEqual(len(f.readlines()), 3 + 3 * 2 + 2 + 1)


class NamesOnlyFailures(Case):
    source = 'real program'  # go test, plain and with -v, on the same project

    @unittest.skipUnless(shutil.which('go'), 'Go is not installed')
    def test_a_note_says_that_idle_checks_cannot_be_listed(self):
        project = self.project({'go.mod': 'module step\n', 'step.go': 'package step\n\nvar step = 1\n', 'step_test.go':
                                'package step\n\nimport "testing"\n\nfunc TestIdle(t *testing.T) {}\n\n'
                                'func TestStep(t *testing.T) {\n\tif step != 1 {\n\t\tt.Fatal(step)\n\t}\n}\n'})
        for flags, names, said in ('-vet=off', {'TestStep'}, True), ('-vet=off -v', {'TestStep', 'TestIdle'}, False):
            _, out, err = self.tool(project, '--json', '--check', 'go test ./...', '--env', 'GOFLAGS=-p=2 ' + flags,
                                    '--env', 'GOMAXPROCS=2', '--env', 'CGO_ENABLED=0')
            self.assertTrue(out, err)
            result = json.loads(out)
            self.assertEqual({check['name'] for check in result['checks']}, names)
            notes = [note for note in result['notes'] if 'GOFLAGS=-v' in note]
            self.assertEqual(['cannot be listed' in note for note in notes], [True] * said)


class Report(Case):
    source = 'own rule'  # ADR-002: the order of the report

    def test_long_lists_of_checks_are_cut(self):
        project = self.project({'step.py': 'STEP = 1\n', 'tap.sh': 'word=ok; grep -q STEP step.py || word="not ok"\n'
                                'for n in $(seq 23); do echo "$word $n - busy$n"; done\n'
                                'for n in $(seq 24); do echo "ok $n - idle$n"; done\n[ "$word" = ok ]\n'})
        text = self.tool(project, '--check', 'sh tap.sh')[1]
        self.assertEqual([text.count('\n  caught ' + words) for words in ('1: busy', '0 in this sample: idle')], [20, 20])
        for words in '3 more that caught a fault', '4 more that caught none':
            self.assertIn(f'\n  and {words}, --json has all\n', text)

    def test_a_name_that_only_shows_when_it_fails_does_not_make_the_runner_silent(self):
        # Like a pytest subtest: the runner names what passes, and one failure has a name of its own.
        project = self.project({'step.py': 'STEP = 1\n', 'tap.sh': 'echo "ok 1 - idle"\n'
                                'grep -q STEP step.py || { echo "not ok 2 - part of idle"; false; }\n'})
        text = self.tool(project, '--check', 'sh tap.sh')[1]
        self.assertIn('caught 1: part of idle\n  caught 0 in this sample: idle\n', text)
        self.assertNotIn('cannot be listed', text)

    def test_two_commands_with_a_check_of_one_name_are_told_apart(self):
        project = self.project({'step.py': 'STEP = 1\n', 'tap.sh': 'grep -q "$1" step.py && echo "ok 1 - same" || echo "not ok 1 - same"\n'})
        text = self.tool(project, '--check', 'sh tap.sh STEP', '--check', 'sh tap.sh 1')[1]
        self.assertIn('\n  caught 2: same (sh tap.sh 1)\n  caught 1: same (sh tap.sh STEP)\n', text)

    def test_flaky_and_failing_first_and_the_idle_checks_last(self):
        project = self.project({'step.py': 'STEP = 1\n', 'tap.sh': TAP})
        status, text, _ = self.tool(project, '--check', 'sh tap.sh', '--env', 'FAILS=2', '--env', 'BROKEN=1')
        self.assertEqual(status, 1)
        self.assertEqual(text.splitlines()[:4], ['flaky check: shaky', 'failing check: other', '', 'caught 1 of 2'])
        self.assertIn('\n  caught 1: solid\n  caught 0 in this sample: idle\n\nnotes:', text)
        self.assertIn('a runner that stops early hides catches', text)
        self.assertNotIn('no check names found', text)
"""Intents 5 and 6: past fixes that are undone, and faults only in what a branch changes."""
import json, os, shutil

from tests.common import ROOT, Case

CLONES = os.path.join(ROOT.split('/.github/worktrees/')[0], 'tmp/clones')


class History(Case):
    def commit(self, project, message, files):
        """Files with None as text are deleted. Gives the full commit id."""
        for file, text in files.items():
            if text is None:
                os.remove(f'{project}/{file}')
                continue
            os.makedirs(os.path.dirname(f'{project}/{file}'), exist_ok=True)
            with open(f'{project}/{file}', 'w') as f:
                f.write(text)
        self.git(project, 'add', '-A')
        self.git(project, 'commit', '-q', '-m', message)
        return self.git(project, 'rev-parse', 'HEAD').strip()

    def past(self, project, *options):
        status, out, err = self.tool(project, '--json', '--count', '0', *options)
        self.assertTrue(out, err)
        return status, json.loads(out)

    def shop(self):
        """A history with one commit of each kind, and the list that it must give, written by hand."""
        project = self.project({'total.py': 'total = price\n', 'label.py': 'label = 1\n', 'round.py': 'digits = 1\n',
                                'remark.py': 'x = 1  # one\n', 'wrong.py': 'w = 1\n', 'side.py': 's = 1\n',
                                'lib/gone.py': 'g = 1\n', 'README.md': 'a\n', 'tests/check.sh': 'true\n'})
        test = 'grep -q "price \\* count" total.py\n'
        tested = self.commit(project, 'fix: count every item', {'total.py': 'total = price * count\n', 'tests/check.sh': test})
        untested = self.commit(project, 'Bug in the label', {'label.py': 'label = 2\n'})
        stale = self.commit(project, 'Fixed the rounding', {'round.py': 'digits = 2\n'})
        self.commit(project, 'Round to three', {'round.py': 'digits = 3\n'})
        self.commit(project, 'Fix the remark', {'remark.py': 'x  =  1  # two\n\n'})
        self.commit(project, 'Fix the readme', {'README.md': 'b\n'})
        self.commit(project, 'Fix a typo', {'side.py': 's = 2\n'})
        self.commit(project, 'docs(api): fix the example', {'side.py': 's = 3\n'})
        self.commit(project, 'Use a prefix', {'side.py': 's = 4\n'})
        self.git(project, 'checkout', '-q', '-b', 'side')
        inner = self.commit(project, 'fix(side): on a branch', {'side.py': 's = 5\n'})
        self.git(project, 'checkout', '-q', 'main')
        self.commit(project, 'Meanwhile', {'README.md': 'c\n'})
        self.git(project, 'merge', '-q', '--no-ff', '-m', 'Fix: merge the side', 'side')
        wrong = self.commit(project, 'fix: a wrong idea', {'wrong.py': 'w = 2\n'})
        self.commit(project, 'Revert "fix: a wrong idea"', {'wrong.py': 'w = 1\n'})
        files = self.commit(project, 'Move it\n\nCloses #12', {'lib/gone.py': None, 'new.py': 'n = 1\n',
                                                             'tests/check.sh': test + 'test -e new.py || exit 1\n' + test})
        return project, [(files, 'Move it', True, 'caught'), (wrong, 'fix: a wrong idea', False, 'skipped'),
                         (inner, 'fix(side): on a branch', False, 'missed'), (stale, 'Fixed the rounding', False, 'skipped'),
                         (untested, 'Bug in the label', False, 'missed'), (tested, 'fix: count every item', True, 'caught')]


class Past(History):
    source = 'own rule'  # the list is written by hand

    def test_which_fixes_are_undone_and_what_comes_of_them(self):
        project, wanted = self.shop()
        check = 'sh -e tests/check.sh'
        status, result = self.past(project, '--check', check)
        found = [(p['commit'], p['subject'], p['changed_test'], p['outcome']) for p in result['past']]
        self.assertEqual(found, wanted)
        self.assertEqual((status, result['summary']['exit'], result['faults']), (0, 0, []))
        for past in result['past']:
            self.assertEqual(list(past), ['commit', 'subject', 'changed_test', 'outcome', 'checks', 'commands', 'diff'])
            self.assertEqual(past['commands'], [check] if past['outcome'] == 'caught' else [])
            self.assertEqual(past['diff'] == '', past['outcome'] == 'skipped')
        # A skipped fix does not count, so two are the first three.
        status, text, _ = self.tool(project, '--count', '0', '--check', check, '--past', '2')
        self.assertEqual(status, 0)
        self.assertIn('\npast bugs noticed: 1 of 1 with a test, 0 of 1 without\n', text)
        self.assertIn('skipped 1', text)
        self.assertNotIn('hole', text)
        for number, past in enumerate(result['past']):
            shown = f"not noticed {past['commit'][:10]} {past['subject']}\n  " + past['diff'].strip().replace('\n', '\n  ')
            self.assertEqual(shown in text, number < 3 and past['outcome'] == 'missed')

    def test_a_change_of_docstrings_is_no_fix(self):
        code = ('# top\n"""http://x"""\n\n\nclass C:\n    \'\'\'http://y \\d\'\'\'\n\n'
                '    def f(self):\n        "http://z"\n        return """http"""\n')
        project = self.project({'a.py': code, 'old.py': 'print "old"  # one\n'})
        self.commit(project, 'fix the links', {'a.py': code.replace('http:', 'https:')})
        self.commit(project, 'fix the remark', {'old.py': 'print "old"  # two\n'})
        self.commit(project, 'fix the value', {'a.py': code.replace('http', 'https')})
        _, out, err = self.tool(project, '--json', '--count', '0', '--check', 'true')
        self.assertEqual([fix['subject'] for fix in json.loads(out)['past']], ['fix the value'])
        self.assertNotIn('Warning', err)

    def test_a_note_asks_whether_the_command_can_fail(self):
        project = self.project({'label.py': 'label = 1\n'})
        self.commit(project, 'fix the label', {'label.py': 'label = 2\n'})
        # The second command notices the past bug and no planted fault.
        for check, said in ('true', True), ('! grep -q "label = 1" label.py', False):
            _, out, err = self.tool(project, '--check', check)
            self.assertIn('caught 0 of 2', out, err)
            self.assertEqual('whether the command can fail' in out, said)

    def test_long_lines_and_diffs_are_cut_in_the_text(self):
        wide = 'x = "' + 'a' * 300 + '" + 1 + "' + 'b' * 300 + '"\n'
        project = self.project({'w.py': wide, 'many.py': 'y = 1\n' * 50})
        self.commit(project, 'fix the wide line', {'w.py': wide.replace('1', '7')})
        self.commit(project, 'fix many lines', {'many.py': 'y = 2\n' * 50})
        lines = self.tool(project, '--check', 'true', '--count', '8')[1].split('\n')
        self.assertLess(max(map(len, lines)), 210)
        shown = [line[:4] + line[line.index('a" ') + 3:line.index(' "b')] for line in lines if 'a" ' in line and ' "b' in line]
        # Three changes are planted beside the removed line, and the last pair is from the diff.
        self.assertEqual(sorted(shown[:6]), sorted(['  - + 7 +'] * 3 + ['  + - 7 +', '  + + 7 -', '  + + 8 +']))
        self.assertEqual(shown[6:], ['  -.+ 7 +', '  +.+ 1 +'])
        # The diff has 4 lines at its head, 1 for the place, and 50 on each side.
        self.assertIn('  ... 65 more lines, --json has all', lines)

    def test_rust_tests_in_the_source_file_stay_as_they_are(self):
        new = 'fn f() -> i32 {\n    2\n}\n\n#[cfg(test)]\nmod checks {\n    // wants 2\n\n\n\n\n    // old\n}\n'
        project = self.project({'lib.rs': new.replace('2', '1')})
        self.commit(project, 'fix f', {'lib.rs': new})
        self.commit(project, 'fix the checks', {'lib.rs': new.replace('old', 'new')})
        past = self.past(project, '--check', '! grep -q "wants 2" lib.rs || grep -q "^    2" lib.rs')[1]['past']
        self.assertEqual([(p['subject'], p['changed_test'], p['outcome']) for p in past], [('fix f', True, 'caught')])
        self.assertNotIn('//', past[0]['diff'])

    def test_a_build_that_fails_after_an_undo_is_invalid(self):
        project = self.project({'a.py': 'def f(:\n', 'b.py': 'x = 1\n'})
        self.commit(project, 'fix the syntax', {'a.py': 'def f():\n    return 1\n'})
        self.assertEqual([p['outcome'] for p in self.past(project, '--check', 'true')[1]['past']], ['invalid'])

    def test_why_there_are_no_past_bugs(self):
        project, _ = self.shop()
        shallow = self.dir + '/shallow'
        self.git(self.dir, 'clone', '-q', '--depth', '1', 'file://' + project, shallow)
        plain = self.project({'a.py': 'x = 1\n'}, 'plain')
        for folder, options, reason in ((shallow, [], 'shallow'), (plain, [], 'no fix'), (project, ['--past', '0'], '--past 0'),
                                        (project, ['--since', 'HEAD~1'], '--since')):
            status, out, err = self.tool(folder, '--json', '--count', '1', '--check', 'true', *options)
            result = json.loads(out)
            self.assertEqual((status, result['past']), (1, []))
            self.assertEqual([reason in note for note in result['notes'] if note.startswith('past bugs: none')], [True])
        status, out, err = self.tool(plain, '--count', '0', '--check', 'true')
        self.assertEqual((status, out), (2, ''))
        self.assertIn('no past fix', err)


# TAP by hand. early and late fail on fixed run numbers, real looks at the source.
SHAKY = '''
n=$(($(cat count 2>/dev/null) + 1)); echo $n >count
say() { [ $1 = 0 ] && echo "ok 1 - $2" || echo "not ok 1 - $2"; }
[ $n != 4 ]; say $? early
[ $n != 6 ] && [ $n != 7 ] && [ $n != 10 ]; say $? late
grep -q 2 real.py; say $? real
'''


class PastFlaky(History):
    source = 'real program'  # the shell counts the runs and grep looks at the file

    def test_a_past_fix_is_not_noticed_by_a_flaky_check(self):
        project = self.project({'real.py': 'r = 1\n', 'b.py': 'b = 1\n', 'c.py': 'c = 1\n', 'tap.sh': SHAKY})
        for name in 'real', 'b', 'c':
            self.commit(project, 'fix ' + name, {name + '.py': name[0] + ' = 2\n'})
        status, result = self.past(project, '--check', 'sh tap.sh')
        # After three clean runs, early fails for c in run 4 and not in 5. late fails for b in 6 and again in 7, so it is
        # believed until it also fails in the last clean run, which is 10. real fails in 8 and 9.
        self.assertEqual([(past['subject'], past['outcome'], past['checks'], past['commands']) for past in result['past']], [
            ('fix c', 'missed', [], []), ('fix b', 'missed', [], []), ('fix real', 'caught', ['real'], ['sh tap.sh'])])
        # caught counts planted faults, and here there are none.
        self.assertEqual({check['name']: (check['state'], check['caught']) for check in result['checks']},
                         {'early': ('flaky', 0), 'late': ('flaky', 0), 'real': ('steady', 0)})
        self.assertEqual(list(result), ['summary', 'faults', 'past', 'checks', 'notes'])
        self.assertEqual(list(result['past'][0]), ['commit', 'subject', 'changed_test', 'outcome', 'checks', 'commands', 'diff'])
        self.assertEqual(status, 0)


class PastDamage(History):
    source = 'real program'  # the disk says what is left

    def test_a_folder_behind_a_link_is_not_removed(self):
        real = self.dir + '/real'
        os.makedirs(real + '/sub')
        project = self.project({'lib/sub/gone.py': 'g = 1\n', 'a.py': 'a = 1\n'})
        self.commit(project, 'fix: drop it', {'lib/sub/gone.py': None})
        self.past(project, '--env', 'REAL=' + real, '--check',
                  '! test -e lib/sub/gone.py || { rm -r lib; ln -s "$REAL" lib; }')
        self.assertEqual(os.listdir(real), ['sub'])


class PastByGit(History):
    source = 'real program'  # git undoes the same fix in a fresh clone, and says that the copy is clean again

    def test_the_diff_is_what_git_undoes_and_everything_is_put_back(self):
        project, _ = self.shop()
        # The last clean run fails, and with it the run, if any file is left over or missing.
        status, result = self.past(project, '--check', 'test -z "$(git status --porcelain)"')
        self.assertEqual(status, 0)
        undone = [past for past in result['past'] if past['outcome'] != 'skipped']
        self.assertEqual([past['outcome'] for past in undone], ['caught'] * 4)
        for past in undone:
            trees = []
            for turn in 'ours', 'git':
                clone = f"{self.dir}/{turn}-{past['commit']}"
                self.git(self.dir, 'clone', '-q', project, clone)
                patch = clone + '.patch'
                with open(patch, 'w') as f:
                    f.write(past['diff'] if turn == 'ours' else self.git(
                        clone, 'diff', '--binary', '--full-index', past['commit'] + '^', past['commit'], '--', '*.py'))
                self.git(clone, 'apply', *([] if turn == 'ours' else ['-R', '--3way']), patch)
                self.git(clone, 'add', '-A')
                trees.append(self.git(clone, 'write-tree'))
            self.assertEqual(trees[0], trees[1])


class KnownFixes(History):
    source = 'recorded'  # research/spikes/history.md, for these commits of two public projects

    def known(self, name, head, commit, outcome):
        if not (shutil.which('go') and os.path.isdir(f'{CLONES}/{name}')):
            self.skipTest(f'Go or the clone of {name} is missing')
        project = f'{self.dir}/{name}'
        self.git(self.dir, 'clone', '-q', f'{CLONES}/{name}', project)
        self.git(project, 'checkout', '-q', head)
        _, result = self.past(project, '--past', '1', '--check', 'go test ./...', '--env', 'GOMAXPROCS=2', '--env',
                              'GOFLAGS=-p=2 -vet=off', '--env', 'CGO_ENABLED=0', '--env', 'GOTOOLCHAIN=local')
        found = [(p['commit'][:10], p['changed_test'], p['outcome']) for p in result['past'] if p['outcome'] != 'skipped']
        self.assertEqual(found, [(commit, True, outcome)])

    def test_pflag(self):
        self.known('pflag', 'e062cfe08b', '8e54a6e31f', 'caught')

    def test_toml(self):
        self.known('toml', 'd733fc535e', '6a671b23e8', 'invalid')


class Since(History):
    source = 'real program'  # git diff -U0 against the merge base

    def test_only_lines_that_the_branch_changes(self):
        def lines(name, *numbers):
            # Every line is different and can take one fault, so a line of the diff stands for a place.
            return ''.join(f'if {n}: {name}{n}\n' for n in numbers)
        project = self.project({'a.py': lines('a', *range(20)), 'b.py': lines('b', *range(9)), 'c.py': lines('c', *range(9)),
                                'mit ä "q".py': lines('d', *range(5)), 'old.py': lines('o', *range(20))})
        self.git(project, 'checkout', '-q', '-b', 'side')
        self.commit(project, 'fix: committed', {'a.py': lines('a', 0, 77, *range(2, 9), *range(12, 20)), 'moved.py': lines(
            'o', *range(19), 66), 'old.py': None, 'test_a.py': 'x = 1\n', 'mit ä "q".py': lines('d', *range(6))})
        self.git(project, 'checkout', '-q', 'main')
        self.commit(project, 'main goes on', {'b.py': lines('b', *range(4), 44, *range(4, 9))})
        self.git(project, 'checkout', '-q', 'side')
        with open(project + '/b.py', 'a') as f:
            f.write(lines('b', 90, 91))
        self.git(project, 'add', 'b.py')
        with open(project + '/c.py', 'w') as f:
            f.write(lines('c', *range(3), 33, *range(5, 9)))
        with open(project + '/new.py', 'w') as f:
            f.write(lines('n', 1, 2))
        status, out, err = self.tool(project, '--json', '--since', 'main', '--check', 'true')
        self.assertTrue(out, err)
        result = json.loads(out)
        base = self.git(project, 'merge-base', 'main', 'HEAD').strip()
        self.assertNotEqual(base, self.git(project, 'rev-parse', 'main').strip())
        self.git(project, 'add', '-A')
        diff = self.git(project, 'diff', '-U0', '--cached', base, '--', ':!test_a.py')
        wanted = {line[1:] for line in diff.splitlines() if line.startswith('+') and not line.startswith('+++')}
        self.assertEqual(len(wanted), 8)
        self.assertEqual(sorted(fault['before'] for fault in result['faults']), sorted(wanted))
        for fault in result['faults']:
            with open(f"{project}/{fault['file']}") as f:
                self.assertEqual(f.read().split('\n')[fault['line'] - 1], fault['before'])
        self.assertEqual((status, result['past'], result['summary']['places']), (1, [], len(result['faults'])))

    def test_what_since_cannot_do(self):
        project = self.project({'a.py': 'x = 1\n'})
        self.commit(project, 'words', {'README.md': 'x\n'})
        for ref, reason in (('nowhere', 'nowhere'), ('--all', '--all'), ('HEAD~1', 'no source line')):
            status, out, err = self.tool(project, '--since=' + ref, '--check', 'true')
            self.assertEqual((status, out), (2, ''))
            self.assertIn(reason, err)
            self.assertIn('--since', err)

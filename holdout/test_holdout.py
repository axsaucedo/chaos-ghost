"""Checks written from the 12 intents and ADR-002, before the tool existed. Builders do not read this file."""
import datetime
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path

from lab import Lab, OUTCOMES, commit, gone, git, processes, put, quote, walk

TAP = '''n=0; bad=0
ok() { n=$((n+1)); if [ "$2" = "$3" ]; then echo "ok $n - $1"; else echo "not ok $n - $1"; bad=1; fi; }
'''
MAKE = 'test:\n\t@sh verify.sh\n'
RATE = '''"""Postage. A parcel above 20 + 1 costs more."""
LIMIT = 20


def price(weight, express=False):
    cost = 5
    if weight > LIMIT:
        cost = cost + 7
    if express:
        cost = cost * 2
    return cost
'''
LABEL = '''def label(weight):
    width = 30
    padded = str(weight).rjust(width - 1)
    return padded + "|"
'''
VERIFY = TAP + '''set -- $(python3 -c 'from tariff.rate import price; print(price(5), price(25), price(5, True))')
ok 'light parcel' "$1" 5
ok 'heavy parcel' "$2" 12
ok 'express parcel' "$3" 10
ok 'shell works' "$(echo hi)" hi
exit $bad
'''
TARIFF = {'tariff/rate.py': RATE, 'tariff/label.py': LABEL, 'verify.sh': VERIFY, 'Makefile': MAKE}
# Every edit here has the same size as the original line, so only a careful write defeats the bytecode cache.
SEATS = 'def seats(rows):\n    return rows * 4 + 2\n'
CACHED = 'test:\n\t@PYTHONDONTWRITEBYTECODE= python3 -c "from plan import seats; assert [seats(3), seats(5)] == [14, 22]"\n'
PLAN = {'plan.py': SEATS, 'Makefile': CACHED}
# A check that stays writes down its own id, for end_own.
STAY = "import os, time; open('own-id', 'w').write(str(os.getpid())); time.sleep(900)"
UNSEEN = {f'part_{x}.py': f'def {x}(n):\n    first = n + 1\n    second = first * 3\n    return second - 4\n' for x in 'abc'}


def ids(data):
    return [f['id'] for f in data['faults']]


class Counting(Lab):
    source = 'real program'

    def test_intent_01_count_agrees_with_the_same_edits_made_by_hand(self):
        project = self.project(TARIFF)
        code, data, _, _ = self.plant(project, '--count', 6, '--json')
        self.agree(project, data)
        summary = data['summary']
        self.assertEqual(len(data['faults']), 6)
        self.assertGreater(summary['caught'], 0)
        self.assertGreater(summary['missed'], 0)
        self.assertEqual(code, 1)
        _, _, text, _ = self.plant(project, '--count', 6)
        self.assertIn(f"caught {summary['caught']} of {summary['caught'] + summary['missed']}", text)

    def test_intent_01_fault_behind_a_bytecode_cache_is_noticed(self):
        project = self.project(PLAN)
        put(project, {'.gitignore': '__pycache__/\n'})
        subprocess.run(['make', 'test'], cwd=project, check=True, capture_output=True)
        self.assertTrue((project / '__pycache__').is_dir(), 'the example must have a cache')
        code, data, _, _ = self.plant(project, '--json')
        self.agree(project, data)
        self.assertEqual((code, data['summary']['missed']), (0, 0))

    def test_intent_01_check_that_hangs_is_a_timeout_and_is_ended(self):
        mark = 'hang' + uuid.uuid4().hex
        wait = f'python3 -c "{STAY}" {mark}'
        project = self.project({'size.py': 'def size():\n    return 3\n',
                                'Makefile': f'test:\n\t@python3 -c "import size; assert size.size() == 3" 2>&1 | grep -q Error && {wait} || true\n'})
        end_own(self, mark)
        code, data, _, _ = self.plant(project, '--count', 1, '--json')
        fault = data['faults'][0]
        self.assertTrue(gone(mark), left(mark))
        self.assertEqual(self.by_hand(project, fault, seconds=10)[0], 'timeout')
        self.assertEqual((code, fault['outcome'], data['summary']['timeout']), (1, 'timeout', 1))
        self.assertEqual((data['summary']['caught'], data['summary']['missed']), (0, 0))


def left(mark):
    """What still runs, with its id and command, for the message of a check that fails."""
    return 'still runs: ' + subprocess.run(['/usr/bin/pgrep', '-fl', mark], capture_output=True, text=True).stdout


def shown(pid):
    """The start time and the command of a process, or nothing when it is gone."""
    return subprocess.run(['/bin/ps', '-ww', '-o', 'lstart=,command=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()


def end_own(test, mark):
    """Ends at the end of the test what its checks left running, by the ids that they wrote down themselves in the file own-id.
    The tool deletes the copies with these files, so they are read while it works. An id that has another start time by then is somebody else's."""
    seen, over = {}, threading.Event()

    def watch():
        while not over.wait(0.05):
            for folder, _, files in os.walk(test.base):
                if 'own-id' in files:
                    try:
                        pid = int(Path(folder, 'own-id').read_text())
                    except (OSError, ValueError):
                        continue  # deleted by now, or not yet written
                    if pid not in seen and mark in (now := shown(pid)):
                        seen[pid] = now
    thread = threading.Thread(target=watch, daemon=True)

    def end():
        over.set()
        thread.join()
        for pid, then in seen.items():
            if shown(pid) == then:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if not gone(mark):
            test.fail(left(mark))
    thread.start()
    test.addCleanup(end)


class WorkingCopy(Lab):
    source = 'real program'

    def boxes(self):
        return [p.name for p in self.temp.iterdir() if p.is_dir()]

    def test_intent_02_mixed_working_copy_is_used_as_found_and_left_byte_for_byte(self):
        project = self.project({**TARIFF, '.gitignore': '*.local\n', 'old.txt': 'old\n'})
        # The check passes only when the uncommitted, the untracked and the ignored file are all in the copy.
        put(project, {'tariff/rate.py': RATE.replace('cost = 5', 'cost = 6'), 'new file.txt': 'new\n', 'site.local': 'site\n', 'staged.txt': 'a\n',
                      'verify.sh': 'cat "new file.txt" site.local link || exit 1\npython3 -c "from tariff.rate import price; assert price(5) == 6"\n'})
        git(project, 'add', 'staged.txt')
        put(project, {'staged.txt': 'b\n'})
        (project / 'old.txt').unlink()
        (project / 'empty').mkdir()
        (project / 'link').symlink_to('new file.txt')
        (project / 'verify.sh').chmod(0o755)
        os.utime(project / 'Makefile', (1e9, 1e9))  # git would refresh its index for this one
        before = walk(project)
        code, data, _, _ = self.plant(project, '--count', 2, '--json')
        self.assertEqual(walk(project), before)
        self.assertIn(code, (0, 1))
        self.agree(project, data)
        self.assertEqual(self.boxes(), [], 'the copy is left behind')

    def test_intent_02_linked_worktree_gets_no_commit(self):
        main = self.project(PLAN, 'main')
        branch = self.base / 'my branch'
        git(main, 'worktree', 'add', '-q', '-b', 'side', branch)
        put(branch, {'Makefile': CACHED + '\t@git -c user.name=x -c user.email=x@example.invalid commit -q --allow-empty -m stray\n'})
        before = walk(main), walk(branch)
        code, data, _, _ = self.plant(branch, '--count', 2, '--json')
        self.assertEqual((walk(main), walk(branch)), before)
        self.assertNotIn('stray', git(main, 'log', '--all', '--format=%s'))
        self.assertEqual((code, data['summary']['caught']), (0, 2))

    def test_intent_02_check_cannot_write_outside_read_the_original_or_see_our_variables(self):
        outside = self.base / 'outside'
        put(outside, {'keep': 'keep\n'})
        project = self.project(PLAN)
        # 192.0.2.1 is reserved for documentation, and connecting a UDP socket sends nothing.
        net = '''import socket
try:
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).connect(('192.0.2.1', 9))
except PermissionError:
    raise SystemExit(0)
raise SystemExit('the network is open')
'''
        probe = f'''OUT={quote(outside)}; SRC={quote(project)}
echo x > "$OUT/new"; echo x > door/through; rm -f "$OUT/keep"; echo x >> "$SRC/plan.py"
if cat "$SRC/plan.py" > /dev/null; then echo 'the original can be read'; exit 1; fi
python3 testing/net.py || exit 1
echo x > "$HOME/mine" && echo x > "$TMPDIR/mine" || exit 1
test -z "$HOLDOUT_LEAK" && test "$GIVEN" = 'a b' || exit 1
python3 -c 'from plan import seats; assert [seats(3), seats(5)] == [14, 22]'
'''
        (project / 'door').symlink_to(outside)
        commit(project, 'Probe', {'testing/net.py': net, 'verify.sh': probe, 'Makefile': MAKE})
        before = walk(project), walk(outside)
        code, data, _, _ = self.plant(project, '--count', 2, '--env', 'GIVEN=a b', '--json')
        self.assertEqual((walk(project), walk(outside)), before)
        self.assertEqual((code, data['summary']['caught']), (0, 2), 'a probe got through, or the clean check failed')

    def test_intent_02_background_process_of_a_check_is_ended(self):
        mark = 'left' + uuid.uuid4().hex
        # It has its own session and holds the check's standard output open.
        # The second is for end_own, which reads the id while the copy is there.
        spawn = f"import subprocess, time\nsubprocess.Popen(['python3', '-c', {STAY!r}, '{mark}'], start_new_session=True)\ntime.sleep(1)\n"
        project = self.project({**PLAN, 'testing/spawn.py': spawn, 'Makefile': 'test:\n\t@python3 testing/spawn.py\n' + CACHED[6:]})
        end_own(self, mark)
        code, data, _, _ = self.plant(project, '--count', 1, '--json')
        self.assertTrue(gone(mark), left(mark))
        self.assertEqual((code, data['summary']['caught']), (0, 1))

    def test_intent_02_ctrl_c_leaves_no_copy_and_no_process(self):
        mark = 'stop' + uuid.uuid4().hex
        project = self.project({**PLAN, 'Makefile': f'test:\n\t@python3 -c "{STAY}" {mark}\n'})
        before = walk(project)
        end_own(self, mark)
        run = self.start(project, '--record', self.record)
        end = time.time() + 60
        while run.poll() is None and not processes(mark) and time.time() < end:
            time.sleep(0.3)
        if run.poll() is None:
            self.assertTrue(processes(mark), 'the check never started')
            self.assertTrue(self.boxes(), 'the copy is not in the temporary folder')
            os.killpg(run.pid, signal.SIGINT)
        try:
            err = run.communicate(timeout=60)[1]
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            run.communicate()
            self.fail('Ctrl-C does not end the run')
        self.there(err)
        self.assertNotEqual(run.returncode, 0)
        self.assertTrue(gone(mark), left(mark))
        self.assertEqual(self.boxes(), [])
        self.assertEqual(walk(project), before)


class Languages(Lab):
    source = 'real program'

    def test_intent_03_c_with_make_and_kept_objects_agrees_with_a_fresh_build(self):
        project = self.project({
            '.gitignore': 'build/\n',
            'src/gauge.h': 'int clamp(int value, int low, int high);\nint spare(int value);\n',
            'src/clamp.c': '#include "gauge.h"\n\nint clamp(int value, int low, int high)\n{\n    if (value < low)\n        return low;\n'
                           '    if (value > high)\n        return high;\n    return value + 0;\n}\n',
            'src/spare.c': '#include "gauge.h"\n\nint spare(int value)\n{\n    int left = value - 7;\n    left = left * 3;\n    return left;\n}\n',
            'src/main.c': '#include <stdio.h>\n#include "gauge.h"\n\nint main(void)\n{\n'
                          '    printf("%d %d %d\\n", clamp(1, 3, 9), clamp(12, 3, 9), clamp(5, 3, 9));\n    return 0;\n}\n',
            'verify.sh': TAP + "set -- $(build/gauge)\nok 'too low' \"$1\" 3\nok 'too high' \"$2\" 9\nok 'inside' \"$3\" 5\nexit $bad\n",
            'Makefile': 'build/gauge: build/clamp.o build/spare.o build/main.o\n\t@cc -o $@ $^\n'
                        'build/%.o: src/%.c src/gauge.h\n\t@mkdir -p build\n\t@cc -c -o $@ $<\ntest: build/gauge\n\t@sh verify.sh\n'})
        subprocess.run(['make', 'test'], cwd=project, check=True, capture_output=True)
        code, data, _, _ = self.plant(project, '--build', 'make build/gauge', '--count', 6, '--json')
        self.agree(project, data, build='make build/gauge')
        self.assertGreater(data['summary']['caught'], 0)
        self.assertEqual({f['file'] for f in data['faults']}, {'src/clamp.c', 'src/spare.c', 'src/main.c'})

    def test_intent_03_only_product_code_gets_a_fault(self):
        text = '"""Adds 1 + 1.\n\nx = 3 + 4\n"""\n# y = 5 + 6\ndef add(a, b):\n    return a + b\n'
        project = self.project({'lib/add.py': text, 'tests/test_add.py': 'x = 1 + 1\n', 'docs/conf.py': 'x = 1 + 1\n', 'lib/add.sh': 'x=$((1 + 1))\n',
                                'notes.md': 'x = 1 + 1\n', 'Makefile': 'test:\n\t@true\n'})
        code, data, _, _ = self.plant(project, '--json')
        self.assertEqual({(f['file'], f['line']) for f in data['faults']}, {('lib/add.py', 7)})
        self.assertEqual((code, data['summary']['caught'], data['summary']['places']), (1, 0, len(data['faults'])))
        shell = self.project({'run.sh': 'x=$((1 + 1))\n', 'Makefile': 'test:\n\t@true\n'}, 'shell only')
        _, _, _, err = self.plant(shell, code=2)
        self.assertTrue(err.strip(), 'no reason is given')

    def test_intent_03_setup_runs_once_before_the_clean_runs(self):
        project = self.project({**PLAN, 'Makefile': CACHED + '\t@test "$$(cat made.txt)" = once\n'})
        code, data, _, _ = self.plant(project, '--setup', 'echo once >> made.txt', '--count', 2, '--json')
        self.assertEqual((code, data['summary']['caught']), (0, 2))
        self.assertFalse((project / 'made.txt').exists())


class Checks(Lab):
    source = 'real program'

    def test_intent_04_each_fault_names_the_checks_that_fail_by_hand(self):
        project = self.project(TARIFF)
        _, data, _, _ = self.plant(project, '--count', 5, '--seed', 3, '--json')
        self.agree(project, data)
        told = {c['name']: c for c in data['checks']}
        self.assertEqual(set(told), {'light parcel', 'heavy parcel', 'express parcel', 'shell works'})
        for name, check in told.items():
            self.assertEqual(check['caught'], sum(name in f['checks'] for f in data['faults']), name)
            self.assertEqual((check['state'], check['command']), ('steady', 'make test'))
        self.assertEqual(told['shell works']['caught'], 0)
        _, _, text, _ = self.plant(project, '--count', 5, '--seed', 3)
        best = max(told, key=lambda n: told[n]['caught'])
        self.assertLess(text.index(best), text.rindex('shell works'), 'checks that catch nothing come last')

    def test_intent_04_every_command_runs_and_an_unnamed_failure_still_counts(self):
        project = self.project({'plan.py': SEATS, 'one.sh': 'python3 -c "from plan import seats; assert seats(3) == 14" 2>/dev/null\n',
                                'two.sh': 'python3 -c "from plan import seats; assert seats(0) == 2" 2>/dev/null\n'})
        commands = ['sh one.sh', 'sh two.sh']
        code, data, _, _ = self.plant(project, '--check', commands[0], '--check', commands[1], '--json')
        self.agree(project, data, checks=commands)
        self.assertEqual(code, 0)
        self.assertEqual({tuple(f['commands']) for f in data['faults']}, {('sh one.sh',), ('sh one.sh', 'sh two.sh')})

    def test_intent_04_crash_of_the_runner_is_caught_with_check_unknown(self):
        # The runner dies half way: the names that it prints have all passed.
        run = "echo 'ok 1 - starts'\npython3 -c 'from plan import seats; assert seats(3) == 14' 2>/dev/null || exit 3\necho 'ok 2 - seats'\n"
        project = self.project({'plan.py': SEATS, 'verify.sh': run, 'Makefile': MAKE})
        code, data, _, _ = self.plant(project, '--count', 3, '--json')
        self.agree(project, data)
        self.assertEqual((code, data['summary']['caught']), (0, 3))


class PastBugs(Lab):
    source = 'recorded'

    def history(self):
        """A history with a known answer: which commits are fixes, and which of them today's checks notice."""
        run = TAP + "set -- $(python3 -c 'from money import total; from debt import owed; import extra; print(total([1, 2]), owed(5, 9))')\n"
        project = self.project({'money.py': 'def total(items):\n    result = 1\n    for item in items:\n        result = result + item\n    return result\n',
                                'words.py': 'def title(text):\n    return text[0].upper() + text[1:]\n', 'tax.py': 'RATE = 7\n',
                                'debt.py': '# what is left\ndef owed(paid, due):\n    return paid - due\n', 'extra.py': '', 'test/run.sh': run + 'exit $bad\n',
                                'Makefile': '.PHONY: test\ntest:\n\t@sh test/run.sh\n'})
        fixed = {}

        def change(name, message, *edits):
            for file, old, new in edits:
                text = (project / file).read_text()
                self.assertIn(old, text)
                put(project, {file: text.replace(old, new)})
            fixed[name] = commit(project, message)
        change('total', 'fix: total is one too high', ('money.py', 'result = 1', 'result = 0'), ('test/run.sh', 'exit', "ok 'total' \"$1\" 3\nexit"))
        change('title', 'Fixed the title of an empty text', ('words.py', 'text[0]', 'text[:1]'))
        change('tax', 'Fix the tax rate', ('tax.py', '7', '8'))
        change('later', 'Rework the tax rate', ('tax.py', '8', '19'))
        change('debt', 'Handle debts the right way round\n\nFixes #12', ('debt.py', 'paid - due', 'due - paid'))
        change('covered', 'Cover debts', ('test/run.sh', 'exit', "ok 'debt' \"$2\" 4\nexit"))
        change('prefix', 'Add a prefix to the title', ('words.py', 'def title', 'def quoted(text):\n    return "> " + text\n\n\ndef title'))
        change('docs', 'docs: fix the guide', ('extra.py', '', 'GUIDE = 1\n'))
        change('comment', 'Fix a comment', ('debt.py', '# what is left', '# what is left to pay'))
        return project, fixed

    def undo(self, project, fix):
        """Undoes the source part of a fix in a copy of today's files, with git alone, and runs today's checks."""
        copy = self.fresh(project)
        shutil.copytree(project / '.git', copy / '.git')
        commit(copy, 'as found')
        patch = git(copy, 'diff', '--binary', '--full-index', fix + '^', fix, '--', '*.py')
        (copy.parent / 'patch').write_text(patch)
        git(copy, 'apply', '-R', '--3way', '../patch', check=False)
        if git(copy, 'diff', '--name-only', '--diff-filter=U'):
            return 'skipped', set()
        return self.judge(copy, project)[:2]

    def test_intent_05_undone_fixes_agree_with_git_and_todays_checks(self):
        project, fixed = self.history()
        # Uncommitted work belongs to today's files: without it the check cannot even start.
        put(project, {'test/run.sh': (project / 'test/run.sh').read_text().replace('import extra', 'import more'), 'more.py': ''})
        before = walk(project)
        code, data, _, _ = self.plant(project, '--count', 0, '--past', 10, '--json')
        self.assertEqual(walk(project), before)
        self.assertEqual(code, 0)
        names = ['debt', 'tax', 'title', 'total']  # newest first
        told = [next((n for n in fixed if fixed[n].startswith(p['commit']) and len(p['commit']) > 6), p['subject']) for p in data['past']]
        self.assertEqual(told, names)
        for name, past in zip(names, data['past']):
            self.assertEqual((past['outcome'], set(past['checks'])), self.undo(project, fixed[name]), name)
            self.assertEqual(past['changed_test'], name == 'total', name)
        self.assertEqual([p['outcome'] for p in data['past']], ['caught', 'skipped', 'missed', 'caught'])
        self.assertIn('text[:1]', data['past'][2]['diff'])
        _, _, text, _ = self.plant(project, '--count', 0, '--past', 10)
        self.assertIn('past bugs noticed: 1 of 1 with a test, 1 of 2 without', text)
        self.assertIn('text[:1]', text)

    def test_intent_05_shallow_clone_says_why_there_are_no_past_bugs(self):
        project, _ = self.history()
        git(self.base, 'clone', '-q', '--depth', '1', project.as_uri(), 'shallow')
        self.assertTrue((self.base / 'shallow/.git/shallow').exists())
        _, data, _, _ = self.plant(self.base / 'shallow', '--count', 1, '--json')
        self.assertEqual((data['past'], len(data['faults'])), ([], 1))
        self.assertRegex(' '.join(data['notes']), '(?i)shallow')


class Branch(Lab):
    source = 'real program'

    def test_intent_06_only_lines_that_git_diff_names(self):
        project = self.project({**UNSEEN, 'part_d.py': UNSEEN['part_a.py'], 'Makefile': 'test:\n\t@true\n'})
        git(project, 'checkout', '-q', '-b', 'side')
        commit(project, 'Fix the first part', {'part_a.py': UNSEEN['part_a.py'].replace('n + 1', 'n + 8')})
        git(project, 'checkout', '-q', 'main')
        commit(project, 'Move on', {'part_c.py': UNSEEN['part_c.py'].replace('n + 1', 'n + 9')})
        git(project, 'checkout', '-q', 'side')
        put(project, {'part_b.py': UNSEEN['part_b.py'].replace('first * 3', 'first * 5'), 'part new.py': 'def e(n):\n    return n + 6\n'})
        before = walk(project)
        code, data, _, _ = self.plant(project, '--since', 'main', '--past', 5, '--json')
        self.assertEqual(walk(project), before)
        base = git(project, 'merge-base', 'main', 'HEAD').strip()
        allowed, name = {('part new.py', 2)}, None
        for line in git(project, 'diff', '-U0', base).splitlines():
            if line.startswith('+++ b/'):
                name = line[6:].rstrip('\t')
            hunk = re.match(r'@@ .* \+(\d+)(?:,(\d+))? @@', line)
            if hunk:
                allowed |= {(name, int(hunk[1]) + i) for i in range(int(hunk[2] or 1))}
        self.assertEqual(allowed, {('part_a.py', 2), ('part_b.py', 3), ('part new.py', 2)})
        self.assertEqual({(f['file'], f['line']) for f in data['faults']}, allowed)
        self.assertEqual((code, data['past']), (1, []))

    def test_intent_06_branch_without_code_changes_has_nothing_to_plant(self):
        project = self.project(PLAN)
        git(project, 'checkout', '-q', '-b', 'side')
        commit(project, 'Write', {'README.md': 'x = 1 + 1\n'})
        for ref in ('main', 'no-such-ref'):
            _, _, _, err = self.plant(project, '--since', ref, code=2)
            self.assertTrue(err.strip(), 'no reason is given')


class Sample(Lab):
    source = 'own rule'

    def test_intent_07_seed_repeats_and_a_larger_sample_only_adds(self):
        project = self.project(UNSEEN)
        runs = [self.plant(project, '--check', 'true', '--count', n, '--seed', seed, '--json')[1] for n, seed in ((4, 5), (4, 5), (6, 5), (6, 6))]
        self.assertEqual(runs[0]['faults'], runs[1]['faults'])
        self.assertEqual(ids(runs[0]), ids(runs[2])[:4])
        self.assertNotEqual(ids(runs[2]), ids(runs[3]))
        self.assertEqual(runs[0]['summary']['seed'], 5)
        for data in runs[2:]:
            for i in (0, 3):
                self.assertEqual(len({f['file'] for f in data['faults'][i:i + 3]}), 3, 'each round takes one fault in every file')

    def test_intent_07_budget_ends_the_run(self):
        project = self.project({'long.py': ''.join(f'a{i} = {i} + 1\n' for i in range(200))})
        start = time.time()
        _, data, _, _ = self.plant(project, '--check', 'true', '--budget', '30s', '--json', code=1)
        self.assertLess(time.time() - start, 75)
        self.assertGreater(len(data['faults']), 0)
        self.assertGreaterEqual(data['summary']['places'], 200)
        self.assertLess(len(data['faults']), data['summary']['places'])

    def test_intent_07_budget_below_the_clean_runs_says_what_is_needed(self):
        _, _, _, err = self.plant(self.project(PLAN), '--check', 'sleep 2', '--budget', '3s', code=2)
        self.assertRegex(err, r'(?is)budget.*\d|\d.*budget')


class Misses(Lab):
    source = 'real program'

    def test_intent_08_report_shows_each_miss_and_no_catch_as_an_item(self):
        project = self.project(TARIFF)
        _, data, _, _ = self.plant(project, '--count', 6, '--json')
        _, _, text, _ = self.plant(project, '--count', 6)
        missed = [f for f in data['faults'] if f['outcome'] == 'missed']
        self.assertTrue(missed)
        for fault in missed:
            self.assertEqual(self.by_hand(project, fault)[0], 'missed')
            for part in (f"{fault['file']}:{fault['line']}", fault['id'], fault['before'], fault['after']):
                self.assertIn(part, text)
        for fault in data['faults']:
            self.assertEqual(fault in missed, fault['id'] in text, fault)

    def test_intent_08_equal_lines_have_their_own_id_that_survives_a_shift(self):
        text = 'def up(n):\n    n = n + 1\n    n = n + 1\n    return n\n'
        project = self.project({'up.py': text})
        first = self.plant(project, '--check', 'true', '--json')[1]
        self.assertLessEqual({2, 3}, {f['line'] for f in first['faults']})
        self.assertEqual(len(set(ids(first))), len(first['faults']))
        self.assertFalse([i for i in ids(first) if re.search(r'\s', i)])
        put(project, {'up.py': '# one\n# two\n' + text})
        second = self.plant(project, '--check', 'true', '--json')[1]
        self.assertEqual({f['id']: f['line'] + 2 for f in first['faults']}, {f['id']: f['line'] for f in second['faults']})


class Harmless(Lab):
    source = 'own rule'
    marks = '.fault-planter/harmless.txt'

    def tiny(self):
        project = self.project({'one.py': 'def one(n):\n    return n + 1\n', 'Makefile': 'test:\n\t@true\n'})
        return project, self.plant(project, '--json')[1]

    def test_intent_09_mark_counts_only_once_it_is_committed(self):
        project, clean = self.tiny()
        mark = ids(clean)[0]
        put(project, {self.marks: f'# judged by a person\n{mark} rounding hides it\n'})
        loose = self.plant(project, '--json')[1]
        self.assertEqual((loose['summary']['harmless'], sorted(ids(loose))), (0, sorted(ids(clean))))
        self.assertRegex(' '.join(loose['notes']), '(?i)harmless')
        commit(project, 'Mark')
        data = self.plant(project, '--json')[1]
        self.assertEqual((data['summary']['harmless'], data['summary']['missed']), (1, clean['summary']['missed'] - 1))
        self.assertFalse([f for f in data['faults'] if f['id'] == mark and f['outcome'] != 'harmless'])
        self.assertRegex(self.plant(project)[2], r'(?i)harmless\D*1\b|\b1\D*harmless')

    def test_intent_09_mark_committed_on_the_branch_under_test_has_no_effect(self):
        project, _ = self.tiny()
        git(project, 'checkout', '-q', '-b', 'side')
        commit(project, 'Change', {'one.py': 'def one(n):\n    return n + 2\n'})
        clean = self.plant(project, '--since', 'main', '--json')[1]
        commit(project, 'Mark', {self.marks: ''.join(f'{i} trust me\n' for i in ids(clean))})
        data = self.plant(project, '--since', 'main', '--json')[1]
        self.assertEqual((data['summary']['harmless'], data['faults']), (0, clean['faults']))
        self.assertRegex(' '.join(data['notes']), '(?i)harmless')

    def test_intent_09_mark_without_a_reason_is_refused(self):
        project = self.project({**PLAN, self.marks: 'some-id\n'})
        self.assertRegex(self.plant(project, code=2)[3], '(?i)harmless|reason')


class Flaky(Lab):
    source = 'real program'
    # The run number lives in an ignored file of the copy, so failures fall on fixed runs, the first of them after three clean ones.
    count = 'n=$(($(cat runs 2>/dev/null || echo 0) + 1)); echo $n > runs\nturn=$((n > 3 && n % 3 == 1)); run=$n\n'

    def flaky(self, verify):
        return self.project({'.gitignore': 'runs\n', 'label.py': LABEL, 'verify.sh': self.count + verify, 'Makefile': MAKE})

    def test_intent_10_check_that_fails_on_fixed_runs_never_gets_a_catch(self):
        project = self.flaky(TAP + "ok 'steady one' 1 1\nok 'late wobble' $turn 0\nok 'early wobble' $((run == 2)) 0\nexit $bad\n")
        code, data, _, _ = self.plant(project, '--count', 5, '--json')
        self.agree(project, data)
        self.assertEqual((code, data['summary']['caught'], data['summary']['missed']), (1, 0, 5))
        self.assertEqual({c['name']: (c['state'], c['caught']) for c in data['checks']},
                         {'steady one': ('steady', 0), 'late wobble': ('flaky', 0), 'early wobble': ('flaky', 0)})
        text = self.plant(project, '--count', 5)[2]
        self.assertLess(text.index('late wobble'), text.index('caught 0 of 5'), 'flaky checks come first')

    def test_intent_10_unnamed_failure_that_does_not_repeat_is_a_miss_with_a_note(self):
        project = self.flaky('exit $turn\n')
        code, data, _, _ = self.plant(project, '--count', 3, '--json')
        self.agree(project, data)
        self.assertEqual((code, data['summary']['missed']), (1, 3))
        self.assertTrue(data['notes'])

    def test_intent_10_check_that_always_fails_is_listed_and_hides_nothing(self):
        project = self.project({**TARIFF, 'verify.sh': VERIFY.replace('exit $bad', "ok 'old bug' 1 2\nexit $bad")})
        code, data, _, _ = self.plant(project, '--count', 6, '--json')
        for fault in data['faults']:
            names = self.by_hand(project, fault)[1]
            self.assertIn('old bug', names)
            names -= {'old bug'}
            self.assertEqual((fault['outcome'], set(fault['checks'])), ('caught' if names else 'missed', names), fault)
        self.assertEqual({f['outcome'] for f in data['faults']}, {'caught', 'missed'})
        self.assertEqual({c['name']: c['state'] for c in data['checks']}['old bug'], 'failing')
        text = self.plant(project, '--count', 1)[2]
        self.assertLess(text.index('old bug'), re.search(r'caught \d+ of \d+', text).start())

    def test_intent_10_clean_project_that_fails_without_a_name_stops_the_run(self):
        project = self.project({**PLAN, 'Makefile': 'test:\n\t@echo broken; exit 1\n'})
        _, _, _, err = self.plant(project, code=2)
        self.assertTrue(err.strip(), 'no reason is given')
        self.assertFalse(self.record.exists(), 'a run that ends with 2 is not recorded')


class Record(Lab):
    source = 'own rule'

    def test_intent_11_each_run_adds_a_dated_line_and_a_change_is_shown(self):
        project = self.project({**PLAN, 'Makefile': 'test:\n\t@sh verify.sh\n', 'verify.sh': 'true\n'})
        days = [datetime.datetime.now(datetime.UTC).date(), datetime.date.today()]
        _, data, _, _ = self.plant(project, '--count', 2, '--json')
        first = self.record.read_text()
        head = commit(project, 'Check it', {'verify.sh': 'python3 -c "from plan import seats; assert seats(3) == 14"\n'})
        text = self.plant(project, '--count', 2)[2]
        self.assertTrue(self.record.read_text().startswith(first), 'old lines stay as they are')
        old, new = map(json.loads, self.record.read_text().splitlines())
        self.assertEqual(old['summary'], data['summary'])
        self.assertEqual((old['summary']['caught'], new['summary']['caught']), (0, 2))
        self.assertTrue({'date', 'project', 'commit', 'settings', 'summary', 'past'} <= set(new))
        self.assertTrue(head.startswith(new['commit'][:7]) and len(new['commit']) > 6)
        day = datetime.date.fromisoformat(new['date'][:10])
        self.assertTrue(min(days) <= day <= max(days) + datetime.timedelta(days=1))
        self.assertRegex(text, r'(?i)since|last|change|before|previous')
        self.assertRegex(text, r'\b0 of 2\b|\b0 to 2\b|\b0 ?%|\+ ?2\b|\+ ?100', 'the fall or rise is not shown')

    def test_intent_11_default_record_is_outside_and_one_inside_is_refused(self):
        project = self.project(PLAN)
        before = walk(project)
        self.plant(project, '--record', 'rec.jsonl', code=2, cwd=project, record=False)
        self.assertEqual(walk(project), before)
        self.plant(project, '--count', 1, code=0, record=False)
        self.assertEqual(len((self.home / '.local/state/fault-planter/record.jsonl').read_text().splitlines()), 1)
        self.assertEqual(walk(project), before)


class Agent(Lab):
    source = 'own rule'

    def test_intent_12_exit_status_follows_the_outcomes(self):
        project = self.project({**PLAN, 'loose.sh': 'echo noise; echo noise >&2\n'})
        for command, status in (('make test', 0), ('sh loose.sh', 1)):
            _, data, _, _ = self.plant(project, '--check', command, '--count', 2, '--json', code=status)
            self.assertEqual(data['summary']['exit'], status)

    def test_intent_12_json_has_the_agreed_fields(self):
        data = self.plant(self.project(TARIFF), '--count', 2, '--json')[1]
        self.assertTrue({'summary', 'faults', 'past', 'checks', 'notes'} <= set(data))
        self.assertTrue({'caught', 'missed', 'invalid', 'timeout', 'harmless', 'places', 'seed', 'exit'} <= set(data['summary']))
        for fault in data['faults']:
            self.assertTrue({'id', 'file', 'line', 'before', 'after', 'outcome', 'checks', 'commands'} <= set(fault))
            self.assertIn(fault['outcome'], OUTCOMES)
        for check in data['checks']:
            self.assertTrue({'name', 'command', 'state', 'caught'} <= set(check))
        self.assertTrue(all(isinstance(note, str) for note in data['notes']))

    def test_intent_12_wrong_use_ends_with_2_and_a_reason(self):
        project = self.project(PLAN)
        (self.base / 'plain').mkdir()
        for folder, *options in ((project, '--no-such-option'), (project, '--budget', 'soon'), (self.base / 'missing',)):
            _, _, _, err = self.plant(folder, *options, code=2)
            self.assertTrue(err.strip(), 'no reason is given')

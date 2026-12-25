"""Intents 1, 3, 8 and 12: what is planted, what comes of it, and how it is reported."""
import json, os, shutil, subprocess, unittest

from tests.common import CONTAINED, ROOT, Case, outside_only

GO = ['--env', 'GOMAXPROCS=2', '--env', 'GOFLAGS=-p=2']


class ByHand(Case):
    source = 'real program'  # the example's own make test, after the same edit by hand in a fresh copy

    def by_hand(self, project, fault, commands):
        """The shell's exit status for each command. The sandbox profile is not the product's."""
        box = self.dir + '/hand'
        shutil.copytree(project, box + '/src')
        for folder in 'home', 'tmp':
            os.mkdir(f'{box}/{folder}')
        with open(f"{box}/src/{fault['file']}") as f:
            lines = f.read().split('\n')
        old = lines[fault['line'] - 1]
        self.assertEqual(old.strip(), fault['before'])
        lines[fault['line'] - 1] = old.replace(fault['before'], fault['after'])
        with open(f"{box}/src/{fault['file']}", 'w') as f:
            f.write('\n'.join(lines))
        real = os.path.expanduser('~')
        env = {'PATH': os.environ['PATH'], 'HOME': box + '/home', 'TMPDIR': box + '/tmp', 'GOMAXPROCS': '2',
               'GOFLAGS': '-p=2', 'GOCACHE': self.dir + '/hand-cache', 'PYENV_ROOT': os.environ.get('PYENV_ROOT', real + '/.pyenv'),
               'RUSTUP_HOME': os.environ.get('RUSTUP_HOME', real + '/.rustup')}
        os.makedirs(env['GOCACHE'], exist_ok=True)
        script = '\n'.join(f'( {command} ) >/dev/null 2>&1; echo $?' for command in commands)
        sandbox = [] if CONTAINED else ['sandbox-exec', '-D', 'BOX=' + os.path.realpath(self.dir), '-f', ROOT + '/tests/hand.sb']
        output = subprocess.run([*sandbox, '/bin/sh', '-c', script], cwd=box + '/src', env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True).stdout
        shutil.rmtree(box)
        return [int(status) for status in output.split()]

    def compare(self, example, build, untested, alone, *options):
        """alone holds, for each check that the runner names, the command that runs only this one."""
        project = self.project(example)
        status, out, err = self.tool(project, '--json', *options)
        result = json.loads(out)
        faults, summary = result['faults'], result['summary']
        with open(f"{project}/{faults[0]['file']}") as f:
            first = f.readline().strip()
        nothing = {'file': faults[0]['file'], 'line': 1, 'before': first, 'after': first}
        commands = [build, 'make test', *alone.values()]
        self.assertEqual(self.by_hand(project, nothing, commands), [0] * len(commands))
        for fault in faults:
            with self.subTest(fault=fault):
                broken, failed, *each = self.by_hand(project, fault, commands)
                wanted = 'invalid' if broken else 'caught' if failed else 'missed'
                self.assertEqual(fault['outcome'], wanted)
                self.assertEqual(fault['commands'], ['make test'] if wanted == 'caught' else [])
                self.assertEqual(fault['checks'], [] if broken else [n for n, code in zip(alone, each) if code])
                if fault['line'] >= untested:
                    self.assertIn(wanted, ('missed', 'invalid'))
        outcomes = [fault['outcome'] for fault in faults]
        for name in 'caught', 'missed', 'invalid', 'timeout', 'harmless':
            self.assertEqual(summary[name], outcomes.count(name))
        self.assertGreater(summary['caught'], 0)
        self.assertGreater(summary['missed'], 0)
        self.assertEqual(summary['places'], len(faults))
        self.assertEqual((status, summary['exit']), (1, 1))
        self.assertEqual({(c['name'], c['command'], c['state'], c['caught']) for c in result['checks']},
                         {(n, 'make test', 'steady', sum(n in f['checks'] for f in faults)) for n in alone})

    def test_python(self):
        self.compare('python', 'python3 -m py_compile till.py', 10, {
            f'{name} (test_till.Total.{name})': 'python3 -m unittest test_till.Total.' + name
            for name in ('test_few', 'test_many')})

    @unittest.skipUnless(shutil.which('go'), 'Go is not installed')
    def test_go(self):
        self.compare('go', "go test -run '^$' ./...", 16, {
            name: f"[ -x ../tmp/t ] || go test -c -o ../tmp/t . && ../tmp/t -test.run '^{name}$'" for name in ('TestClampHigh', 'TestClampLow')}, *GO)

    @unittest.skipUnless(shutil.which('cargo'), 'Rust is not installed')
    def test_rust(self):
        self.compare('rust', 'cargo test --no-run', 6, {
            f'tests::{name}': f'cargo test --lib -- --exact tests::{name}' for name in ('few', 'one')})

    def test_c(self):
        self.compare('c', 'cc -c -o tmp.o till.c && cc -c -o tmp.o test_till.c', 13, {})


class Damage(Case):
    source = 'real program'  # the shell says what each command does, the disk says what is left

    def victim(self):
        path = self.dir + '/victim'
        with open(path, 'w') as f:
            f.write('precious')
        return path

    def safe(self, victim):
        with open(victim) as f:
            self.assertEqual(f.read(), 'precious')

    @outside_only
    def test_a_fault_that_deletes_a_real_file_is_refused(self):
        victim = self.victim()
        project = self.project({'keep.py': 'KEEP = True\n'})
        status, out, _ = self.tool(project, '--json', '--env', 'VICTIM=' + victim, '--check',
                                   'grep -q True keep.py || rm "$VICTIM"')
        self.assertEqual((status, json.loads(out)['summary']['caught']), (0, 2))
        self.safe(victim)

    def test_a_source_file_turned_into_a_link_is_not_written_through(self):
        victim = self.victim()
        project = self.project({'keep.py': 'KEEP = True\n'})
        status, out, _ = self.tool(project, '--json', '--env', 'VICTIM=' + victim, '--check',
                                   'grep -q True keep.py || { ln -sf "$VICTIM" keep.py; exit 1; }')
        self.assertEqual((status, json.loads(out)['summary']['caught']), (0, 2))
        self.safe(victim)

    def test_a_folder_turned_into_a_link_stops_the_run(self):
        os.mkdir(self.dir + '/real')
        project = self.project({'lib/keep.py': 'KEEP = True\n'})
        status, out, err = self.tool(project, '--env', f'REAL={self.dir}/real', '--check',
                                     'grep -q True lib/keep.py || { rm -r lib; ln -s "$REAL" lib; }')
        self.assertEqual((status, out), (2, ''))
        self.assertIn('replaced the folder', err)
        self.assertEqual(os.listdir(self.dir + '/real'), [])


class Outcomes(Case):
    source = 'real program'  # the exit status or the endless run of a shell command

    def outcomes(self, *options):
        status, out, err = self.tool(self.project({'step.py': 'STEP = 1\n'}), '--json', *options)
        return status, {f['after']: (f['outcome'], f['commands']) for f in json.loads(out)['faults']}, err

    def test_every_check_runs_and_says_what_it_caught(self):
        first, second, never = 'grep -q STEP step.py', 'grep -q 1 step.py', 'true'
        status, found, _ = self.outcomes('--check', first, '--check', never, '--check', second)
        self.assertEqual(found, {'STEP = 2': ('caught', [second]), 'pass': ('caught', [first, second])})
        self.assertEqual(status, 0)

    def test_a_check_that_hangs_is_timed_out_and_not_caught(self):
        status, found, _ = self.outcomes('--check', '! grep -q 2 step.py || sleep 1000')
        self.assertEqual(found, {'STEP = 2': ('timeout', []), 'pass': ('missed', [])})
        self.assertEqual(status, 1)

    def test_a_check_that_prints_without_end_is_stopped(self):
        status, found, _ = self.outcomes('--check', '! grep -q 2 step.py || yes')
        self.assertEqual(found['STEP = 2'], ('timeout', []))

    def test_a_given_build_command_sorts_out_what_is_invalid(self):
        status, found, _ = self.outcomes('--build', 'grep -q STEP step.py', '--check', 'grep -q 1 step.py')
        self.assertEqual(found, {'STEP = 2': ('caught', ['grep -q 1 step.py']), 'pass': ('invalid', [])})
        self.assertEqual(status, 0)

    def test_make_that_has_nothing_to_do_ran_no_check(self):
        for files in {'test/x': ''}, {'Makefile': 'test:\n\ttrue\n', 'test': ''}:
            shutil.rmtree(self.dir + '/project', ignore_errors=True)
            status, out, err = self.tool(self.project({'step.py': 'STEP = 1\n'} | files))
            self.assertEqual((status, out), (2, ''))
            self.assertIn('--check', err)
        # A stamp is another matter: make runs the check again as soon as a fault is newer.
        project = self.project({'step.py': 'STEP = 1\n', 'Makefile': 'test: stamp\n'
                                'stamp: step.py\n\tgrep STEP step.py\n\ttouch stamp\n'}, 'stamped')
        status, out, err = self.tool(project)
        self.assertEqual(status, 1, err)
        self.assertIn('caught 1 of 2', out)

    def test_a_quiet_make_test_did_run(self):
        # In the sandbox Apple's make complains about its cache, and that is then the only line there is.
        project = self.project({'step.py': 'STEP = 1\n', 'Makefile': 'test:\n\t@grep -q 1 step.py\n'})
        status, out, err = self.tool(project)
        self.assertEqual(status, 0, err)
        self.assertIn('caught 2 of 2', out)

    def test_nothing_valid_is_2(self):
        project = self.project({'step.py': 'STEP = 1\n'})
        for options, reason in ((['--build', 'grep -q "STEP = 1" step.py'], 'no valid fault'), (['--count', '0'], 'no valid fault'),
                                (['--build', 'false'], 'the build fails on the clean project')):
            status, out, err = self.tool(project, '--check', 'true', *options)
            self.assertEqual((status, out), (2, ''))
            self.assertIn(reason, err)


class Rules(Case):
    source = 'own rule'

    def planted(self, project, *options):
        _, out, err = self.tool(project, '--json', '--check', 'true', '--build', 'true', *options)
        self.assertTrue(out, err)
        return json.loads(out)

    def test_where_faults_go_in_each_language(self):
        project = self.project({
            'a.py': "'''Text 1 + 1.'''\ndef f(x):\n    \"one line 2 + 2\"\n    # 3 + 3\n"
                    '    y = "# no comment" and x  # 4 + 4\n    text = """\n    5 + 5\n    """\n    assert y == text\n',
            'b.go': 'package b\n\nimport (\n\t"x/1"\n)\n\nvar ok = true /* 7 + 7 */\nvar u = "http://x" // 6 + 6\n',
            'c.c': '/* 1\n 2 + 2 */\n#define N 3 // 4 + 4\n',
            'd.ts': 'const x = a === 1;\n',
            'e.rs': "fn f<'a>(x: &'a i32) -> bool { // 8 + 8\n    *x > 1\n}\n#[cfg(test)]\nmod checks { fn g() { 9 + 9; } }\n",
            'test_a.py': 'x = 1\n', 'tests/a.py': 'x = 1\n', 'docs/a.py': 'x = 1\n', '.tools/a.py': 'x = 1\n',
            'example/a.py': 'x = 1\n', 'benchmark/a.py': 'x = 1\n', 'bench/a.py': 'x = 1\n', 'lib/perf/a.py': 'x = 1\n',
            'd.js': "'use strict';\n", 'd.min.js': 'x = 1\n', 'vendor/a.go': 'var x = 1\n', 'run.sh': 'x=1\n'})
        with open(project + '/latin.py', 'wb') as f:
            f.write(b'x = "\xe9"\n')
        result = self.planted(project)
        self.assertEqual({(f['file'], f['line'], f['after']) for f in result['faults']}, {
            ('a.py', 5, 'y = "# no comment" or x  # 4 + 4'), ('a.py', 5, 'pass'),
            ('a.py', 9, 'assert y != text'), ('a.py', 9, 'pass'),
            ('b.go', 7, 'var ok = false /* 7 + 7 */'), ('c.c', 3, '#define N 4 // 4 + 4'),
            ('d.ts', 1, 'const x = a !== 1;'), ('d.ts', 1, 'const x = a === 2;'),
            ('e.rs', 2, '*x >= 1'), ('e.rs', 2, '*x > 2')})
        self.assertEqual(len(result['faults']), 10)  # none twice, also not in the name of the file that cannot be read
        notes = '\n'.join(result['notes'])
        self.assertIn('1 .sh', notes)
        self.assertIn('latin.py', notes)

    def test_every_operator_turns_into_its_opposite(self):
        swaps = {'d.js': '== != | != == | <= < | >= > | < <= | > >= | + - | - + | * / | / * | && || | || && | === !== | !== ===',
                 'a.py': 'and or | or and', 'b.js': 'true false | false true', 'b.py': 'True False | False True'}
        files, wanted = {}, set()
        for file, text in swaps.items():
            # An "if" is never removed, so each line has one fault.
            line = {'a.py': 'if a {} b: x()\n', 'b.py': 'if {}: x()\n', 'b.js': 'if ({}) x()\n'}.get(file, 'if (a {} b) x()\n')
            pairs = [pair.split() for pair in text.split(' | ')]
            files[file] = ''.join(line.format(old) for old, _ in pairs)
            wanted |= {(file, number, line.format(new).strip()) for number, (_, new) in enumerate(pairs, 1)}
        faults = self.planted(self.project(files))['faults']
        self.assertEqual({(f['file'], f['line'], f['after']) for f in faults}, wanted)
        self.assertEqual(len(faults), len(wanted))

    def test_a_seed_gives_one_order_and_ids_that_last(self):
        project = self.project({'a.py': 'x = 1\nx = 1\n', 'b.py': 'y = 2\n'})
        whole = self.planted(project)['faults']
        self.assertEqual(self.planted(project, '--count', '3')['faults'], whole[:3])
        self.assertNotEqual(self.planted(project, '--count', '3', '--seed', '2')['faults'], whole[:3])
        self.assertEqual([{f['file'] for f in whole[n:n + 2]} for n in (0, 2)], [{'a.py', 'b.py'}] * 2)
        ids = {f['id'] for f in whole}
        progress = self.tool(project, '--check', 'true', '--count', '1')[2]
        self.assertIn(f"missed {whole[0]['file']}:{whole[0]['line']} {whole[0]['id']}\n", progress)
        self.assertEqual(len(ids), 6)
        self.assertFalse(any(' ' in i for i in ids))
        with open(project + '/a.py', 'w') as f:
            f.write('import os\n\nx = 1\nx = 1\n')
        self.assertEqual({f['id'] for f in self.planted(project)['faults']}, ids)


class Report(Case):
    source = 'own rule'

    def test_a_long_line_is_cut_only_where_something_is_missing(self):
        long = 'x = 1  # ' + 'y' * 300
        text = self.tool(self.project({'a.py': long + '\n'}), '--check', 'true')[1]
        self.assertIn(f'  - {long[:190]}...\n', text)

    def test_text_and_json_say_the_same(self):
        project = self.project({'step.py': 'STEP = 1\n', 'more.py': 'MORE = 1\n'})
        check = 'grep -q STEP step.py'
        status, out, _ = self.tool(project, '--check', check, '--json')
        result = json.loads(out)
        self.assertEqual(list(result), ['summary', 'faults', 'past', 'checks', 'notes'])
        self.assertEqual(result['summary'], {'caught': 1, 'missed': 3, 'invalid': 0, 'timeout': 0, 'harmless': 0,
                                             'places': 4, 'seed': 1, 'exit': 1})
        for fault in result['faults']:
            self.assertEqual(list(fault), ['id', 'file', 'line', 'before', 'after', 'outcome', 'checks', 'commands'])
        text_status, text, _ = self.tool(project, '--check', check)
        self.assertEqual((status, text_status), (1, 1))
        self.assertEqual(text.splitlines()[0], 'caught 1 of 4')
        for fault in result['faults']:
            item = f"missed {fault['file']}:{fault['line']} {fault['id']}\n  - {fault['before']}\n  + {fault['after']}\n"
            self.assertEqual(item in text, fault['outcome'] == 'missed')
        self.assertIn(f'caught 1: {check}', text)
        for note in result['notes']:
            self.assertIn(note, text)

"""ADR-003: what a terminal shows, and that everything else stays plain."""
import fcntl, json, os, pty, re, select, struct, subprocess, sys, termios, tempfile, time, unicodedata

from tests.common import ROOT, Case, outside_only

CHECK = 'grep -q STEP step.py'
NEON, DEEP = (184, 44, 255), (55, 13, 77)
STOPS = (168, 112, 255), (0, 176, 255), (255, 94, 135)
GREEN, AMBER, RED, GREY = (41, 201, 121), (251, 183, 41), (255, 85, 85), (138, 130, 158)
TURN = {tuple(round(a + (b - a) * step / 100) for a, b in zip(STOPS[i], STOPS[(i + 1) % 3])) for i in range(3) for step in range(100)}
MARKS = {'●': GREEN, '▲': AMBER, '✕': RED, '?': AMBER}
# The leader of the session waits until all is read, because macOS drops what is unread when a leader ends.
LEAD = ('import fcntl, os, signal, subprocess, sys, termios; os.setsid(); fcntl.ioctl(0, termios.TIOCSCTTY, 0); '
        'process = subprocess.Popen(sys.argv[1:]); signal.signal(signal.SIGINT, signal.SIG_IGN); '
        'status = process.wait(); termios.tcdrain(1); sys.exit(status)')


class Screen:
    """A terminal that knows only the escapes that the tool may use, and fails on any other."""

    def __init__(self, columns):
        self.columns, self.rows, self.x, self.y, self.style = columns, [{}], 0, 0, (None, None, False)
        self.cursor, self.wrapped, self.before_up, self.seen = True, False, [], set()

    def feed(self, data):
        for escape, letter in re.findall(r'\x1b(\[[0-9;?]*[A-Za-z]|.)|([^\x1b])', data, re.S):
            if escape:
                self.escape(escape)
            elif letter == '\n':
                self.y += 1
                self.rows += [{}] * (self.y == len(self.rows))
            elif letter == '\r':
                self.x = 0
            else:
                assert unicodedata.category(letter)[0] != 'C', repr(letter)
                wide = 2 if unicodedata.east_asian_width(letter) in 'WF' else 1
                self.wrapped |= self.x + wide > self.columns
                self.rows[self.y][self.x] = letter, *self.style
                self.seen.add((letter, self.style[0]))
                self.x += wide

    def escape(self, escape):
        numbers, kind = escape[1:-1], escape[-1]
        if escape in ('[?25l', '[?25h'):
            self.cursor = kind == 'h'
        elif escape == '[K':
            self.rows[self.y] = {x: cell for x, cell in self.rows[self.y].items() if x < self.x}
        elif kind == 'A':
            self.before_up.append(self.text())
            self.y -= int(numbers)
            assert self.y >= 0
        elif kind == 'm':
            colour, ground, bold = self.style
            codes = [int(number or 0) for number in numbers.split(';')]
            while codes:
                code, *codes = codes
                if code == 0:
                    colour, ground, bold = None, None, False
                elif code == 1:
                    bold = True
                else:
                    assert code in (38, 48) and codes[0] == 2, escape
                    rgb, codes = tuple(codes[1:4]), codes[4:]
                    colour, ground = (rgb, ground) if code == 38 else (colour, rgb)
            self.style = colour, ground, bold
        else:
            raise AssertionError(repr(escape))

    def text(self):
        return '\n'.join(''.join(row[x][0] for x in sorted(row)) for row in self.rows)

    def cells(self):
        return [cell for row in self.rows for cell in row.values()]


@outside_only  # a sandbox has no terminals to give
class Look(Case):
    source = 'own rule'  # ADR-003, on a real run and a real pseudo-terminal

    def small(self):
        """Something caught, missed, always failing and not noticed, and a line with what a terminal must not get."""
        project = self.project({'step.py': 'STEP = 1\n', 'old.py': 'old = 1  # \x1b[31mred\t中文 é\n', 'check.sh':
                                f'{CHECK} && echo "ok 1 - step" || echo "not ok 1 - step"\necho "not ok 2 - always"\n{CHECK}\n'})
        with open(project + '/old.py', 'w') as f:
            f.write('old = 3  # \x1b[31mred\t中文 é ' + 'and a long tail ' * 10 + '\n')
        self.git(project, 'commit', '-q', '-a', '-m', 'fix old')
        return project

    def on_terminal(self, *words, columns=80, lines=50, env={}, press=None):
        """Runs the program on a terminal of its own. press is a text to wait for before Ctrl-C."""
        main, side = pty.openpty()
        fcntl.ioctl(side, termios.TIOCSWINSZ, struct.pack('HHHH', lines, columns, 0, 0))
        if words[0] != 'make':
            words = [sys.executable, '-m', 'fault_planter', *words, '--record', tempfile.mkdtemp(dir=self.dir) + '/r']
        env = os.environ | {'TMPDIR': self.boxes, 'TERM': 'xterm-256color', 'LC_ALL': 'en_US.UTF-8', 'NO_COLOR': '',
                            'PH_PANE': ''} | env
        process = subprocess.Popen([sys.executable, '-c', LEAD, *words], cwd=ROOT, env=env, stdin=side, stdout=side, stderr=side)
        data, end = b'', time.monotonic() + 120
        while process.poll() is None:
            self.assertLess(time.monotonic(), end, data)
            if select.select([main], [], [], 0.1)[0]:
                data += os.read(main, 65536)
            if press and press in data.decode('utf-8', 'replace'):
                os.write(main, b'\x03')
                press = None
        os.close(main)
        os.close(side)
        return process.returncode, data.decode()

    def drawn(self, *arguments, columns=80, **more):
        status, data = self.on_terminal(*arguments, columns=columns, **more)
        screen = Screen(columns)
        screen.feed(data)
        self.assertFalse(screen.wrapped, screen.text())
        self.assertTrue(screen.cursor)
        self.assertEqual((screen.x, screen.style), (0, (None, None, False)))
        self.assertFalse(re.search('[◐◓◑◒]', screen.text()), screen.text())
        return status, screen

    def test_a_run_has_the_exact_colours_and_no_others(self):
        project = self.small()
        plain = self.tool(project, '--check', 'sh check.sh', '--build', 'true')[1]
        for columns, pane in (80, ''), (120, 'x'):
            with self.subTest(columns=columns, pane=pane):
                status, screen = self.drawn(project, '--check', 'sh check.sh', '--build', 'true', columns=columns, env={'PH_PANE': pane})
                self.assertEqual(status, 1, screen.text())
                used = {colour for _, colour in screen.seen}
                self.assertLessEqual({GREEN, AMBER, RED, GREY, None}, used)
                glow = used - {GREEN, AMBER, RED, GREY, None}
                if pane:
                    self.assertEqual(glow, {NEON})
                else:
                    self.assertGreater(len(glow), 40)
                    far = [one for one in glow if min(max(abs(a - b) for a, b in zip(one, other)) for other in TURN) > 2]
                    self.assertEqual(far, [])
                self.assertEqual({ground for _, _, ground, _ in screen.cells()}, {None, DEEP})
                for mark, colour in MARKS.items():
                    self.assertLessEqual({used for letter, used in screen.seen if letter == mark}, {colour, None, GREY})
                self.assertLessEqual({(mark, MARKS[mark]) for mark in '●▲✕'}, screen.seen)
                self.assertEqual({letter for letter, _ in screen.seen if letter in '◐◓◑◒'}, set('◐◓◑◒'))
                self.assertIn('╭', screen.text())
                self.assertNotIn('[31m', screen.text())
                # The bars start from nothing and end at their value.
                full = [text.count('█') for text in screen.before_up]
                self.assertLess(full[0], full[-1])
                if columns == 80:
                    packed = re.sub(r'[\s│█▏▎▍▌▋▊▉]', '', screen.text())
                    for line in plain.splitlines()[:-1]:
                        if 'tail' not in line:
                            self.assertIn(re.sub(r'\s|\x1b\[31m', '', line), packed)

    def test_another_locale_gets_ascii(self):
        status, screen = self.drawn(self.small(), '--check', 'sh check.sh', '--count', '2', columns=40, lines=8,
                                    env={'LC_ALL': 'en_US.US-ASCII'})
        self.assertEqual(status, 1, screen.text())
        self.assertTrue(screen.text().isascii())
        self.assertIn('+-', screen.text())
        self.assertIn(('!', AMBER), screen.seen)
        self.assertEqual(screen.before_up, [])  # the box is taller than this terminal

    def test_ctrl_c_leaves_a_clean_terminal(self):
        status, screen = self.drawn(self.small(), '--check', 'sleep 30', press='sleep 30')
        self.assertEqual(status, 2)
        self.assertEqual(screen.text(), '✕ fault-planter: interrupted\n')
        self.assertIn(('✕', RED), screen.seen)
        self.assertEqual(os.listdir(self.boxes), [])

    def test_ctrl_c_while_the_bars_fill_changes_nothing(self):
        project = self.small()
        status, screen = self.drawn(project, '--check', CHECK, '--count', '2', '--past', '0', press='╰')
        self.assertEqual(status, 1, screen.text())
        self.assertIn('notes:', screen.text())
        self.assertNotIn('interrupted', screen.text())
        self.assertNotIn('^C', screen.text())

    def test_an_error_keeps_its_words(self):
        status, screen = self.drawn(self.small(), '--check', 'false', columns=200)
        self.assertEqual(status, 2)
        self.assertIn('✕ fault-planter: the check fails on the clean project, and names no check that fails: false\n', screen.text())

    def test_a_long_error_is_wrapped(self):
        status, screen = self.drawn(self.small(), '--check', 'echo the harbour is closed today; false', columns=40)
        self.assertEqual(status, 2)
        words = ' '.join(screen.text().split())
        self.assertIn('✕ fault-planter: the check fails on the clean project, and names no check that fails:', words)

    def test_make_look_shows_a_recorded_run(self):
        for columns, env in (30, {}), (60, {'PH_PANE': 'x', 'LC_ALL': 'C'}):
            start = time.monotonic()
            status, screen = self.drawn('make', '-s', 'look', columns=columns, env=env)
            self.assertLess(time.monotonic() - start, 30)
            self.assertEqual(status, 0, screen.text())
            self.assertIn('pflag', screen.text())
            self.assertEqual(screen.text().isascii(), 'LC_ALL' in env)
            self.assertNotIn('/Users', screen.text())

    def test_everything_else_is_plain(self):
        project = self.small()
        options = '--check', CHECK, '--build', 'true', '--count', '2'
        status, out, err = self.tool(project, *options)
        self.assertNotIn('\x1b[3', err)
        for env in {'NO_COLOR': '1'}, {'TERM': 'dumb'}:
            seen = self.on_terminal(project, *options, env=env)
            # The project has a colour and a tab in a line of code. A pipe gets them, and a terminal must not.
            self.assertIn('\x1b[31mred\t', out)
            words = (err + out).replace('\x1b[31m', '').replace('\t', ' ')
            self.assertEqual(seen, (status, words.replace('\n', '\r\n')))
        seen = self.on_terminal(project, *options, '--json')
        self.assertEqual(seen[0], status)
        self.assertNotIn('\x1b', seen[1])
        found = re.search(r'^\{.*^\}', seen[1].replace('\r', ''), re.S | re.M)
        self.assertEqual(json.loads(found[0])['summary']['exit'], status)


class Letters(Case):
    source = 'real program'  # the C library's locale

    def test_a_letter_that_the_locale_cannot_show_does_not_end_the_run(self):
        project = self.project({'step.py': 'STEP = 1\n', 'old.py': 'old = 1  # café 中文\n'})
        process = self.start(project, '--check', CHECK, '--build', 'true', env={'LC_ALL': 'en_US.ISO8859-1'}, text=False)
        out, err = process.communicate()
        self.assertEqual(process.returncode, 1, err)
        self.assertIn(b'# caf\xe9 ??\n', out)
        self.assertIn(b'\nnotes:\n', out)

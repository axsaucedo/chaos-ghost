"""How it looks on a terminal, from ADR-003, written before it was built. Builders do not read this file."""
import json
import re
import sys
import time
from pathlib import Path

from lab import PATH, ROOT, Lab, Screen, commit, on_terminal

NEON, GROUND, GREY = (184, 44, 255), (55, 13, 77), (138, 130, 158)
GREEN, AMBER, RED = (41, 201, 121), (251, 183, 41), (255, 85, 85)
STOPS = (168, 112, 255), (0, 176, 255), (255, 94, 135)
MARKS = {'caught': ('●', GREEN), 'missed': ('▲', AMBER), 'timeout': ('✕', RED)}
TURN = '◐◓◑◒'
SEED = 59  # caught, caught, missed in a long line, missed in a short one, and as the fifth a loop without an end
BANNER = '''def banner(name):
    return "漢字 " + name.strip().title() + " of the harbour office, open from Monday to Saturday, closed in the first week of " + str(4)
'''
DRAIN = '''def drain(level):
    turns = 0
    while level > 0:
        level = level - 1
        turns = turns + 1
    return turns
'''
FEE = 'def fee(weight):\n    cost = weight * 2\n    spare = 7\n    return cost\n'
RUN = '''set -- $(python3 -c 'from harbour.fee import fee; from harbour.drain import drain; print(fee(2), drain(3))')
n=0; bad=0
ok() { n=$((n+1)); if [ "$2" = "$3" ]; then echo "ok $n - $1"; else echo "not ok $n - $1"; bad=1; fi; }
ok 'drain of three' "$2" 3
ok 'shell works' "$(echo hi)" hi
'''
FEE_CHECK = 'ok \'fee of two\' "$1" 6\n'
SHOWN = {}  # one run serves several checks


def squash(text):
    """Without blanks and lines of a box, so that it does not matter where a line is broken."""
    return re.sub(r'[\s─-▟]', '', text)


def turning(colour):
    """Whether it lies between two of the three stops, give or take the rounding."""
    for a, b in zip(STOPS, STOPS[1:] + STOPS[:1]):
        by = max(range(3), key=lambda n: abs(b[n] - a[n]))
        part = isinstance(colour, tuple) and (colour[by] - a[by]) / (b[by] - a[by])
        if part is not False and -0.02 <= part <= 1.02 and all(abs(a[n] + (b[n] - a[n]) * part - colour[n]) <= 3 for n in range(3)):
            return True
    return False


class Look(Lab):
    def harbour(self, name):
        (self.base / name).mkdir()  # the title of the box is the same in each run
        project = self.project({'harbour/banner.py': BANNER.replace('.strip()', ''), 'harbour/drain.py': DRAIN, 'harbour/fee.py': FEE,
                                'test/run.sh': RUN + 'exit $bad\n', 'Makefile': '.PHONY: test\ntest:\n\t@sh test/run.sh\n'}, name + '/harbour')
        commit(project, 'fix: the fee is too low', {'harbour/fee.py': FEE.replace('* 2', '* 3'), 'test/run.sh': RUN + FEE_CHECK + 'exit $bad\n'})
        commit(project, 'fix: a name with blanks around it', {'harbour/banner.py': BANNER})
        return project

    def on(self, project, *options, env=None, **how):
        env = {'PATH': PATH, 'HOME': str(self.home), 'TMPDIR': str(self.temp), 'LANG': 'en_US.UTF-8', 'TERM': 'xterm-256color',
               'PYTHONPATH': str(ROOT), 'PYTHONDONTWRITEBYTECODE': '1'} | (env or {})
        command = [sys.executable, '-m', 'fault_planter', str(project), '--record', str(project) + '.jsonl', *map(str, options)]
        shown = on_terminal(command, env, self.base, **how)
        self.assertNotIn(b'Traceback', shown['tty'] + shown.get('err', b''))
        return shown | {'base': str(self.base), 'size': (how.get('width', 80), 24)}

    def look(self, name, **how):
        if name not in SHOWN:
            more = ['--count', 5 if name in ('full', 'json') else 4] + ['--json'] * (name == 'json')
            SHOWN[name] = self.on(self.harbour(name), '--seed', SEED, *more, **how)
        self.assertEqual(SHOWN[name]['code'], 1)
        return SHOWN[name]

    def data(self):
        return json.loads(self.look('json', out='pipe')['out'])

    def in_pane(self):
        return self.look('pane', width=60, env={'PH_PANE': '7'})

    def report_only(self):
        return self.look('report', width=200, err='pipe')

    def drawn(self, shown):
        """The screen at the end: only the agreed colours, no line too wide, no live line left, and the terminal as it was."""
        screen = Screen(*shown['size']).feed(shown['tty'])
        self.assertTrue(any(isinstance(c, tuple) for c in screen.colours), 'no colour')
        self.assertEqual(screen.odd, set())
        self.assertEqual([c for c in screen.colours - {NEON, GROUND, GREY, GREEN, AMBER, RED} if not turning(c)], [])
        self.assertEqual((screen.fg, screen.bg, screen.cursor), (None, None, True))
        self.assertEqual(screen.over, [], 'wider than the terminal')
        self.assertFalse(set(TURN) & set(''.join(screen.lines())), 'the live line is still there')
        for char, colour, _ in (cell for cells in screen.rows for cell in cells.values()):
            self.assertIn(colour, [its for mark, its in MARKS.values() if mark == char] or [colour], char)
        return screen

    def parts(self, screen):
        """The rows of the progress and those of the report."""
        tops = [n for n, line in enumerate(screen.lines()) if '╭' in line]
        self.assertEqual(len(tops), 1, 'one box, drawn once')
        return range(tops[0]), range(tops[0], len(screen.rows))

    def done(self, screen, rows):
        """Place, id, mark and colour of each fault that the progress leaves behind."""
        found = []
        for n in rows:
            if match := re.search(r'(harbour/\S+:\d+).*?\b([0-9a-f]{12})\b', screen.text(n)):
                first = min(col for col, cell in screen.rows[n].items() if cell[0].strip())
                found.append((match[1], match[2], *screen.rows[n][first][:2]))
        return found


class Drawn(Look):
    source = 'own rule'

    def test_look_real_run_says_the_same_as_json(self):
        screen, data = self.drawn(self.look('full')), self.data()
        progress, report = self.parts(screen)
        faults, count, whole = data['faults'], data['summary'], squash('\n'.join(map(screen.text, report)))
        self.assertEqual({f['outcome'] for f in faults}, {'caught', 'missed', 'timeout'})
        facts = [f"caught {count['caught']} of {count['caught'] + count['missed']}", 'past bugs noticed: 1 of 1 with a test, 0 of 1 without']
        for f in [f for outcome in ('missed', 'timeout') for f in faults if f['outcome'] == outcome]:
            facts += [f"{f['file']}:{f['line']}", f['id'], *([f['before'], f['after']] if len(f['before']) < 60 else ['漢字 " - name'])]
        unseen = next(p for p in data['past'] if p['outcome'] == 'missed')
        facts += [unseen['subject'], 'shell works', *(n for n in data['notes'] if not n.startswith('past bugs'))]
        at = 0
        for fact in [*facts, 'no earlier record']:
            self.assertIn(squash(fact), whole[at:], f'missing or out of order: {fact}')
            at = whole.index(squash(fact), at)
        for word, number in ('invalid', count['invalid']), ('timedout', count['timeout']), ('harmless', count['harmless']):
            self.assertRegex(whole, f'{word}{number}|{number}{word}')
        for check in data['checks']:
            self.assertTrue(any(check['name'] in screen.text(n) and re.search(rf"\b{check['caught']}\b", screen.text(n)) for n in report), check)
        # Only the part that differs is bright.
        row = next(n for n in report if 'spare = 8' in screen.text(n))
        start = screen.text(row).index('spare = 8')
        self.assertEqual([screen.rows[row][start + n][1] == GREY for n in (0, 6, 8)], [True, True, False])
        self.assertEqual(self.done(screen, progress), [(f"{f['file']}:{f['line']}", f['id'], *MARKS[f['outcome']]) for f in faults])

    def test_look_neon_is_exact_in_a_pane_and_turns_elsewhere(self):
        pane, plain = self.drawn(self.in_pane()), self.drawn(self.look('full'))
        self.assertEqual(pane.colours - {RED}, {NEON, GROUND, GREY, GREEN, AMBER})
        self.assertEqual({NEON, GROUND} & plain.colours, {GROUND})
        for screen in pane, plain:
            line = {col: cell[1] for col, cell in screen.rows[self.parts(screen)[1][0]].items() if cell[0] in '╭─╮'}
            self.assertGreater(len(line), 20)
            self.assertTrue(all(line.values()), 'a line without colour')
            if screen is pane:
                self.assertEqual(set(line.values()), {NEON})
            else:
                self.assertGreater(len(set(line.values())), 10, 'the colour does not turn')
                self.assertTrue(all(max(abs(a - b) for a, b in zip(line[c], line[c + 56])) <= 3 for c in line if c + 56 in line), 'not 56 cells')

    def test_look_no_line_is_too_wide_and_the_box_is_even(self):
        for shown in self.in_pane(), self.look('full'), self.report_only():
            screen = self.drawn(shown)  # looks for lines that the terminal had to break
            report = self.parts(screen)[1]
            self.assertLessEqual(max(max(screen.rows[n], default=0) + 1 for n in report), min(100, shown['size'][0]))
            box = range(report[0], next(n for n in report if '╰' in screen.text(n)) + 1)
            self.assertEqual({max(screen.rows[n]) for n in box}, {max(screen.rows[box[0]])}, 'the right side of the box is not straight')

    def test_look_live_line_turns_and_goes(self):
        shown = self.look('full')
        done = self.drawn(shown)
        self.assertEqual(sum(bool(re.search(r'\b[0-9a-f]{12}\b', done.text(n))) for n in self.parts(done)[0]), 5, 'each fault leaves one line')
        screen, seen, bar = Screen(*shown['size']), [], False
        for moment, data in shown['reads']:
            live = [n for n, line in enumerate(screen.feed(data).lines()) if set(TURN) & set(line)]
            self.assertLessEqual(len(live), 1, 'more than one live line')
            if live:
                self.assertFalse(any(map(screen.text, range(live[0] + 1, len(screen.rows)))), 'the live line is not at the bottom')
                mark = next(c for c in screen.text(live[0]) if c in TURN)
                bar |= sum(turning(cell[1]) or turning(cell[2]) for cell in screen.rows[live[0]].values()) > 1
                if not seen or seen[-1][1] != mark:
                    seen.append((moment, mark))
        self.assertEqual({mark for _, mark in seen}, set(TURN))
        self.assertTrue(bar, 'the live line has no bar')
        each = (seen[-1][0] - seen[0][0]) / len(seen)
        self.assertTrue(0.1 < each < 1, f'a turn takes {each:.2f} seconds')  # 0.2 on a quiet machine

    def test_look_bars_fill_once_and_settle(self):
        shown = self.report_only()
        self.drawn(shown)
        screen, frames, reads = Screen(*shown['size']), [], shown['reads']
        for (moment, data), (after, _) in zip(reads, [*reads[1:], (reads[-1][0] + 1, b'')]):
            screen.feed(data)
            box = [cells for cells, line in zip(screen.rows, screen.lines()) if '│' in line]
            # One frame can come in several reads. It is whole when nothing follows at once.
            if after - moment > 0.004 and any('╯' in line for line in screen.lines()):
                glow = sum(turning(cell[1]) or turning(cell[2]) for cells in box for cell in cells.values())
                if not frames or frames[-1][1] != glow:
                    frames.append((moment, glow))
        fill = [glow for _, glow in frames]
        self.assertGreater(len(fill), 2, 'nothing moves')
        self.assertEqual(fill, sorted(fill), 'a bar goes back')
        took = frames[-1][0] - frames[0][0]
        self.assertLess(took, 2)  # 0.2 on a quiet machine
        self.assertTrue(all(glow >= (fill[0] + fill[-1]) / 2 for moment, glow in frames if moment - frames[0][0] > took / 2), 'not fast at first')

    def test_look_live_line_goes_after_ctrl_c_and_status_2(self):
        for name, check, stop, reason in (('hang', 'sleep 100', True, 'interrupted'),
                                          ('fail', 'sleep 1; echo harbour closed; exit 1', False, 'harbour closed')):
            with self.subTest(name):
                project, since = self.project({'plan.py': 'SEATS = 4 + 2\n', 'Makefile': f'test:\n\t@{check}\n'}, name), []

                def keys(got):
                    if stop and got:
                        since.append(time.monotonic())
                        return b'\x03' if since[-1] - since[0] > 2 else None
                shown = self.on(project, then=keys)
                self.assertEqual(shown['code'], 2)
                self.assertIn(reason, '\n'.join(self.drawn(shown).lines()))

    def test_look_each_stream_is_judged_by_itself(self):
        report, progress = self.drawn(self.report_only()), self.drawn(self.look('progress', out='file'))
        self.assertFalse(any(map(report.text, self.parts(report)[0])), 'the report starts with its box')
        self.assertNotIn('╭', '\n'.join(progress.lines()))
        self.assertEqual([row[2:] for row in self.done(progress, range(len(progress.rows)))], [MARKS[o] for o in ('caught', 'caught', 'missed', 'missed')])

    def test_look_other_locale_gets_ascii_marks(self):
        shown = self.look('latin', env={'LANG': 'en_US.ISO8859-1', 'LC_ALL': 'en_US.ISO8859-1'})
        text = re.sub(rb'\x1b\[[?\d;:]*[@-~]', b'', shown['tty'])
        self.assertNotEqual(text, shown['tty'], 'no colour')
        self.assertTrue(text.isascii())
        self.assertRegex(text, rb'-{10}')
        screen = Screen(80).feed(shown['tty'])
        self.assertEqual([row[2:] for row in self.done(screen, range(len(screen.rows)))][:4], [('+', GREEN)] * 2 + [('!', AMBER)] * 2)


class Plain(Look):
    source = 'recorded'  # holdout/plain has what the tool said at 78bbabf, before any of it was drawn

    def said(self, shown, stream):
        """The text without what differs from run to run: our folder and the commits, which have today's date in them."""
        text = shown[stream].decode().replace(shown['base'], 'BASE')
        text = text.replace('\r\n', '\n') if stream == 'tty' else text  # the terminal adds the return
        text = re.sub(r'\b[0-9a-f]{40}\b', 'COMMIT', text)
        return re.sub(r'(?m)^((?:past fix \d+ of \d+ \w+|not noticed) )[0-9a-f]{10}\b', r'\1COMMIT', text)

    def test_look_plain_output_is_byte_for_byte_as_before(self):
        pipes = self.look('pipes', out='pipe', err='pipe')
        self.data()
        for shown, stream, *names in (
                (pipes, 'out', 'quick.out'), (pipes, 'err', 'quick.err'), (SHOWN['json'], 'out', 'full.json'), (SHOWN['json'], 'tty', 'full.err'),
                (self.report_only(), 'err', 'quick.err'), (self.look('progress', out='file'), 'out', 'quick.out'),
                (self.look('no colour', env={'NO_COLOR': '1', 'PH_PANE': '7'}), 'tty', 'quick.err', 'quick.out'),
                (self.look('dumb', env={'TERM': 'dumb'}), 'tty', 'quick.err', 'quick.out')):
            with self.subTest(names=names, stream=stream):
                self.assertEqual(self.said(shown, stream), ''.join((Path(__file__).parent / 'plain' / name).read_text() for name in names))

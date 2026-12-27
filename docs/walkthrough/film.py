"""Films of the real program: python3 docs/walkthrough/film.py [NAME ...]

Each film is a short story of commands. Every command runs in a real pseudo-terminal in the top folder of the clone,
and what the terminal shows is kept, screen after screen, in one animated SVG without JavaScript. The line with the
dollar sign is written by this script, and all below it by the program. Waits are cut short, nothing else is changed:
a wait of ten seconds for your checks is a fraction of a second here. When a report is longer than the window,
the film goes back up to its top, page by page, after its command has ended."""
import html, os, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render

ROOT = os.path.realpath(os.path.dirname(os.path.abspath(__file__)) + '/../..')
COLUMNS, ROWS = 100, 30
PLANT = 'python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl'
TEST = """cat >> tmp/demo/shop/test_shop.py <<'END'


class Edge(unittest.TestCase):
    def test_exactly_50_00_ships_for_free(self):
        self.assertEqual(shop.shipping(5000), 0)
END"""
FILMS = {
    'film': [('make a small shop with five tests', 'sh docs/walkthrough/demo.sh'),
             ('plant eight faults, one by one, and run the tests of the shop on each', PLANT + ' --past 0 --count 8')],
    'film-past': [('a shop that has fixed two bugs', 'sh docs/walkthrough/demo.sh'),
                  ('undo each fix: do the tests of today notice?', PLANT + ' --count 0 --past 5'),
                  ('write the test that nobody wrote', TEST),
                  ('and ask again', PLANT + ' --count 0 --past 5')],
}


def film(name, story):
    screen, rows, shots = render.Screen(COLUMNS), {}, []

    def shot(label, seconds, top=None):
        top = max(0, len(screen.rows) - ROWS) if top is None else top
        ids = [rows.setdefault(tuple(sorted(row.items())), len(rows)) for row in screen.rows[top:top + ROWS]]
        if shots and shots[-1][0] == ids:
            shots[-1][2] = max(shots[-1][2], seconds)
        else:
            shots.append([ids, label, seconds])

    for label, command in story:
        start, last = len(screen.rows) - 1, [0.0]
        screen.feed('\x1b[1m$ \x1b[0m' + command.replace('\n', '\r\n') + '\r\n')
        shot(label, 1.6)

        def each():
            # A screen every 0.4 seconds, shown for half of that, so that the file stays small and the waits short.
            if time.time() - last[0] > 0.4:
                last[0] = time.time()
                shot(label, 0.2)
        render.run(command, COLUMNS, 50, False, None, ROOT, screen, each)
        shot(label, 3)
        # A long report: back up to its top, where the result is, and stay there.
        tops = list(range(start, len(screen.rows) - ROWS, ROWS - 6))
        for top in reversed(tops):
            shot(label, 5 if top == start else 3, top)
    total, at = sum(seconds for _, _, seconds in shots), 0
    wide, high = COLUMNS * render.WIDE + 2 * render.EDGE, ROWS * render.HIGH + 2 * render.EDGE + 30
    out = render.frame(wide, high, ' / '.join(label for label, _ in story))
    out.append('<defs>%s</defs>' % ''.join(f'<g id="r{n}">{"".join(render.draw(dict(row), 0))}</g>' for row, n in rows.items()))
    for n, (ids, label, seconds) in enumerate(shots):
        a, b, last = at / total, (at + seconds) / total, n == len(shots) - 1
        at += seconds
        values, times = ('visible;hidden', f'0;{b:.4f}') if n == 0 else ('hidden;visible', f'0;{a:.4f}') if last \
            else ('hidden;visible;hidden', f'0;{a:.4f};{b:.4f}')
        # Where nothing moves, the last screen stays.
        out.append(f'<g visibility="{"visible" if last else "hidden"}"><animate attributeName="visibility" values="{values}" '
                   f'keyTimes="{times}" dur="{total:.2f}s" calcMode="discrete" repeatCount="indefinite"/>'
                   + ''.join(f'<use href="#r{i}" y="{render.EDGE + y * render.HIGH}"/>' for y, i in enumerate(ids) if i != rows.get(()))
                   + f'<text x="{wide - render.EDGE}" y="{high - 18}" fill="#ff5fd2" text-anchor="end">{html.escape(label)}</text></g>')
    with open(f'{ROOT}/docs/{name}.svg', 'w') as f:
        f.write('\n'.join(out + ['</svg>\n']))
    print(f'docs/{name}.svg: {len(shots)} screens, {total:.0f} seconds')


os.chdir(ROOT)
for name in sys.argv[1:] or FILMS:
    film(name, FILMS[name])

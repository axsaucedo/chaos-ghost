"""Runs a command in a real pseudo-terminal and writes what the terminal shows as an SVG.

python3 docs/walkthrough/render.py OUT.svg [--columns N] [--lines N] [--pane] [--until TEXT] [--from TEXT] [--to TEXT] [--hide FOLDER] COMMAND

--until takes the picture at the first moment the text is on the screen, --from and --to keep only the rows between
the first ones that have these texts, --pane says to the program that it runs in a pane of ph, --hide writes a dot where the output names FOLDER, so that
a picture does not depend on where the clone lies. Nothing else is changed."""
import argparse, fcntl, html, os, pty, re, select, struct, subprocess, termios, unicodedata

WIDE, HIGH, EDGE = 9, 20, 16  # one cell and the margin, in pixels
TEXT, BEHIND = (232, 226, 242), (16, 9, 26)
BLOCKS = dict(zip('█▉▊▋▌▍▎▏', range(8, 0, -1)))
LINES = {'─': 'M0 10H9', '│': 'M4.5 0V20', '╭': 'M9 10Q4.5 10 4.5 20', '╮': 'M0 10Q4.5 10 4.5 20',
         '╰': 'M4.5 0Q4.5 10 9 10', '╯': 'M4.5 0Q4.5 10 0 10'}


class Screen:
    def __init__(self, columns):
        self.columns, self.rows, self.x, self.y, self.style, self.rest = columns, [{}], 0, 0, (None, None, False), ''

    def feed(self, data):
        data = self.rest + data
        cut = re.search(r'\x1b(\[[0-9;?]*)?$', data)  # an escape that has only half arrived
        self.rest, data = (cut[0], data[:cut.start()]) if cut else ('', data)
        for numbers, kind, letter in re.findall(r'\x1b\[([0-9;?]*)([A-Za-z])|([^\x1b])', data, re.S):
            if kind == 'm':
                self.colour([int(number or 0) for number in numbers.split(';')])
            elif kind == 'K':
                self.rows[self.y] = {x: cell for x, cell in self.rows[self.y].items() if x < self.x}
            elif kind == 'A':
                self.y -= int(numbers or 1)
            elif letter == '\n':
                self.down()
            elif letter == '\r':
                self.x = 0
            elif letter == '\t':
                self.x += 8 - self.x % 8
            elif letter and letter >= ' ':
                wide = 2 if unicodedata.east_asian_width(letter) in 'WF' else 1
                if self.x + wide > self.columns:
                    self.x = 0
                    self.down()
                self.rows[self.y][self.x] = letter, *self.style
                self.x += wide

    def down(self):
        self.y += 1
        if self.y == len(self.rows):
            self.rows.append({})

    def colour(self, codes):
        colour, ground, bold = self.style
        while codes:
            code, *codes = codes
            if code == 0:
                colour, ground, bold = None, None, False
            elif code == 1:
                bold = True
            elif code in (38, 48) and codes[:1] == [2]:
                rgb, codes = tuple(codes[1:4]), codes[4:]
                colour, ground = (rgb, ground) if code == 38 else (colour, rgb)
        self.style = colour, ground, bold

    def lines(self):
        return [''.join(row[x][0] if x in row else ' ' for x in range(max(row, default=-1) + 1)) for row in self.rows]


def run(command, columns, lines, pane, until, hide, screen=None, each=None):
    main, side = pty.openpty()
    fcntl.ioctl(side, termios.TIOCSWINSZ, struct.pack('HHHH', lines, columns, 0, 0))
    env = os.environ | {'TERM': 'xterm-256color', 'LC_ALL': 'en_US.UTF-8', 'NO_COLOR': '', 'PH_PANE': 'x' if pane else ''}
    # Not in a session of its own: macOS takes the terminal away when the leader of a session ends.
    process = subprocess.Popen(['/bin/sh', '-c', command], stdin=side, stdout=side, stderr=side, env=env)
    screen, data, taken = screen or Screen(columns), b'', None
    while True:
        ended = process.poll() is not None
        if select.select([main], [], [], 0.05)[0]:
            data += os.read(main, 4096)
            text = data.decode('utf-8', 'ignore')
            data = data[len(text.encode()):]
            text = text.replace(hide, '.') if hide else text
            # Letter by letter would be exact and slow. A frame of the program is one piece here.
            screen.feed(text)
            if each:
                each()
            if until and not taken and until in '\n'.join(screen.lines()):
                taken = [dict(row) for row in screen.rows]
        elif ended:
            break
    if until and not taken:
        raise SystemExit(f'{until!r} was never on the screen')
    screen.rows = taken or screen.rows
    return screen


def name(rgb):
    return '#%02x%02x%02x' % rgb


def draw(row, top):
    """One row of the screen as pieces of SVG, with its upper edge at top."""
    out, runs = [], []
    for x in sorted(row):
        letter, colour, ground, bold = row[x]
        place, colour = EDGE + x * WIDE, name(colour or TEXT)
        if ground:
            out.append(f'<rect x="{place}" y="{top}" width="{WIDE + .4}" height="{HIGH}" fill="{name(ground)}"/>')
        if letter in BLOCKS:
            out.append(f'<rect x="{place}" y="{top}" width="{WIDE * BLOCKS[letter] / 8 + .2:.2f}" height="{HIGH}" fill="{colour}"/>')
        elif letter in LINES:
            out.append(f'<path transform="translate({place} {top})" d="{LINES[letter]}" stroke="{colour}" stroke-width="1.6" fill="none"/>')
        elif letter != ' ':
            # Letters side by side in one style are one piece of text. Others can have another width in the font.
            if runs and letter.isascii() and runs[-1][1:] == [x, colour, bold, True]:
                runs[-1][0] += letter
                runs[-1][1] += 1
            else:
                runs.append([letter, x + 1, colour, bold, letter.isascii()])
    for text, end, colour, bold, _ in runs:
        out.append(f'<text x="{EDGE + (end - len(text)) * WIDE}" y="{top + 15}" fill="{colour}" textLength="{len(text) * WIDE}"'
                   + ' font-weight="bold"' * bold + f'>{html.escape(text)}</text>')
    return out


def frame(wide, high, title):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide} {high}" width="{wide}" height="{high}" '
            'font-family="Menlo, Consolas, monospace" font-size="14.9">', f'<title>{html.escape(title)}</title>',
            f'<rect width="{wide}" height="{high}" rx="10" fill="{name(BEHIND)}"/>']


def svg(rows, columns, title):
    out = frame(columns * WIDE + 2 * EDGE, len(rows) * HIGH + 2 * EDGE, title)
    for y, row in enumerate(rows):
        out += draw(row, EDGE + y * HIGH)
    return '\n'.join(out + ['</svg>\n'])


def main():
    parser = argparse.ArgumentParser(usage=__doc__)
    parser.add_argument('out')
    parser.add_argument('--columns', type=int, default=100)
    parser.add_argument('--lines', type=int, default=50)
    parser.add_argument('--pane', action='store_true')
    parser.add_argument('--until')
    parser.add_argument('--from', dest='first')
    parser.add_argument('--to')
    parser.add_argument('--hide')
    parser.add_argument('command')
    args = parser.parse_args()
    screen = run(args.command, args.columns, args.lines, args.pane, args.until, args.hide)
    lines = screen.lines()
    start = next(y for y, line in enumerate(lines) if not args.first or args.first in line)
    end = next((y for y, line in enumerate(lines) if args.to and y > start and args.to in line), len(lines))
    rows = screen.rows[start:end]
    while rows and not rows[-1]:
        rows.pop()
    with open(args.out, 'w') as f:
        f.write(svg(rows, args.columns, args.command))
    print('\n'.join(lines))


if __name__ == '__main__':
    main()

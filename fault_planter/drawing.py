"""What a terminal shows: the live progress and the report, in phactory's purple neon. ADR-003 says how it looks."""
import contextlib, itertools, json, os, re, signal, sys, termios, threading, time, unicodedata

from . import budget, reporting

# A style is a row of SGR codes. In a pane of ph the shader finds exactly this glow and this ground, and lights them.
GLOW, GROUND, BOLD = ';38;2;184;44;255', ';48;2;55;13;77', ';1'
GREEN, AMBER, RED, GREY = ';38;2;41;201;121', ';38;2;251;183;41', ';38;2;255;85;85', ';38;2;138;130;158'
TURN, SPAN = ((168, 112, 255), (0, 176, 255), (255, 94, 135)), 56
MOVE, WIDEST = 0.2, 100

PANE = bool(os.environ.get('PH_PANE'))
LOCALE = next(filter(None, map(os.environ.get, ('LC_ALL', 'LC_CTYPE', 'LANG'))), '')
UTF8 = bool(re.search('utf-?8', LOCALE, re.I))
SPIN = '◐◓◑◒' if UTF8 else '*/-\\'
CAUGHT, MISSED, BAD, HARMLESS, INVALID, FLAKY = '●▲✕○·?' if UTF8 else '+!xo.?'
ACROSS, DOWN, FILLED, EMPTY = '─│█ ' if UTF8 else '-|#.'
CORNERS, DOTS = ('╭╮╰╯', '…') if UTF8 else ('++++', '...')
STATES = {'caught': (CAUGHT, GREEN), 'missed': (MISSED, AMBER), 'not noticed': (MISSED, AMBER), 'flaky': (FLAKY, AMBER),
          'timeout': (BAD, RED), 'timed out': (BAD, RED), 'past fix timed out': (BAD, RED), 'failing': (BAD, RED),
          'harmless': (HARMLESS, GREY), 'invalid': (INVALID, GREY), 'skipped': (INVALID, GREY)}
ESCAPE = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]|\x1b[\]PX^_][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[ -/]*[0-~]?')

LIVE = {}  # what the live line shows, empty while there is none


def shows(stream):
    # An error in the options comes before they are read, so this looks for the word itself.
    plain = '--json' in sys.argv or os.environ.get('NO_COLOR') or os.environ.get('TERM') == 'dumb'
    return not plain and stream.isatty()


def size(stream):
    columns, lines = os.get_terminal_size(stream.fileno())
    return min(columns or 80, WIDEST), lines or 24


def write(stream, text):
    with contextlib.suppress(OSError):  # the terminal is gone
        stream.write(text)
        stream.flush()


def clean(text):
    """Text from outside without its escapes and control characters, and only with letters that the locale has."""
    text = ''.join(' ' if unicodedata.category(letter) in ('Cc', 'Zl', 'Zp') else letter for letter in ESCAPE.sub('', text))
    # Without a locale Python writes UTF-8 all the same, and the terminal may not know it.
    letters = 'utf-8' if UTF8 else 'ascii' if sys.stdout.encoding == 'utf-8' else sys.stdout.encoding
    return text.encode(letters, 'replace').decode(letters)


def say(text, stream):
    """The plain text. A pipe gets it as it is, and a terminal gets it clean, since it would obey an escape from outside."""
    if stream.isatty():
        text = '\n'.join(map(clean, text.split('\n')))
    print(text, file=stream, flush=True)


def cells(text):
    # The selector asks for the wide picture of the letter before it.
    return sum(2 if unicodedata.east_asian_width(letter) in 'WF' else letter == '\N{VARIATION SELECTOR-16}'
               if unicodedata.category(letter) in ('Mn', 'Me', 'Cf') else 1 for letter in text)


def width(line):
    return sum(cells(text) for text, _ in line)


def turned(place):
    """The colour of the neon at one cell, where no shader lights it."""
    step, part = divmod(place % SPAN * 3 / SPAN, 1)
    ends = TURN[int(step)], TURN[(int(step) + 1) % 3]
    return ';38;2;' + ';'.join(str(round(a + (b - a) * part)) for a, b in zip(*ends))


def paint(line, row=0):
    """A line is a list of pairs of text and style."""
    out, x, last = [], 0, ''
    for text, style in line:
        for letter in text:
            code = style if PANE else style.replace(GLOW, turned(x + row))
            if code != last:
                out.append(f'\x1b[0{code}m')
            out.append(letter)
            last = code
            x += cells(letter)
    return ''.join(out) + '\x1b[0m' * bool(last)


def painted(lines):
    return ''.join(paint(line, row) + '\n' for row, line in enumerate(lines))


def cut(text, room, left=False):
    """The text, or the part of it that fits: its start, or its end when the left goes."""
    if cells(text) <= room:
        return text
    letters = text[::-1] if left else text
    fits = ''.join(letter for letter, used in zip(letters, itertools.accumulate(map(cells, letters)))
                   if used <= room - len(DOTS))
    return DOTS + fits[::-1] if left else fits + DOTS


def wrap(line, room, indent=2):
    """The line in as many as it needs, all but the first set in."""
    letters, lines = [(letter, style) for text, style in line for letter in text], []
    while letters or not lines:
        end = sum(used <= room for used in itertools.accumulate(cells(letter) for letter, _ in letters))
        stop = after = max(end, 1)
        if end < len(letters):
            spaces = [i for i in range(1, end + 1) if letters[i][0] == ' ']
            stop, after = (spaces[-1], spaces[-1] + 1) if spaces else (stop, after)
        lines.append([(' ' * indent * bool(lines), '')] + letters[:stop])
        room -= indent * (len(lines) == 1)
        letters = letters[after:]
    return lines


def bar(part, room):
    """Only what is whole looks full."""
    full, eighths = divmod(int(min(max(part, 0), 1) * room * 8), 8)
    end = ' ▏▎▍▌▋▊▉'[eighths] if eighths and UTF8 else ''
    return [(FILLED * full + end, GLOW + GROUND), (EMPTY * (room - full - len(end)), GREY + GROUND)]


def begin(clock):
    if shows(sys.stderr):
        LIVE.update(clock=clock, now='', count={}, past=False, lock=threading.RLock(), over=threading.Event())
        write(sys.stderr, '\x1b[?25l')
        threading.Thread(target=turn, args=(LIVE['lock'], LIVE['over']), daemon=True).start()


def turn(lock, over):
    while not over.wait(0.2):
        with lock:
            if not over.is_set():
                write(sys.stderr, live_line())


def end():
    if LIVE:
        LIVE['over'].set()
        with LIVE['lock']:
            write(sys.stderr, '\r\x1b[0m\x1b[K\x1b[?25h')
            LIVE.clear()


def live_line():
    # The last column stays free and the cursor goes back to the first, so that a typed ^C cannot start a new line.
    columns, clock = size(sys.stderr)[0] - 1, LIVE['clock']
    used = max(clock['seconds'] - budget.left(clock), 0)
    count = [pair for word, (mark, colour) in STATES.items() if word in LIVE['count']
             for pair in ((f'  {mark} ', colour), (str(LIVE['count'][word]), BOLD))]
    spent = [(f"  {int(used) // 60}:{int(used) % 60:02} of {budget.spell(clock['seconds'])}", GREY)]
    right = [('  ', '')] + bar(used / clock['seconds'], min(20, columns // 5))
    for more in spent, count:
        right += more if width(right + more) < columns * 2 // 3 else []
    room = columns - 2 - width(right)
    text = cut(clean(LIVE['now']), room)
    line = [(SPIN[int(time.monotonic() * 5) % 4] + ' ', GLOW + BOLD), (text + ' ' * (room - cells(text)), ''), *right]
    return '\r' + paint(line) + '\x1b[K\r'


def now(text, said=True):
    """What runs now. The plain progress leaves out what is not said."""
    if LIVE:
        with LIVE['lock']:
            LIVE['now'] = text
            write(sys.stderr, live_line())
    elif said:
        say(text, sys.stderr)


def stay(lines, plain):
    """Lines that stay, above the live one if there is one, or the plain text."""
    if not shows(sys.stderr):
        say(plain, sys.stderr)
    elif LIVE:
        with LIVE['lock']:
            write(sys.stderr, '\r\x1b[K' + painted(lines) + live_line())
    else:
        write(sys.stderr, painted(lines))


def warn(text):
    stay(wrap([(text, BOLD)], size(sys.stderr)[0], 0) if shows(sys.stderr) else [], text)


def error(text):
    lines = []
    if shows(sys.stderr):
        first, *rest = map(clean, text.split('\n'))
        for line in [(BAD + ' ', RED + BOLD), (first, '')], *([(line, '')] for line in rest):
            lines += wrap(line, size(sys.stderr)[0])
    stay(lines, text)


def done(item, plain):
    """One planted fault or one past fix has its outcome."""
    outcome, past = item['outcome'], 'commit' in item
    mark, colour = STATES[outcome]
    line = [(f'{mark} {outcome:8} ', colour)]
    if LIVE:
        columns = size(sys.stderr)[0]
        if past:
            line += [(item['commit'][:10] + ' ', GREY), (cut(clean(item['subject']), columns - 22), '')]
        else:
            place = cut(clean(f"{item['file']}:{item['line']}"), columns - 24, left=True)
            line += [(place, ''), (' ' + item['id'], GREY)]
        with LIVE['lock']:
            # It counts what the headline counts, so past fixes have a count of their own.
            count = LIVE['count'] if past == LIVE['past'] else {}
            LIVE.update(past=past, count=count | {outcome: count.get(outcome, 0) + 1})
    stay([line], plain)


def source(sign, line, others, room):
    """One side of a change in grey, with what differs from the most similar other side in bold, and cut around that
    part where it is too long."""
    def words(text):
        return re.findall(r'\w+|\s+|[^\w\s]+', text)

    def same(one, other):
        start = len(os.path.commonprefix([one, other]))
        return start, len(os.path.commonprefix([one[start:][::-1], other[start:][::-1]]))

    mine = words(line)
    start, stop = max((same(mine, words(other)) for other in others), key=sum, default=(0, 0))
    start, stop = len(''.join(mine[:start])), len(''.join(mine[:len(mine) - stop]))
    low, high, used, whole = start, start, 0, cells(line) <= room
    while low > 0 or high < len(line):
        right = high < len(line) and (high < stop or low == 0 or high - stop <= start - low)
        used += cells(line[high] if right else line[low - 1])
        if not whole and used > room - 2 * len(DOTS):
            break
        low, high = (low, high + 1) if right else (low - 1, high)
    return [(sign + DOTS * (low > 0) + line[low:start], GREY), (line[start:min(stop, high)], BOLD),
            (line[stop:high] + DOTS * (high < len(line)), GREY)]


def diff_lines(diff, room):
    lines = [clean(line) for line in diff.strip().split('\n')]
    shown, inside = [], False
    for number, line in enumerate(lines[:40]):
        inside = line.startswith('@@') or inside and not line.startswith('diff --git ')
        if inside and line[:1] in ('+', '-'):
            # The other side of the change stands in the same run of changed lines.
            above = itertools.takewhile(lambda other: other[:1] in ('+', '-'), lines[:number][::-1])
            below = itertools.takewhile(lambda other: other[:1] in ('+', '-'), lines[number:])
            others = [other[1:] for other in (*above, *below) if other[0] != line[0]]
            shown.append(source(line[0], line[1:], others, room - 1))
        else:
            shown.append([(cut(line, room), GREY)])
    return shown + ([[(f'... {len(lines) - 40} more lines, --json has all', GREY)]] if len(lines) > 40 else [])


def box(name, part, result, columns, fill):
    """The headline, with its bars filled to a part of their value."""
    def split(pattern, text, style, other):
        return [(piece, style if number % 2 else other) for number, piece in enumerate(re.split(pattern, text))]

    def share(items, room):
        good, bad = (sum(item['outcome'] == word for item in items) for word in ('caught', 'missed'))
        return bar(fill * good / (good + bad) if good else 0, room)

    room, past = columns - 4, result['past']
    beside = past and room >= 96
    left, right = (room - 57, 55) if beside else (room, room)
    caught, others, *rest = part['counts']
    timeout = RED if result['summary']['timeout'] else GREY
    rows = wrap(split(r'(\d+ of \d+)', caught, GLOW + BOLD, ''), left) + [share(result['faults'], left)]
    rows += wrap(split(r'(timed out \d+)', others, timeout, GREY), left)
    rows += [line for text in rest for line in wrap([(text, GREY)], left)]
    second, said = [], part['past']
    if past:
        second, said = wrap(split(r'(\d+ of \d+)', said[0], GLOW + BOLD, ''), right) + [share(past, right)], said[1:]
    second += [line for text in said for line in wrap([(text.strip(), GREY)], right)]
    if beside:
        rows = [one + [(' ' * (left + 2 - width(one)), '')] + other
                for one, other in itertools.zip_longest(rows, second, fillvalue=[])]
    else:
        rows += second
    name = cut(name, room - 3)
    top = [(CORNERS[0] + ACROSS, GLOW), (f' {name} ', GLOW + GROUND + BOLD),
           (ACROSS * (columns - 5 - cells(name)) + CORNERS[1], GLOW)]
    bottom = [(CORNERS[2] + ACROSS * (columns - 2) + CORNERS[3], GLOW)]
    return painted([top, *([(DOWN + ' ', GLOW), *row, (' ' * (room + 1 - width(row)), ''), (DOWN, GLOW)] for row in rows), bottom])


def below(part, change, columns):
    """All that stands under the box."""
    blocks = []
    for title, item in part['faults'] + part['fixes']:
        mark, colour = STATES[title]
        head = [(f'{mark} {title} ', colour + BOLD)]
        if 'commit' in item:
            head += [(item['commit'][:10] + ' ', GREY), (clean(item['subject']), BOLD)]
            body = diff_lines(item['diff'], columns - 2)
        else:
            head += [(clean(f"{item['file']}:{item['line']}"), BOLD), (' ' + item['id'], GREY)]
            before, after = clean(item['before']), clean(item['after'])
            body = [source('- ', before, [after], columns - 4), source('+ ', after, [before], columns - 4)]
        blocks.append(wrap(head, columns) + [[('  ', '')] + line for line in body])
    most = max((n or 0 for name in ('commands', 'checks') for n, _ in part[name]), default=0) or 1
    for name in 'commands', 'checks', 'notes':
        lines = []
        for n, text in part[name]:
            start = [('  ', '')] + ([] if n is None else bar(n / most, 10) + [(' ', '')])
            for line in wrap([(clean(text), '' if n else GREY)], columns - width(start)):
                lines.append(start + line)
                # The ground goes on beside a wrapped name, so that the bars stay one column.
                start = [('  ', '')] + ([] if n is None else [(' ' * 10, GROUND), (' ', '')])
        blocks += [[[(name + ':', BOLD)]] + lines] if lines else []
    blocks.append(wrap([(clean(change), '')], columns))
    return ''.join('\n' + painted(block) for block in blocks)


@contextlib.contextmanager
def undisturbed():
    """Ctrl-C makes a terminal drop what it has not shown yet and add a ^C, both in the middle of an escape."""
    try:
        mine = os.tcgetpgrp(1) == os.getpgrp()  # in the background this would stop the program
        before = termios.tcgetattr(1) if mine else None
    except (OSError, termios.error):
        before = None
    try:
        if before:
            termios.tcsetattr(1, termios.TCSANOW, [*before[:3], before[3] & ~termios.ECHO | termios.NOFLSH, *before[4:]])
        yield
    finally:
        if before:
            termios.tcsetattr(1, termios.TCSANOW, before)


def report(name, result, commands, change):
    columns, lines = size(sys.stdout)
    part, name = reporting.parts(result, commands), clean(name)
    unsteady = [line for state, text in part['unsteady'] for line in
                wrap([(STATES[state][0] + ' ', STATES[state][1] + BOLD), (clean(text), '')], columns)]
    # The progress stands above it.
    write(sys.stdout, '\n' * shows(sys.stderr) + painted(unsteady) + '\n' * bool(unsteady))
    rows, pressed = box(name, part, result, columns, 1).count('\n'), []
    if rows < lines:
        before = signal.signal(signal.SIGINT, lambda *_: pressed.append(True))
        try:
            with undisturbed():
                write(sys.stdout, '\x1b[?25l' + box(name, part, result, columns, 0))
                start, gone = time.monotonic(), 0
                while gone < 1:
                    time.sleep(0.016)
                    gone = 1 if pressed else min((time.monotonic() - start) / MOVE, 1)
                    write(sys.stdout, f'\r\x1b[K\x1b[{rows}A' + box(name, part, result, columns, 1 - (1 - gone) ** 4))
        finally:
            write(sys.stdout, '\x1b[?25h')
            signal.signal(signal.SIGINT, before)
    else:
        write(sys.stdout, box(name, part, result, columns, 1))
    write(sys.stdout, below(part, change, columns))


def look():
    """Draws a recorded real run, the progress and the report, in a few seconds and without running anything."""
    with open(os.path.dirname(os.path.abspath(__file__)) + '/look.json') as f:
        run = json.load(f)
    result, clock = run['result'], budget.start(run['budget'])
    items = result['past'] + result['faults']
    begin(clock)
    for number, item in enumerate(items, 1):
        what = item.get('subject') or f"{item['file']}:{item['line']} {item['id']}"
        now(f'{number} of {len(items)} {what.removesuffix(item.get("id", ""))}', said=False)
        time.sleep(4 / len(items))
        clock['end'] -= run['took'] / len(items)
        done(item, f"{item['outcome']} {what}")
    end()
    if shows(sys.stdout):
        report(run['name'], result, run['commands'], run['change'])
    else:
        say(reporting.as_text(result, run['commands']) + '\n\n' + run['change'], sys.stdout)


if __name__ == '__main__':
    try:
        look()
    except KeyboardInterrupt:
        sys.exit(2)
    finally:
        end()

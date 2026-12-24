"""Where a small fault can go: text rules on single lines, one table row per language."""
import collections, hashlib, itertools, os, random, re

# A comment is blanked. What is skipped, and any text over several lines, is marked, so no fault goes there.
C_TEXT = r'(?P<comment>//[^\n]*|/\*.*?\*/)|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`[^`]*`'
PYTHON_TEXT = (r'(?P<comment>#[^\n]*)|(?P<skip>[rRuUbBfF]{0,2}(?:"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\')'
               r'|(?:\A|(?<=:)[ \t]*\n)[ \t]*(?:"[^"\n]*"|\'[^\'\n]*\')[ \t]*$)'
               r'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')
# In Rust a single quote also starts a lifetime, and the tests stand at the end of the source file.
RUST_TEXT = (r'(?P<skip>\#\[cfg\(test\)\].*)|(?P<comment>//[^\n]*|/\*.*?\*/)|"(?:\\.|[^"\\])*"'
             r"|'(?:\\.[^'\n]*|[^'\\\n])'")
GO_TEXT = r'(?P<skip>^import\s*(?:\([^)]*\)|[^\n]*))|' + C_TEXT
PYTHON_BUILD = 'python3 -c "import sys; [compile(open(f, \'rb\').read(), f, \'exec\') for f in sys.argv[1:]]" {files}'

# endings, texts and comments, what a removed statement becomes, statements to leave alone, statement end, build command
LANGUAGES = {
    'Python': ('.py', PYTHON_TEXT, 'pass', r'(?:def|class|if|elif|else|for|while|try|except|finally|with|import|from|'
               r'pass|async)\b|@', '', PYTHON_BUILD),
    'Go': ('.go', GO_TEXT, '', r'(?:func|type|package|var|const|if|for|switch|select|case|default|else|go|defer)\b|'
           r'[\w, ]+:=', '', "go test -run '^$' ./..."),
    'Rust': ('.rs', RUST_TEXT, '', r'(?:use|mod|pub|fn|struct|enum|impl|extern|let|const|static|type)\b|#', ';',
             'cargo test --no-run'),
    'JavaScript': ('.js .mjs .cjs .jsx .ts .tsx .mts .cts', C_TEXT, '', r'(?:function|class|if|else|for|while|do|switch|'
                   r'case|default|try|catch|finally|import|export|const|let|var|type|interface)\b|@|["\']use strict', '', None),
    # Two words in a row are a declaration. A removed return leaves a value that differs from run to run.
    'C': ('.c .h', C_TEXT, '', r'return\b|#|[A-Za-z_]\w*[\s*]+[A-Za-z_]', ';', 'make all'),
}
BY_ENDING = {ending: name for name, row in LANGUAGES.items() for ending in row[0].split()}
OPERATORS = [(re.compile(old), new) for old, new in (
    (r'(?<![=!<>])==', '!='), (r'!=', '=='), (r'(?<!<)<=', '<'), (r'(?<!>)>=', '>'), (r' < ', ' <= '), (r' > ', ' >= '),
    (r' \+ ', ' - '), (r' - ', ' + '), (r' \* ', ' / '), (r' / ', ' * '), (r'&&', '||'), (r'\|\|', '&&'),
    (r'\band\b', 'or'), (r'\bor\b', 'and'),
    (r'\bTrue\b', 'False'), (r'\bFalse\b', 'True'), (r'\btrue\b', 'false'), (r'\bfalse\b', 'true'))]
NUMBER = re.compile(r'(?<![\w.])\d+(?![\w.])')
TEST = {'test', 'tests', 'testing', 'testdata', 'spec', 'specs', 'fixture', 'fixtures', 'snapshot', 'snapshots', 'conftest'}
NOT_SOURCE = {'docs', 'example', 'examples', 'benchmark', 'benchmarks', 'bench', 'perf', 'vendor'}


def hidden(path):
    return any(folder.startswith('.') for folder in path.split('/')[:-1])


def is_test(path):
    return bool(TEST & set(re.split(r'[/._-]', path.lower()))) and not hidden(path)


def is_source(path):
    return not (is_test(path) or hidden(path) or path.endswith('.min.js') or NOT_SOURCE & set(path.split('/')[:-1]))


def language(path):
    return BY_ENDING.get(os.path.splitext(path)[1])


def code_only(text, pattern):
    """The same text with comments blanked and skipped parts marked with NUL. Every place keeps its position."""
    def cover(found):
        if found.lastgroup == 'comment':
            return re.sub(r'[^\n]', ' ', found[0])
        if found.lastgroup == 'skip' or '\n' in found[0]:
            return re.sub(r'[^\n]', '\0', found[0])
        return found[0]
    return re.sub(pattern, cover, text, flags=re.S | re.M)


def in_file(path, text):
    """Every fault that fits in one file, in the order of the lines."""
    _, pattern, removed, keep, end, _ = LANGUAGES[language(path)]
    lines, seen = text.split('\n'), collections.Counter()
    for number, (line, code) in enumerate(zip(lines, code_only(text, pattern).split('\n')), 1):
        changes = [(m.start(), m.end(), new) for old, new in OPERATORS for m in old.finditer(code)]
        changes += [(m.start(), m.end(), str(int(m[0]) + 1)) for m in NUMBER.finditer(code)]
        statement = code.strip()
        if (re.search(r'\w', statement) and '\0' not in statement and not re.match(keep, statement)
                and all(statement.count(a) == statement.count(b) for a, b in ('()', '[]', '{}'))
                and statement.endswith(end) and not statement.endswith((',', ':', '{', '}', '\\', '=', '&&', '||'))):
            changes.append((len(line) - len(line.lstrip()), len(line.rstrip()), removed))
        for start, stop, new in sorted(changes):
            whole = line[:start] + new + line[stop:]
            before, after = line.strip(), whole.strip()
            # The id leaves out the line number, so that it survives edits elsewhere. Equal lines are counted.
            key = '\0'.join((path, before, after))
            seen[key] += 1
            yield {'id': hashlib.sha256(f'{key}\0{seen[key]}'.encode()).hexdigest()[:12], 'file': path, 'line': number,
                   'before': before, 'after': after,
                   'content': '\n'.join(lines[:number - 1] + [whole] + lines[number:]).encode()}


def find(clean):
    """The faults of each source file, and notes on the files that get none."""
    by_file, others, unreadable = {}, collections.Counter(), []
    for path in sorted(filter(is_source, clean)):
        if not language(path):
            others[os.path.splitext(path)[1] or 'no ending'] += 1
            continue
        try:
            places = list(in_file(path, clean[path][0].decode()))
        except UnicodeDecodeError:
            unreadable.append(path)
            continue
        if places:
            by_file[path] = places
    notes = []
    if others:
        notes.append('files of other kinds, not planted: ' + ', '.join(f'{n} {e}' for e, n in sorted(others.items())))
    if unreadable:
        notes.append('files that are not UTF-8, not planted: ' + ', '.join(unreadable))
    return by_file, notes


def in_rounds(by_file, seed):
    """One fault per file and round, so that a longer run only adds to a shorter one."""
    dice = random.Random(seed)
    files = [dice.sample(places, len(places)) for places in by_file.values()]
    dice.shuffle(files)
    return [fault for turn in itertools.zip_longest(*files) for fault in turn if fault]

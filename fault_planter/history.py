"""What git knows: past fixes that can be undone, and the lines that a branch changes."""
import ast, os, re, time, warnings

from . import faults
from .running import Stop, git

FIX = re.compile(r'\b(?:fix|fixes|fixed|fixing|bug|bugs|bugfix|hotfix)\b', re.I)
CLOSES = re.compile(r'\b(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?):?\s+(?:[\w./-]*#|GH-|https?://\S+/issues/)\d+', re.I)
NO_FIX = re.compile(r'\s*(?:revert\b|(?:docs?|tests?|ci|chore|build|style|refactor)(?:\([^)]*\))?!?:)'
                    r'|.*\b(?:typos?|(?:mis)?spell\w*|lint\w*|docs?|docstrings?|documentation|readme)\b', re.I)


def text(src, name):
    try:
        return git(src, 'show', name)
    except Stop:
        return ''  # this side of the change does not have the file


def parts(name, content):
    """The product, and the tests that Rust keeps at the end of the same file."""
    cut = content.find('#[cfg(test)]') if faults.language(name) == 'Rust' else -1
    return (content, '') if cut < 0 else (content[:cut], content[cut:])


def bare(name, content):
    """The code without comments, spaces and Python docstrings."""
    if name.endswith('.py'):
        try:
            with warnings.catch_warnings(action='ignore'):
                tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) \
                        and ast.get_docstring(node, clean=False) is not None:
                    del node.body[0]
            return ast.dump(tree)
        except (SyntaxError, ValueError, RecursionError):
            pass  # Python 2, or broken at that time
    code = re.sub(faults.LANGUAGES[faults.language(name)][1], lambda m: '' if m.lastgroup == 'comment' else m[0],
                  content, flags=re.S | re.M)
    return ''.join(code.split())


def printable(content):
    return os.fsencode(content).decode('utf-8', 'replace')


def past_fixes(box, most, until):
    """The fixes, newest first, until so many can be undone or the time is up, and what to say about it.

    It runs before the first command, so git never reads settings that faulty code wrote into the copy."""
    src = box['src']
    if git(src, 'rev-parse', '--is-shallow-repository').strip() == 'true':
        return [], 'none, a shallow clone has no usable history'
    log = git(src, 'log', '-z', '--min-parents=1', '--max-parents=1', '--format=%H%x00%s%x00%b').split('\0')
    found, undone, said = [], 0, ''
    for commit, subject, body in zip(log[::3], log[1::3], log[2::3]):
        if undone == most:
            break
        if time.monotonic() > until:
            said = 'the budget ended the search in the history'
            break
        if NO_FIX.match(subject) or not (FIX.search(subject) or CLOSES.search(f'{subject}\n{body}')):
            continue
        names = git(src, 'diff', '--name-only', '-z', '--no-renames', commit + '^', commit).split('\0')[:-1]
        source = [name for name in names if faults.is_source(name) and faults.language(name)]
        sides = [(name, parts(name, text(src, f'{commit}^:{name}')), parts(name, text(src, f'{commit}:{name}')))
                 for name in source]
        if all(bare(name, old[0]) == bare(name, new[0]) for name, old, new in sides):
            continue
        files, diff = undo(src, commit, source)
        undone += bool(files)
        found.append({'commit': commit, 'subject': printable(subject), 'files': files, 'diff': printable(diff),
                      'changed_test': any(map(faults.is_test, names)) or any(old[1] != new[1] for _, old, new in sides),
                      'outcome': 'skipped', 'checks': [], 'commands': []})
    return found, said or ('' if found else 'none, no fix in the history that changes source')


def undo(src, commit, source):
    """The files that the undo changes, None for one that it removes, and the diff. Nothing when it does not fit.

    Only the index changes, so no time in the copy does, and nothing is built again without need."""
    patch = git(src, '--literal-pathspecs', 'diff', '--binary', '--full-index', commit + '^', commit, '--', *source)
    try:
        git(src, 'apply', '-R', '--3way', '--cached', given=patch)
    except Stop:
        git(src, 'reset', '-q')
        return {}, ''
    for name in source:
        now, then = text(src, 'HEAD:' + name), text(src, ':' + name)
        # The tests stay as they are today, also where they share a file with the product.
        if now and then and parts(name, now)[1] != parts(name, then)[1]:
            blob = git(src, 'hash-object', '-w', '--stdin', given=parts(name, then)[0] + parts(name, now)[1]).strip()
            mode = git(src, '--literal-pathspecs', 'ls-files', '-s', '--', name).split()[0]
            git(src, 'update-index', '--cacheinfo', mode, blob, name)
    files = {}
    raw = git(src, 'diff', '--cached', '--raw', '-z', '--no-renames').split('\0')
    for (old, new, *_, kind), name in zip((entry[1:].split() for entry in raw[::2]), raw[1::2]):
        if {old, new} - {'000000', '100644', '100755'} or kind == 'A' and os.path.lexists(os.path.join(src, name)):
            files = {}  # a link, or a file that git ignores today and that the undo would replace
            break
        files[name] = None if kind == 'D' else (os.fsencode(git(src, 'cat-file', '--filters', ':' + name)),
                                                0o755 if new == '100755' else 0o644)
    diff = git(src, 'diff', '--cached') if files else ''
    git(src, 'reset', '-q')
    return files, diff


def head(project):
    try:
        return git(project, 'rev-parse', '--verify', '-q', 'HEAD').strip()
    except Stop:
        return None  # nothing is committed yet


def merge_base(project, ref):
    try:
        commit = git(project, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}').strip()
    except Stop:
        raise Stop(f'--since {ref}: there is no such commit')
    try:
        return git(project, 'merge-base', commit, 'HEAD').strip()
    except Stop:
        raise Stop(f'--since {ref}: it has no commit in common with the project as it is')


def harmless(project, base):
    """The ids that are marked as harmless, and notes. An edit made beside the change under test does not count."""
    name = '.fault-planter/harmless.txt'
    committed = text(project, f"{base or 'HEAD'}:{name}")
    marks = set()
    for number, line in enumerate(committed.split('\n'), 1):
        words = line.partition('#')[0].split(maxsplit=1)
        if len(words) == 1:
            raise Stop(f'{name} line {number}: {words[0]} is marked without a reason')
        if words:
            marks.add(words[0])
    now = ''
    if os.path.isfile(f'{project}/{name}'):
        with open(f'{project}/{name}', 'rb') as f:
            now = os.fsdecode(f.read())
    notes = []
    if now.split() != committed.split():
        notes.append(f'{name} was edited ' + ('after the merge base' if base else 'and not committed')
                     + ', and the edit has no effect')
    if marks and not base:
        notes.append(f'{name}: the tool cannot tell who committed a mark, --since REF takes only those from before a branch')
    return marks, notes


def changed_lines(box, base):
    """The numbers of the lines that are new or changed since then, for each file. The copy has all work committed."""
    names = git(box['src'], 'diff', '--name-only', '-z', base, 'HEAD').split('\0')[:-1]
    # Names can be quoted in the diff, but it has the same files in the same order.
    diffs = re.split(r'^diff --git ', git(box['src'], 'diff', '-U0', base, 'HEAD'), flags=re.M)[1:]
    return {name: {line for start, count in re.findall(r'^@@ -\S+ \+(\d+)(?:,(\d+))? @@', diff, re.M)
                   for line in range(int(start), int(start) + int(count or 1))}
            for name, diff in zip(names, diffs, strict=True)}

"""Which checks failed, read from the output of any runner, and which of them can be believed."""
import collections, re

PATTERNS = [re.compile(pattern) for pattern in (
    r'(?P<word>PASSED|FAILED|ERROR) (?P<name>\S+\.py(?:::.+?)?)(?: - .*)?$',  # pytest, the summary
    r'(?P<word>SUBFAILED).*? (?P<name>\S+\.py::.+?)(?: - .*)?$',                   # pytest, a subtest
    r'(?P<name>\S+::.+?) (?P<word>PASSED|FAILED|ERROR) +\[',                  # pytest -v
    r'(?P<word>FAIL|ERROR): (?P<name>\w+ \(.+\))$',                           # unittest
    r'(?:test )?(?P<name>\S.*?) \.\.\. (?P<word>ok|FAIL|FAILED|ERROR)$',      # cargo test, unittest -v
    r' *--- (?P<word>PASS|FAIL): (?P<name>\S+)',                              # go test
    # TAP. By its specification a TODO does not fail and a SKIP did not run.
    r' *(?P<word>ok|not ok) \d+ (?:- )?(?!(?:.*\s)?#\s*(?i:skip|todo))(?P<name>.+?)(?: # .*)?$',
    r' *(?P<word>✔|✖) (?P<name>.+) \([\d.]+ms\)$',                           # node --test
    r'(?P<name>\S+\.t): (?P<word>passed|failed)$',                           # cram -v
    r'(?P<word>\+\+\+) (?P<name>\S+\.t)\.err$')]                            # cram
PASSED = {'PASSED', 'ok', 'PASS', '✔', 'passed'}
ENOUGH = 3  # confirmed catches, after which a check is believed at once


def read(output):
    """Each named check and whether it failed. A name seen passing and failing counts as failing."""
    names = {}
    for line in output.split('\n'):
        # A fault can print one endless line, and the patterns are slow on those.
        for pattern in PATTERNS if len(line) < 5000 else ():
            if found := pattern.match(line.rstrip('\r')):
                names[found['name']] = names.get(found['name'], False) or found['word'] not in PASSED
    return names


def nothing_known():
    """What the runs tell about the checks. A key is a command and a name."""
    return {'runs': collections.Counter(), 'failed': collections.Counter(), 'flaky': set(),
            'names_passes': set(), 'confirmed': collections.Counter()}


def learn_clean(known, command, names):
    known['runs'][command] += 1
    if not all(names.values()):
        known['names_passes'].add(command)
    for name, failed in names.items():
        known['failed'][command, name] += failed


def learn_again(known, command, first, second):
    """Compares two runs of one fault, each the names and whether they failed."""
    for name in first.keys() | second.keys():
        # A name that is missing passed, unless this runner names what passes. Then it was not reached.
        if name not in first.keys() & second.keys() and (command, name) in known['failed']:
            continue
        if first.get(name) and second.get(name):
            known['confirmed'][command, name] += 1
        elif first.get(name) or second.get(name):
            known['flaky'].add((command, name))


def state(known, command, name):
    failed = known['failed'].get((command, name), 0)
    if (command, name) in known['flaky'] or 0 < failed < known['runs'][command]:
        return 'flaky'
    return 'failing' if failed else 'steady'


def noticed(known, command, run):
    """Whether a run noticed the fault, and the checks that did. Without a name that is "check unknown"."""
    code, names = run
    failing = {name for name, failed in names.items() if failed}
    steady = {name for name in failing if state(known, command, name) == 'steady'}
    return bool(steady or code and not failing), steady


def believed(known, command, names):
    return any(known['confirmed'][command, name] >= ENOUGH for name in names)


def outcome(known, runs):
    """What the runs of one fault say, for each command one run or two: outcome, checks, commands, and whether a
    failure without a name went away."""
    checks, commands, gone = set(), [], False
    for command, (first, *again) in runs.items():
        caught, names = noticed(known, command, first)
        if caught and not names and again and again[0][0] is not None and not noticed(known, command, again[0])[0]:
            caught, gone = False, True
        if caught:
            commands.append(command)
            checks |= names
    late = any(first[0] is None for first, *_ in runs.values())
    return 'caught' if commands else 'timeout' if late else 'missed', sorted(checks), commands, gone


def table(known, faults, past):
    """Every check that was named, with its state and how many planted faults it caught. Past fixes are not counted."""
    keys = dict.fromkeys(known['failed'])
    for fault in faults + past:
        keys |= dict.fromkeys((command, name) for command, runs in fault['runs'].items() for _, names in runs
                              for name, failed in names.items() if failed)
    rows = []
    for command, name in keys:
        word = state(known, command, name)
        # Another command can have a check of the same name, so each looks at its own first run.
        caught = sum(name in fault['runs'][command][0][1] for fault in faults if fault['runs']) if word == 'steady' else 0
        rows.append({'name': name, 'command': command, 'state': word, 'caught': caught})
    return rows

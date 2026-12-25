"""The report, as text and as JSON."""
import collections, json, os

FIELDS = 'id', 'file', 'line', 'before', 'after', 'outcome', 'checks', 'commands'
PAST = 'commit', 'subject', 'changed_test', 'outcome', 'checks', 'commands', 'diff'


def summary(faults, places, seed):
    counts = {name: sum(fault['outcome'] == name for fault in faults)
              for name in ('caught', 'missed', 'invalid', 'timeout', 'harmless')}
    unseen = counts['missed'] + counts['timeout']
    status = 1 if unseen else 0 if counts['caught'] else 2
    return counts | {'places': places, 'seed': seed, 'exit': status}


def as_json(result):
    faults = [{name: fault[name] for name in FIELDS} for fault in result['faults']]
    past = [{name: fix[name] for name in PAST} for fix in result['past']]
    return json.dumps(result | {'faults': faults, 'past': past}, indent=1)


def short(line, others):
    """A line that is too long, cut to the part around its first difference from the most similar of the others."""
    if len(line) <= 200:
        return line
    start = max(0, max((len(os.path.commonprefix([line, other])) for other in others), default=0) - 90)
    return '...' * (start > 0) + line[start:start + 190] + '...' * (start + 190 < len(line))


def short_diff(diff):
    lines = diff.strip().split('\n')
    sides = {sign: [line[1:] for line in lines if line[:1] == sign] for sign in '+-'}
    shown = [line[:1] + short(line[1:], sides.get({'+': '-', '-': '+'}.get(line[:1]), ())) for line in lines[:40]]
    return shown + ([f'... {len(lines) - 40} more lines, --json has all'] if len(lines) > 40 else [])


def past_lines(past, notes):
    said = [note for note in notes if note.startswith('past bugs: ')]
    if not past:
        return said
    # Pairs of whether the fix changed a test and what came of the undo.
    seen = collections.Counter((fix['changed_test'], fix['outcome']) for fix in past)
    of = {tested: f"{seen[tested, 'caught']} of {seen[tested, 'caught'] + seen[tested, 'missed']}" for tested in (True, False)}
    rest = [f'{word} {seen[True, name] + seen[False, name]}' for word, name in
            (('invalid', 'invalid'), ('timed out', 'timeout'), ('skipped', 'skipped'))]
    return [f'past bugs noticed: {of[True]} with a test, {of[False]} without',
            '  ' + ', '.join(rest) + ' because the fix can no longer be undone', *said]


def parts(result, commands):
    """The words of the report, in its order, for the plain text and for the terminal."""
    count, faults, checks = result['summary'], result['faults'], result['checks']

    def named(check):
        return check['name'] + (f" ({check['command']})" if len(commands) > 1 else '')

    caught = {command: sum(command in fault['commands'] for fault in faults) for command in commands}
    steady = sorted((check for check in checks if check['state'] == 'steady'), key=lambda check: -check['caught'])
    rows = []
    for found, title in (True, 'a fault'), (False, 'none'):
        some = [check for check in steady if bool(check['caught']) == found]
        rows += [(check['caught'], f"caught {check['caught']}{'' if found else ' in this sample'}: {named(check)}")
                 for check in some[:20]]
        rows += [(None, f'and {len(some) - 20} more that caught {title}, --json has all')] if len(some) > 20 else []
    return {
        'unsteady': [(state, f'{state} check: {named(check)}') for state in ('flaky', 'failing') for check in checks
                     if check['state'] == state],
        'counts': [f"caught {count['caught']} of {count['caught'] + count['missed']}",
                   f"invalid {count['invalid']}, timed out {count['timeout']}, harmless {count['harmless']}",
                   f"planted {len(faults) - count['harmless']} of {count['places']} places, seed {count['seed']}",
                   *(note for note in result['notes'] if note.startswith('the budget of '))],
        'past': past_lines(result['past'], result['notes']),
        'faults': [(title, fault) for outcome, title in (('missed', 'missed'), ('timeout', 'timed out'))
                   for fault in faults if fault['outcome'] == outcome],
        'fixes': [(title, fix) for outcome, title in (('missed', 'not noticed'), ('timeout', 'past fix timed out'))
                  for fix in result['past'] if fix['outcome'] == outcome],
        'commands': [(n, f'caught {n}: {command}') for command, n in sorted(caught.items(), key=lambda item: -item[1])],
        'checks': rows,
        'notes': [(None, note) for note in result['notes'] if not note.startswith(('the budget of ', 'past bugs: '))]}


def as_text(result, commands):
    part = parts(result, commands)
    lines = [text for _, text in part['unsteady']]
    lines += [''] if lines else []
    lines += part['counts'] + part['past']
    for title, fault in part['faults']:
        lines += ['', f"{title} {fault['file']}:{fault['line']} {fault['id']}",
                  '  - ' + short(fault['before'], [fault['after']]), '  + ' + short(fault['after'], [fault['before']])]
    for title, fix in part['fixes']:
        lines += ['', f"{title} {fix['commit'][:10]} {fix['subject']}", *('  ' + line for line in short_diff(fix['diff']))]
    for name in 'commands', 'checks', 'notes':
        lines += ['', name + ':', *('  ' + text for _, text in part[name])] if part[name] else []
    return '\n'.join(lines)

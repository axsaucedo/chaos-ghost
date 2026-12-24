"""The report, as text and as JSON."""
import json

FIELDS = 'id', 'file', 'line', 'before', 'after', 'outcome', 'checks', 'commands'


def summary(faults, places, seed):
    counts = {name: sum(fault['outcome'] == name for fault in faults)
              for name in ('caught', 'missed', 'invalid', 'timeout', 'harmless')}
    unseen = counts['missed'] + counts['timeout']
    status = 1 if unseen else 0 if counts['caught'] else 2
    return counts | {'places': places, 'seed': seed, 'exit': status}


def as_json(result):
    faults = [{name: fault[name] for name in FIELDS} for fault in result['faults']]
    return json.dumps(result | {'faults': faults}, indent=1)


def as_text(result, commands):
    count, faults, checks = result['summary'], result['faults'], result['checks']

    def named(check):
        return check['name'] + (f" ({check['command']})" if len(commands) > 1 else '')

    lines = [f"{state} check: {named(check)}" for state in ('flaky', 'failing') for check in checks
             if check['state'] == state]
    lines += [''] if lines else []
    lines += [f"caught {count['caught']} of {count['caught'] + count['missed']}",
             f"invalid {count['invalid']}, timed out {count['timeout']}, harmless {count['harmless']}",
             f"planted {len(faults)} of {count['places']} places, seed {count['seed']}",
             'past bugs: none, this version does not undo past fixes yet']
    for outcome, title in ('missed', 'missed'), ('timeout', 'timed out'):
        for fault in faults:
            if fault['outcome'] == outcome:
                lines += ['', f"{title} {fault['file']}:{fault['line']} {fault['id']}",
                          f"  - {fault['before']}", f"  + {fault['after']}"]
    caught = {command: sum(command in fault['commands'] for fault in faults) for command in commands}
    lines += ['', 'commands:']
    lines += [f'  caught {n}: {command}' for command, n in sorted(caught.items(), key=lambda item: -item[1])]
    steady = sorted((check for check in checks if check['state'] == 'steady'), key=lambda check: -check['caught'])
    lines += ['', 'checks:'] if steady else []
    lines += [f"  caught {check['caught']}{'' if check['caught'] else ' in this sample'}: {named(check)}"
              for check in steady]
    return '\n'.join(lines + ['', 'notes:'] + ['  ' + note for note in result['notes']])

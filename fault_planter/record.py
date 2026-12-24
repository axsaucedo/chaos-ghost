"""One dated line for each run, outside the project, and what changed since the last one."""
import datetime, json, os

from . import budget
from .running import Stop

USUAL = '~/.local/state/fault-planter/record.jsonl'


def place(path, project):
    path = os.path.realpath(os.path.expanduser(USUAL) if path is None else path)
    if os.path.isdir(path):
        raise Stop(f'--record {path} is a folder')
    above = path
    while above != (above := os.path.dirname(above)):
        # The same folder can have two spellings on a disk that ignores case.
        if os.path.exists(above) and os.path.samefile(above, project):
            raise Stop(f'--record {path} is inside the project, which never changes')
    return path


def entry(project, commit, args, result):
    settings = {name: value for name, value in vars(args).items() if name not in ('project', 'json', 'record')}
    settings['budget'] = budget.spell(args.budget)
    # A value can be a secret, so only the names are kept.
    settings['env'] = sorted({name for name, _ in args.env})
    noticed, missed = (sum(fix['outcome'] == word for fix in result['past']) for word in ('caught', 'missed'))
    return {'date': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'project': project,
            'commit': commit, 'settings': settings, 'summary': result['summary'],
            'past': {'noticed': noticed, 'total': noticed + missed}}


def figures(entry):
    count, past = entry['summary'], entry['past']
    return {'caught': f"{count['caught']} of {count['caught'] + count['missed']}", 'invalid': count['invalid'],
            'timed out': count['timeout'], 'harmless': count['harmless'],
            'past bugs noticed': f"{past['noticed']} of {past['total']}"}


def change(content, new):
    """What is different from the last entry with the same project and settings."""
    for line in reversed(content.split(b'\n')):
        try:
            old = json.loads(line)
            if (old['project'], old['settings']) != (new['project'], new['settings']):
                continue
            date, before, now = old['date'], figures(old), figures(new)
        except (ValueError, KeyError, TypeError, RecursionError):
            continue  # a broken line
        changed = [f'{name} {now[name]}, was {before[name]}' for name in now
                   if name == 'caught' or now[name] != before[name]]
        return f"since {date}: {'; '.join(changed)} (small differences are noise)"
    return 'no earlier record with the same project and settings'


def read(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return b''


def append(path, content, new):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'ab') as f:
        # A line that was cut off must not swallow this one.
        f.write((b'\n' if content and not content.endswith(b'\n') else b'') + json.dumps(new).encode() + b'\n')

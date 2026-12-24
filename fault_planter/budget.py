"""The time that a run may take, clean runs included."""
import argparse, math, re, statistics, time

UNITS = {'h': 3600, 'm': 60, 's': 1}


def parse(text):
    found = re.fullmatch(r'([0-9]{1,9})([hms])', text)
    if not found or not int(found[1]):
        raise argparse.ArgumentTypeError('must look like 90s, 30m or 8h')
    return int(found[1]) * UNITS[found[2]]


def spell(seconds):
    whole = math.ceil(seconds) if seconds <= 600 else math.ceil(seconds / 60) * 60
    unit = next(unit for unit in UNITS if whole % UNITS[unit] == 0)
    return f'{whole // UNITS[unit]}{unit}'


def start(seconds):
    """checks holds the slowest clean run of each command, faults the time that each fault took."""
    return {'seconds': seconds, 'end': time.monotonic() + seconds, 'before': 0, 'builds': 0, 'checks': {}, 'faults': []}


def left(clock):
    return clock['end'] - time.monotonic()


def last_run(clock):
    return sum(clock['checks'].values())


def one_fault(clock):
    # Before the first fault only the clean runs tell. Its two writes wait up to a second each.
    return statistics.median(clock['faults'] or [clock['builds'] + last_run(clock) + 2])


def too_small(clock, commands):
    """What to say when the clean runs leave no time for a fault. A command that never ran counts like the slowest."""
    slowest = max(clock['checks'].values())
    runs = sum(clock['checks'].get(command, slowest) for command in commands)
    # Three clean runs, one fault and the last clean run, and a fifth more, since no two runs take the same time.
    needed = 1.2 * (clock['before'] + clock['builds'] + 2 + 5 * runs)
    return (f"the clean runs alone use the budget of {spell(clock['seconds'])}. If the checks do not hang, "
            f"about --budget {spell(needed)} is needed")

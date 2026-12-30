"""python3 -m fault_planter PROJECT [options]"""
import argparse, os, re, shlex, signal, sys, time, traceback

from . import budget, drawing, faults, history, naming, record, reporting, running
from .running import Stop


def options():
    def variable(text):
        name, equals, value = text.partition('=')
        if not name or not equals:
            raise argparse.ArgumentTypeError('must look like NAME=VALUE')
        return name, value

    def whole(text):
        if not text.isdecimal():
            raise argparse.ArgumentTypeError('must be a whole number, 0 or more')
        return int(text)

    def leave(status=0, message=''):
        if message:
            drawing.error(message.rstrip('\n'))
        sys.exit(status)

    parser = argparse.ArgumentParser(prog='fault_planter', allow_abbrev=False, description='Plants small known '
                                     'faults in a copy of a project and counts how many its own checks catch.')
    parser.add_argument('project', metavar='PROJECT', help='the top folder of a git repository')
    parser.add_argument('--check', metavar='CMD', action='append', help='a check command, may be repeated (make test)')
    parser.add_argument('--build', metavar='CMD', help='builds the product and its tests (by language)')
    parser.add_argument('--setup', metavar='CMD', help='runs once in the clean copy, with the network open')
    parser.add_argument('--env', metavar='NAME=VALUE', type=variable, action='append', default=[],
                        help='passed to every command, may be repeated')
    parser.add_argument('--budget', metavar='TIME', type=budget.parse, default=600,
                        help='90s, 30m or 8h, clean runs included (10m)')
    parser.add_argument('--count', metavar='N', type=whole, help='at most N planted faults (no limit)')
    parser.add_argument('--past', metavar='N', type=whole, default=10, help='at most N past fixes to undo (10)')
    parser.add_argument('--seed', metavar='N', type=int, default=1, help='repeats a sample (1)')
    parser.add_argument('--since', metavar='REF', help='plants only in lines changed since REF, and undoes no past fix')
    parser.add_argument('--record', metavar='FILE', help=f'where the dated record goes ({record.USUAL})')
    parser.add_argument('--json', action='store_true', help='JSON on standard output')
    parser.add_argument('--no-sandbox', action='store_true', help='runs without containment')
    parser.exit = leave
    args = parser.parse_args()
    args.check = list(dict.fromkeys(args.check or ['make test']))
    return args


def tail(output):
    return '\n'.join('  ' + line for line in output.strip().splitlines()[-20:])


def clean_run(box, command, clock, network=False):
    """One run on the clean project before the first fault. The budget ends one that hangs."""
    code, took, output = running.run(box, command, budget.left(clock), network)
    if code is None and budget.left(clock) <= 0:
        raise Stop(f"the budget of {budget.spell(clock['seconds'])} ended this before the first clean run, "
                   f'and it needs more: {command}')
    return code, took, output


def clean_build(box, command, clock):
    code, took, output = clean_run(box, command, clock)
    if code != 0:
        raise Stop(f'the build fails on the clean project: {command}\n{tail(output)}')
    clock['builds'] += took
    return limit_for(took)


# Make before 4.0 opens the name with a backtick. In the sandbox Apple's make first complains about a cache, and a
# check that passes without a word prints only that.
NO_WORK = re.compile(r"(?:make: error: couldn't create cache file .*\n)*"
                     r"(?:g?make(?:\[\d+\])?: (?:Nothing to be done for .*|['`].*' is up to date\.)\s*)+")


def clean_check(box, command, known, limit):
    """A named check may fail on the clean project. A failure without a name leaves nothing to compare with."""
    code, took, output = running.run(box, command, limit)
    if code is None and took >= limit:
        return None, took
    names = {} if code is None else naming.read(output)
    if code != 0 and not any(names.values()):
        closed = ', and the network is closed except in --setup' if box['sandbox'] else ''
        raise Stop(f'the check fails on the clean project, and names no check that fails: {command}\n{tail(output)}\n'
                   f'--check gives another command{closed}')
    # Only the first run tells. After it a stamp file can be up to date until a fault is newer.
    if code == 0 and not known['runs'][command] and NO_WORK.fullmatch(output.strip()):
        raise Stop(f'no check ran, --check gives another command: {command}\n{tail(output)}')
    naming.learn_clean(known, command, names)
    return code, took


def limit_for(took):
    return 5 * took + 10


def attempt(box, command, limit):
    """The exit status, or None after two runs that were too long, and the named checks.

    On a busy machine the first may be bad luck."""
    code, _, output = running.run(box, command, limit)
    if code is None:
        code, _, output = running.run(box, command, 2 * limit)
    return code, {} if code is None else naming.read(output)


def builders(args, box, by_file, clock):
    """The build command for each language with its time limit, and notes on the languages that have none."""
    if args.build:
        limit = clean_build(box, args.build, clock)
        return {name: (args.build, limit) for name in faults.LANGUAGES}, []
    found, notes = {}, []
    for name, (*_, build) in faults.LANGUAGES.items():
        files = [path for path in by_file if faults.language(path) == name]
        if not files:
            continue
        why = 'there is no usual build command'
        if build:
            drawing.now(f'clean build: {name}')
            code, took, _ = clean_run(box, build.format(files=shlex.join(files)), clock)
            if code == 0:
                clock['builds'] += took
                found[name] = build, limit_for(took)
                continue
            why = f'"{build.format(files="FILE")}" fails on the clean project'
        notes.append(f'{name}: faults that do not build are counted as caught, give --build ({why})')
    return found, notes


def build_for(ready, files):
    """The command that builds these files, with its time limit. The value of a file that is not there is None."""
    commands, limit = {}, 0
    for name, (command, longest) in ready.items():
        mine = [path for path in files if faults.language(path) == name]
        there = shlex.join(path for path in mine if files[path])
        if mine and (there or '{files}' not in command):
            commands[command.replace('{files}', there)] = True
            limit += longest
    return (' && '.join(commands), limit) if commands else None


def try_fault(box, ready, limits, fault, clean, known):
    """Plants one fault or undoes one fix, runs the commands, and puts the files back."""
    planted = fault.get('files') or {fault['file']: (fault['content'], clean[fault['file']][1])}
    running.put(box, planted)
    build, runs = build_for(ready, planted), {}
    if not build or attempt(box, *build)[0] == 0:
        for command, limit in limits.items():
            runs[command] = [attempt(box, command, limit)]
            caught, names = naming.noticed(known, command, runs[command][0])
            if caught and not naming.believed(known, command, names):
                running.put_back(box, clean | planted)
                runs[command].append(attempt(box, command, limit))
                if runs[command][1][0] is not None:
                    naming.learn_again(known, command, runs[command][0][1], runs[command][1][1])
    running.put_back(box, dict.fromkeys(planted) | clean)
    # Only the names that failed are needed later, and a long run of a large suite would fill the memory.
    return fault | {'runs': {command: [(code, {name: True for name, failed in names.items() if failed})
                                       for code, names in tries] for command, tries in runs.items()}}


def settle(fault, known):
    """Works the outcome out from the runs. It can change when a check turns out flaky later."""
    outcome, checks, commands, gone = naming.outcome(known, fault['runs']) if fault['runs'] else ('invalid', [], [], False)
    return fault | {'outcome': outcome, 'checks': checks, 'commands': commands, 'gone': gone}


def clean_runs(args, box, known, clock):
    """Three runs of each command before the first fault. Gives the time limit of each."""
    clock['before'] = clock['seconds'] - budget.left(clock)
    for command in args.check:
        for turn in range(3):
            drawing.now(f'clean run {turn + 1} of 3: {command}')
            code, took = clean_check(box, command, known, budget.left(clock))
            clock['checks'][command] = max(clock['checks'].get(command, 0), took)
            if code is None:
                raise Stop(budget.too_small(clock, args.check))
    return {command: limit_for(took) for command, took in clock['checks'].items()}


def measure(args, box, base, marks, clock):
    search = time.monotonic()
    if base:
        changed = history.changed_lines(box, base)
        if not any(lines and faults.is_source(path) and faults.language(path) for path, lines in changed.items()):
            raise Stop(f'--since {args.since}: no source line is new or changed')
        fixes, why = [], 'none, --since undoes no past fix'
    else:
        fixes, why = (history.past_fixes(box, args.past, search + args.budget / 4) if args.past else
                      ([], 'none, --past 0 undoes none'))
    search = time.monotonic() - search
    if box['sandbox']:
        running.prove_sandbox(box)
    if args.setup:
        code, _, output = clean_run(box, args.setup, clock, network=True)
        if code != 0:
            raise Stop(f'the setup fails: {args.setup}\n{tail(output)}')
    clean = {name: kept for name in box['tracked'] if (kept := running.state(box, name))}
    by_file, notes = faults.find({name: kept for name, kept in clean.items() if not base or name in changed})
    if base:
        by_file = {path: places for path, all_places in by_file.items()
                   if (places := [fault for fault in all_places if fault['line'] in changed[path]])}
    unknown = marks and marks - {fault['id'] for places in (faults.find(clean)[0] if base else by_file).values()
                                 for fault in places}
    build, more = builders(args, box, by_file, clock)
    known = naming.nothing_known()
    limits = clean_runs(args, box, known, clock)
    running.put_back(box, clean)

    def fits(until):
        return time.monotonic() + budget.one_fault(clock) <= until

    def timed(fault):
        start = time.monotonic()
        tried = settle(try_fault(box, build, limits, fault, clean, known), known)
        clock['faults'].append(time.monotonic() - start)
        return tried

    order = faults.in_rounds(by_file, args.seed)
    places = len(order)
    harmless = [fault | {'outcome': 'harmless', 'checks': [], 'commands': []} for fault in order if fault['id'] in marks]
    order = [fault for fault in order if fault['id'] not in marks][:args.count]
    last = clock['end'] - budget.last_run(clock)
    if (order or any(fix['files'] for fix in fixes)) and not fits(last):
        raise Stop(budget.too_small(clock, args.check))
    # A planted fault must still fit after the past fixes.
    until = min(time.monotonic() + args.budget / 4 - search, last - budget.one_fault(clock)) if args.count != 0 else last
    past = []
    for number, fix in enumerate(fixes, 1):
        if fix['files'] and not fits(until):
            rest = sum(bool(fix['files']) for fix in fixes[number - 1:])
            notes.append(f'past bugs: the budget left no time for {rest} more')
            break
        turn, name = f'past fix {number} of {len(fixes)}', f"{fix['commit'][:10]} {fix['subject']}"
        drawing.now(f'{turn} {name}', said=False)
        past.append(timed(fix) if fix['files'] else fix)
        drawing.done(past[-1], f"{turn} {past[-1]['outcome']} {name}")
    done, stopped = [], False
    undone = any(fix['files'] for fix in past)
    try:
        for number, fault in enumerate(order, 1):
            if not fits(last):
                notes.append(f'the budget of {budget.spell(args.budget)} ended the run after {len(done)} of {places} places')
                break
            turn, place = f'{number} of {len(order)}', f"{fault['file']}:{fault['line']}"
            drawing.now(f'{turn} {place}', said=False)
            done.append(timed(fault))
            drawing.done(done[-1], f"{turn} {done[-1]['outcome']} {place} {fault['id']}")
        if done or undone:
            for command in args.check:
                drawing.now(f'clean run after the last fault: {command}')
                limit = max(budget.left(clock), limits[command])
                if clean_check(box, command, known, limit)[0] is None:
                    raise Stop(f'the last clean run does not end within {budget.spell(limit)}: {command}')
    except KeyboardInterrupt:
        # Without a place done there is nothing to report. A part of a run is not recorded, so it has no record either.
        if not done:
            raise
        stopped = True
        notes.append(f'interrupted after {len(done)} of {places} places')
        notes.append('the clean run after the last fault is missing, so a check that turned flaky can count as a catch')
    done = [settle(fault, known) for fault in done]
    past = [settle(fix, known) if fix['files'] else fix for fix in past]
    checks = naming.table(known, done, [fix for fix in past if fix['files']])
    notes += [f'no check names found, results are per command: {command}' for command in args.check
              if command not in {check['command'] for check in checks}]
    notes += [f'checks that never catch a fault cannot be listed, because only failing checks are named: {command}. A verbose '
              'flag names them, for example --env GOFLAGS=-v or --env PYTEST_ADDOPTS=-v' for command in args.check
              if command not in known['names_passes'] and any(
                  check['command'] == command and (command, check['name']) not in known['failed'] for check in checks)]
    if not any(fault['outcome'] == 'caught' for fault in done + past):
        notes.append('nothing was caught at all: break the code by hand to see whether the command can fail')
    if any(check['state'] != 'steady' for check in checks):
        notes.append('a failure that the runner does not name cannot be told from a check that is flaky or always fails, '
                     'and may count as missed')
    if checks:
        notes.append('a runner that stops early hides catches, so a check that caught none here may still notice a fault')
    notes += [f'{what} failed once and passed the second time, with no check named' for what in
              [f"{fault['file']}:{fault['line']} {fault['id']}" for fault in done if fault['gone']]
              + [f"past fix {fix['commit'][:10]}" for fix in past if fix.get('gone')]]
    notes += more + ['the number shows whether the checks react to a change, not whether their expected answers are right',
                     'each file gets equal turns, so this is the rate of the sample and not of the project']
    if any(faults.language(path) == 'Python' for path in by_file):
        notes.append('Python: a fault that fails only at run time, such as an unknown name, counts as caught')
    if why:
        notes.append(f'past bugs: {why}')
    if not box['sandbox']:
        notes.append('the commands ran without a sandbox')
    if unknown:
        notes.append('marked as harmless, but the id fits no fault: ' + ', '.join(sorted(unknown)))
    done += harmless
    summary = reporting.summary(done, places, args.seed)
    if args.count == 0 and undone:
        summary['exit'] = 0
    result = {'summary': summary, 'faults': done, 'past': past, 'checks': checks, 'notes': notes}
    if stopped:
        summary['exit'] = 2
        result['interrupted'] = True  # only then, since the JSON keys of a whole run are fixed
    return result


def tell(changed):
    if changed:
        drawing.error('\n  '.join(['the project changed during the run, by a command or by somebody else:', *changed]))


def main():
    args = options()
    clock = budget.start(args.budget)
    project = os.path.realpath(args.project)
    if not os.path.isdir(project):
        raise Stop(f'{args.project} is not a folder')
    top = os.path.realpath(running.git(project, 'rev-parse', '--show-toplevel').removesuffix('\n'))
    if top != project:
        raise Stop(f'{args.project} is not the top folder of a git repository, {top} is')
    if args.no_sandbox:
        drawing.warn('WARNING: no sandbox. A planted fault can delete or change real files.')
    elif sys.platform != 'darwin':
        raise Stop('there is no sandbox on this system. --no-sandbox runs without one, '
                   'and then a planted fault can delete real files')
    kept = record.place(args.record, project)
    base = history.merge_base(project, args.since) if args.since is not None else None
    commit = history.head(project)
    marks, marked = history.harmless(project, base)
    start = time.monotonic()
    before, result = running.witness(project), None
    clock['end'] -= time.monotonic() - start  # the same walk comes again at the end
    drawing.begin(clock)
    try:
        drawing.now('copying the project', said=False)
        box = running.make_box(project, dict(args.env), not args.no_sandbox)
        try:
            result = measure(args, box, base, marks, clock)
        finally:
            running.remove_box(box)
    finally:
        after = running.witness(project)
        changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
        if not result:
            tell(changed)
    drawing.end()
    result['notes'] += marked
    count, planted = result['summary'], len(result['faults']) - result['summary']['harmless']
    if count['exit'] == 2 and not result.get('interrupted'):
        tell(changed)
        raise Stop('no valid fault' + (
            f', all {planted} do not build' if planted else
            ', and no past fix that can be undone' if args.count == 0 or not count['places'] else
            f", all {count['places']} are marked as harmless" if count['harmless'] == count['places'] else
            ', the budget ended the run before the first one'))
    if changed:
        count['exit'] = 2
    new, content = record.entry(project, commit, args, result), record.read(kept)
    change = record.change(content, new)
    unwritten = None
    if result.get('interrupted'):
        change = 'interrupted, so nothing is written to the record: a part of a run cannot be compared with a whole one'
    elif not changed:
        try:
            record.append(kept, content, new)
        except OSError as error:
            unwritten = f'the record cannot be written: {error}'
    if args.json:
        print(reporting.as_json(result), flush=True)
        drawing.say(change, sys.stderr)
    elif drawing.shows(sys.stdout):
        drawing.report(os.path.basename(project), result, args.check, change)
    else:
        drawing.say(reporting.as_text(result, args.check) + '\n\n' + change, sys.stdout)
    # When the project changed, the report still holds, since the faults ran in the copy.
    tell(changed)
    if unwritten:
        drawing.error(unwritten)
    return count['exit']


def interrupt(*_):
    running.ignore_signals()  # a second one must not stop the clean-up
    raise KeyboardInterrupt


if __name__ == '__main__':
    if sys.stdout.errors == 'strict':
        sys.stdout.reconfigure(errors='replace')  # one letter that the locale lacks must not lose a whole run
    for number in signal.SIGINT, signal.SIGTERM, signal.SIGHUP:
        signal.signal(number, interrupt)
    try:
        status = main()
    except Stop as stop:
        drawing.error(f'fault-planter: {stop}')
        status = 2
    except KeyboardInterrupt:
        drawing.error('fault-planter: interrupted')
        status = 2
    except Exception:
        # Python would end with 1, and 1 means that a fault was missed.
        drawing.error(traceback.format_exc().rstrip('\n'))
        status = 2
    finally:
        running.ignore_signals()  # the cursor must come back
        drawing.end()
    sys.exit(status)

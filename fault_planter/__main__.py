"""python3 -m fault_planter PROJECT [options]"""
import argparse, os, shlex, signal, sys, traceback

from . import faults, history, reporting, running
from .running import Stop


def say(text):
    print(text, file=sys.stderr, flush=True)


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

    parser = argparse.ArgumentParser(prog='fault_planter', allow_abbrev=False, description='Plants small known '
                                     'faults in a copy of a project and counts how many its own checks catch.')
    parser.add_argument('project', metavar='PROJECT', help='the top folder of a git repository')
    parser.add_argument('--check', metavar='CMD', action='append', help='a check command, may be repeated (make test)')
    parser.add_argument('--build', metavar='CMD', help='builds the product and its tests (by language)')
    parser.add_argument('--setup', metavar='CMD', help='runs once in the clean copy, with the network open')
    parser.add_argument('--env', metavar='NAME=VALUE', type=variable, action='append', default=[],
                        help='passed to every command, may be repeated')
    parser.add_argument('--count', metavar='N', type=whole, help='at most N planted faults (no limit)')
    parser.add_argument('--past', metavar='N', type=whole, default=10, help='at most N past fixes to undo (10)')
    parser.add_argument('--seed', metavar='N', type=int, default=1, help='repeats a sample (1)')
    parser.add_argument('--since', metavar='REF', help='plants only in lines changed since REF, and undoes no past fix')
    parser.add_argument('--json', action='store_true', help='JSON on standard output')
    parser.add_argument('--no-sandbox', action='store_true', help='runs without containment')
    args = parser.parse_args()
    args.check = list(dict.fromkeys(args.check or ['make test']))
    return args


def tail(output):
    return '\n'.join('  ' + line for line in output.strip().splitlines()[-20:])


def clean_run(box, command, what):
    code, took, output = running.run(box, command)
    if code != 0:
        raise Stop(f'the {what} fails on the clean project: {command}\n{tail(output)}')
    return limit_for(took)


def limit_for(took):
    return 5 * took + 10


def attempt(box, command, limit):
    """The exit status, or None after two runs that were too long. On a busy machine the first may be bad luck."""
    code = running.run(box, command, limit)[0]
    return running.run(box, command, 2 * limit)[0] if code is None else code


def builders(args, box, by_file):
    """The build command for each language with its time limit, and notes on the languages that have none."""
    if args.build:
        limit = clean_run(box, args.build, 'build')
        return {name: (args.build, limit) for name in faults.LANGUAGES}, []
    found, notes = {}, []
    for name, (*_, build) in faults.LANGUAGES.items():
        files = [path for path in by_file if faults.language(path) == name]
        if not files:
            continue
        why = 'there is no usual build command'
        if build:
            say(f'clean build: {name}')
            code, took, _ = running.run(box, build.format(files=shlex.join(files)))
            if code == 0:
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


def try_fault(box, ready, limits, fault, clean):
    """Plants one fault or undoes one fix, works out what the commands say, and puts the files back."""
    files = fault.get('files') or {fault['file']: (fault['content'], clean[fault['file']][1])}
    running.put(box, files)
    build, codes = build_for(ready, files), {}
    if build and attempt(box, *build) != 0:
        outcome = 'invalid'
    else:
        codes = {command: attempt(box, command, limit) for command, limit in limits.items()}
        outcome = 'caught' if any(codes.values()) else 'timeout' if None in codes.values() else 'missed'
    running.put_back(box, clean, files)
    return fault | {'outcome': outcome, 'checks': [], 'commands': [command for command, code in codes.items() if code]}


def measure(args, box, base):
    if base:
        changed = history.changed_lines(box, base)
        if not any(lines and faults.is_source(path) and faults.language(path) for path, lines in changed.items()):
            raise Stop(f'--since {args.since}: no source line is new or changed')
        fixes, why = [], '--since undoes no past fix'
    else:
        fixes, why = history.past_fixes(box, args.past) if args.past else ([], '--past 0 undoes none')
    if box['sandbox']:
        running.prove_sandbox(box)
    if args.setup:
        code, _, output = running.run(box, args.setup, network=True)
        if code != 0:
            raise Stop(f'the setup fails: {args.setup}\n{tail(output)}')
    clean = {name: kept for name in box['tracked'] if (kept := running.state(box, name))}
    by_file, notes = faults.find({name: kept for name, kept in clean.items() if not base or name in changed})
    if base:
        by_file = {path: places for path, all_places in by_file.items()
                   if (places := [fault for fault in all_places if fault['line'] in changed[path]])}
    build, more = builders(args, box, by_file)
    limits = {}
    for command in args.check:
        for turn in range(3):
            say(f'clean run {turn + 1} of 3: {command}')
            limits[command] = max(limits.get(command, 0), clean_run(box, command, 'check'))
    running.put_back(box, clean)
    past = []
    for number, fix in enumerate(fixes, 1):
        past.append(try_fault(box, build, limits, fix, clean) if fix['files'] else fix)
        say(f"past fix {number} of {len(fixes)} {past[-1]['outcome']} {fix['commit'][:10]} {fix['subject']}")
    order = faults.in_rounds(by_file, args.seed)
    places = len(order)
    order = order[:args.count]
    done = []
    for number, fault in enumerate(order, 1):
        done.append(try_fault(box, build, limits, fault, clean))
        say(f"{number} of {len(order)} {done[-1]['outcome']} {fault['file']}:{fault['line']}")
    undone = any(fix['files'] for fix in fixes)
    if done or undone:
        for command in args.check:
            say(f'clean run after the last fault: {command}')
            clean_run(box, command, 'check')
    notes += more + ['the number shows whether the checks react to a change, not whether their expected answers are right',
                     'each file gets equal turns, so this is the rate of the sample and not of the project']
    if any(faults.language(path) == 'Python' for path in by_file):
        notes.append('Python: a fault that fails only at run time, such as an unknown name, counts as caught')
    if why:
        notes.append('past bugs: none, ' + why)
    if not box['sandbox']:
        notes.append('the commands ran without a sandbox')
    summary = reporting.summary(done, places, args.seed)
    if args.count == 0 and undone:
        summary['exit'] = 0
    return {'summary': summary, 'faults': done, 'past': past, 'checks': [], 'notes': notes}


def main():
    args = options()
    project = os.path.realpath(args.project)
    if not os.path.isdir(project):
        raise Stop(f'{args.project} is not a folder')
    if os.path.realpath(running.git(project, 'rev-parse', '--show-toplevel').removesuffix('\n')) != project:
        raise Stop(f'{args.project} is not the top folder of a git repository')
    if args.no_sandbox:
        say('WARNING: no sandbox. A planted fault can delete or change real files.')
    elif sys.platform != 'darwin':
        raise Stop('there is no sandbox on this system. --no-sandbox runs without one, '
                   'and then a planted fault can delete real files')
    base = history.merge_base(project, args.since) if args.since is not None else None
    before = running.witness(project)
    try:
        box = running.make_box(project, dict(args.env), not args.no_sandbox)
        try:
            result = measure(args, box, base)
        finally:
            running.remove_box(box)
    finally:
        after = running.witness(project)
        changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
        if changed:
            say('the project changed during the run, by a command or by somebody else:')
            for path in changed:
                say('  ' + path)
    if changed:
        raise Stop('the project changed during the run')
    status = result['summary']['exit']
    if status == 2:
        raise Stop('no valid fault' + (f", all {len(result['faults'])} do not build" if result['faults'] else
                                       ', and no past fix that can be undone' if args.count == 0 else ''))
    print(reporting.as_json(result) if args.json else reporting.as_text(result, args.check))
    return status


def interrupt(*_):
    raise KeyboardInterrupt


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    try:
        status = main()
    except Stop as stop:
        say(f'fault-planter: {stop}')
        status = 2
    except KeyboardInterrupt:
        say('fault-planter: interrupted')
        status = 2
    except Exception:
        # Python would end with 1, and 1 means that a fault was missed.
        traceback.print_exc()
        status = 2
    sys.exit(status)

"""python3 -m fault_planter PROJECT [options]"""
import argparse, os, shlex, signal, sys, traceback

from . import faults, naming, reporting, running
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
    parser.add_argument('--seed', metavar='N', type=int, default=1, help='repeats a sample (1)')
    parser.add_argument('--json', action='store_true', help='JSON on standard output')
    parser.add_argument('--no-sandbox', action='store_true', help='runs without containment')
    args = parser.parse_args()
    args.check = list(dict.fromkeys(args.check or ['make test']))
    return args


def tail(output):
    return '\n'.join('  ' + line for line in output.strip().splitlines()[-20:])


def clean_build(box, command):
    code, took, output = running.run(box, command)
    if code != 0:
        raise Stop(f'the build fails on the clean project: {command}\n{tail(output)}')
    return limit_for(took)


def clean_check(box, command, known):
    """A named check may fail on the clean project. A failure without a name leaves nothing to compare with."""
    code, took, output = running.run(box, command)
    names = {} if code is None else naming.read(output)
    if code != 0 and not any(names.values()):
        raise Stop(f'the check fails on the clean project, and names no check that fails: {command}\n{tail(output)}')
    naming.learn_clean(known, command, names)
    return limit_for(took)


def limit_for(took):
    return 5 * took + 10


def attempt(box, command, limit):
    """The exit status, or None after two runs that were too long, and the named checks.

    On a busy machine the first may be bad luck."""
    code, _, output = running.run(box, command, limit)
    if code is None:
        code, _, output = running.run(box, command, 2 * limit)
    return code, {} if code is None else naming.read(output)


def builders(args, box, by_file):
    """The build command for each file with its time limit, and notes on the languages that have none."""
    if args.build:
        limit = clean_build(box, args.build)
        return {path: (args.build, limit) for path in by_file}, []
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
                found |= {path: (build.format(files=shlex.quote(path)), limit_for(took)) for path in files}
                continue
            why = f'"{build.format(files="FILE")}" fails on the clean project'
        notes.append(f'{name}: faults that do not build are counted as caught, give --build ({why})')
    return found, notes


def try_fault(box, build, limits, fault, clean, known):
    """Plants one fault, runs the commands, and puts the file back."""
    planted = {fault['file']: (fault['content'], clean[fault['file']][1])}
    running.put(box, planted)
    runs = {}
    if not build or attempt(box, *build)[0] == 0:
        for command, limit in limits.items():
            runs[command] = [attempt(box, command, limit)]
            caught, names = naming.noticed(known, command, runs[command][0])
            if caught and not naming.believed(known, command, names):
                running.put_back(box, clean | planted)
                runs[command].append(attempt(box, command, limit))
                if runs[command][1][0] is not None:
                    naming.learn_again(known, command, runs[command][0][1], runs[command][1][1])
    running.put_back(box, clean)
    # Only the names that failed are needed later, and a long run of a large suite would fill the memory.
    return fault | {'runs': {command: [(code, {name: True for name, failed in names.items() if failed})
                                       for code, names in tries] for command, tries in runs.items()}}


def settle(fault, known):
    """Works the outcome out from the runs. It can change when a check turns out flaky later."""
    outcome, checks, commands, gone = naming.outcome(known, fault['runs']) if fault['runs'] else ('invalid', [], [], False)
    return fault | {'outcome': outcome, 'checks': checks, 'commands': commands, 'gone': gone}


def measure(args, box):
    if box['sandbox']:
        running.prove_sandbox(box)
    if args.setup:
        code, _, output = running.run(box, args.setup, network=True)
        if code != 0:
            raise Stop(f'the setup fails: {args.setup}\n{tail(output)}')
    clean = {name: kept for name in box['tracked'] if (kept := running.state(box, name))}
    by_file, notes = faults.find(clean)
    build, more = builders(args, box, by_file)
    limits, known = {}, naming.nothing_known()
    for command in args.check:
        for turn in range(3):
            say(f'clean run {turn + 1} of 3: {command}')
            limits[command] = max(limits.get(command, 0), clean_check(box, command, known))
    running.put_back(box, clean)
    order = faults.in_rounds(by_file, args.seed)
    places = len(order)
    order = order[:args.count]
    done = []
    for number, fault in enumerate(order, 1):
        done.append(settle(try_fault(box, build.get(fault['file']), limits, fault, clean, known), known))
        say(f"{number} of {len(order)} {done[-1]['outcome']} {fault['file']}:{fault['line']}")
    if done:
        for command in args.check:
            say(f'clean run after the last fault: {command}')
            clean_check(box, command, known)
    done = [settle(fault, known) for fault in done]
    checks = naming.table(known, done)
    notes += [f'no check names found, results are per command: {command}' for command in args.check
              if command not in {check['command'] for check in checks}]
    if checks:
        notes.append('a runner that stops early hides catches, so a check that caught none here may still notice a fault')
    notes += [f"{fault['file']}:{fault['line']} {fault['id']} failed once and passed the second time, with no check named"
              for fault in done if fault['gone']]
    notes += more + ['the number shows whether the checks react to a change, not whether their expected answers are right',
                     'each file gets equal turns, so this is the rate of the sample and not of the project']
    if any(faults.language(path) == 'Python' for path in by_file):
        notes.append('Python: a fault that fails only at run time, such as an unknown name, counts as caught')
    if not box['sandbox']:
        notes.append('the commands ran without a sandbox')
    return {'summary': reporting.summary(done, places, args.seed), 'faults': done, 'past': [], 'checks': checks,
            'notes': notes}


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
    before = running.witness(project)
    try:
        box = running.make_box(project, dict(args.env), not args.no_sandbox)
        try:
            result = measure(args, box)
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
        raise Stop('no valid fault' + (f", all {len(result['faults'])} do not build" if result['faults'] else ''))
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

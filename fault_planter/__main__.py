"""python3 -m fault_planter PROJECT [options]"""
import argparse, os, signal, sys, traceback

from . import running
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
    parser.add_argument('--setup', metavar='CMD', help='runs once in the clean copy, with the network open')
    parser.add_argument('--env', metavar='NAME=VALUE', type=variable, action='append', default=[],
                        help='passed to every command, may be repeated')
    parser.add_argument('--count', metavar='N', type=whole, help='at most N planted faults (no limit)')
    parser.add_argument('--no-sandbox', action='store_true', help='runs without containment')
    args = parser.parse_args()
    args.check = args.check or ['make test']
    return args


def tail(output):
    return '\n'.join('  ' + line for line in output.strip().splitlines()[-20:])


def clean_run(box, command, what):
    code, took, output = running.run(box, command)
    if code != 0:
        raise Stop(f'the {what} fails on the clean project: {command}\n{tail(output)}')
    return took


def measure(args, box):
    if box['sandbox']:
        running.prove_sandbox(box)
    if args.setup:
        code, _, output = running.run(box, args.setup, network=True)
        if code != 0:
            raise Stop(f'the setup fails: {args.setup}\n{tail(output)}')
    clean = {name: kept for name in box['tracked'] if (kept := running.state(box, name))}
    for command in args.check:
        for turn in range(3):
            say(f'clean run {turn + 1} of 3: {command}')
            clean_run(box, command, 'check')
    running.put_back(box, clean)
    raise Stop('no valid fault')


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
    return result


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

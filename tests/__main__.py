"""Runs every check in this folder, two at a time, and prints how many have each source of truth.

python3 -m tests NAME... runs only the checks with one of the names in their name.
--first starts no more checks after the first one that fails."""
import collections, concurrent.futures, sys, time, unittest

SOURCES = 'real program', 'recorded', 'specification', 'own rule'


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


def run(number, case):
    if first and failed:
        return 'not run'
    result, start = unittest.TestResult(), time.time()
    case.run(result)
    wrong = result.failures + result.errors
    failed.extend(wrong)
    word = 'FAIL' if wrong else 'skipped' if result.skipped else 'ok'
    # TAP, so that our own tool can name the checks.
    print(f"{'not ok' if wrong else 'ok'} {number} - {case.id()} # {'SKIP' if word == 'skipped' else f'{time.time() - start:.0f} s'}",
          *[f'# {line}' for _, text in wrong + result.skipped for line in text.splitlines()], sep='\n', flush=True)
    return word


first, failed = '--first' in sys.argv, []
wanted = [word for word in sys.argv[1:] if word != '--first'] or ['']
found = [case for case in cases(unittest.defaultTestLoader.discover('tests', top_level_dir='.'))
         if any(name in case.id() for name in wanted)]
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    words = collections.Counter(pool.map(run, range(1, len(found) + 1), found))
print(f"{len(found)} checks: {words['ok']} ok, {words['FAIL']} failed, {words['skipped']} skipped"
      + (f", {words['not run']} not run" if words['not run'] else ''))
count = collections.Counter(getattr(case, 'source', 'no source') for case in found)
for source in SOURCES:
    print(f'{count.pop(source, 0):4} checks against: {source}')
if count:
    print(f'checks without a known source of truth: {dict(count)}')
sys.exit(bool(count or words['FAIL'] or not found))

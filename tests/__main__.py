"""Runs every check in this folder, two at a time, and prints how many have each source of truth.

python3 -m tests NAME runs only the checks with NAME in their name."""
import collections, concurrent.futures, sys, time, unittest

SOURCES = 'real program', 'recorded', 'specification', 'own rule'


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


def run(case):
    result, start = unittest.TestResult(), time.time()
    case.run(result)
    wrong = result.failures + result.errors
    word = 'FAIL' if wrong else 'skipped' if result.skipped else 'ok'
    print(f'{word} {case.id()} {time.time() - start:.0f} s', *[text for _, text in wrong + result.skipped],
          sep='\n  ' if wrong or result.skipped else '', flush=True)
    return word


wanted = sys.argv[1] if len(sys.argv) > 1 else ''
found = [case for case in cases(unittest.defaultTestLoader.discover('tests', top_level_dir='.')) if wanted in case.id()]
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    words = collections.Counter(pool.map(run, found))
print(f"{len(found)} checks: {words['ok']} ok, {words['FAIL']} failed, {words['skipped']} skipped")
count = collections.Counter(getattr(case, 'source', 'no source') for case in found)
for source in SOURCES:
    print(f'{count.pop(source, 0):4} checks against: {source}')
if count:
    print(f'checks without a known source of truth: {dict(count)}')
sys.exit(bool(count or words['FAIL'] or not found))

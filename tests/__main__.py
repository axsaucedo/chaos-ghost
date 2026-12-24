"""Runs every check in this folder and prints how many have each source of truth."""
import collections, sys, unittest

SOURCES = 'real program', 'recorded', 'specification', 'own rule'


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


suite = unittest.defaultTestLoader.discover('tests', top_level_dir='.')
count = collections.Counter(getattr(case, 'source', 'no source') for case in cases(suite))
result = unittest.TextTestRunner(verbosity=2).run(suite)
for source in SOURCES:
    print(f'{count.pop(source, 0):4} checks against: {source}')
if count:
    print(f'checks without a known source of truth: {dict(count)}')
sys.exit(bool(count) or not result.wasSuccessful())

"""The make targets that guard the repository."""
import os, shutil, subprocess, sys

from tests.common import ROOT, Case, outside_only


class Lint(Case):
    source = 'own rule'  # FORBIDDEN.md

    def lint(self, line):
        with open(self.dir + '/fault_planter/extra.py', 'w') as f:
            f.write(line + '\n')
        done = subprocess.run(['make', '-s', 'lint'], cwd=self.dir, capture_output=True, text=True)
        return done.returncode == 0, done.stdout

    def test_lint_finds_what_is_forbidden(self):
        for name in 'fault_planter', 'tests':
            shutil.copytree(f'{ROOT}/{name}', f'{self.dir}/{name}')
        for name in 'Makefile', 'FORBIDDEN.md':
            shutil.copy(f'{ROOT}/{name}', self.dir)
        self.assertEqual(self.lint('import json; print(json)')[0], True)
        for line, reason in (('import requests', 'requests is not in'), ('from yaml import load', 'yaml is not in'),
                             ('import mutmut', 'mutmut is forbidden'), ('import cosmic_ray', 'cosmic-ray is forbidden'),
                             ("PROGRAM = ['cargo', 'mutants']; X = 'cargo-mutants --json'", 'cargo-mutants is forbidden'),
                             ("X = '/usr/bin/pit'", 'pit is forbidden')):
            clean, output = self.lint(line)
            self.assertFalse(clean, line)
            self.assertIn(reason, output)


class Count(Case):
    source = 'real program'  # git, with commits made here

    def test_count_tells_product_checks_and_records_apart(self):
        project = self.project({'README.md': 'x', 'fault_planter/a.py': ''})
        shutil.copy(ROOT + '/Makefile', project)
        for path in 'fault_planter/a.py', 'tests/a.py', 'examples/README.md', 'holdout/a.py', 'docs/a.md', 'other.txt':
            os.makedirs(os.path.dirname(f'{project}/{path}') or project, exist_ok=True)
            with open(f'{project}/{path}', 'a') as f:
                f.write('more\n')
            self.git(project, 'add', path)
            self.git(project, 'commit', '-q', '-m', path)
        output = subprocess.run(['make', '-s', 'count'], cwd=project, capture_output=True, text=True).stdout
        self.assertEqual(output.split(), ['product', '2', 'checks', '3', 'records', '2'])


class Inside(Case):
    source = 'real program'  # sandbox-exec, which refuses a second sandbox with another box

    @outside_only
    def test_the_suite_runs_in_a_sandbox_and_counts_what_it_skips(self):
        for name in 'fault_planter', 'tests':
            shutil.copytree(f'{ROOT}/{name}', f'{self.dir}/{name}')
        words = [sys.executable, '-m', 'tests', 'faults.Damage']
        box = ['sandbox-exec', '-D', 'BOX=' + os.path.realpath(self.dir), '-f', ROOT + '/tests/hand.sb']
        for start, counts in ([], '3 ok, 0 failed, 0 skipped'), (box, '2 ok, 0 failed, 1 skipped'):
            done = subprocess.run(start + words, cwd=self.dir, capture_output=True, text=True)
            self.assertIn('3 checks: ' + counts, done.stdout, done.stderr)
            self.assertEqual(done.returncode, 0)


class Demo(Case):
    source = 'own rule'

    def test_the_demo_replaces_only_what_it_makes(self):
        for file in 'mine.txt', 'record.jsonl', 'shop/old.txt', 'till/old.txt':
            os.makedirs(os.path.dirname(f'{self.dir}/given/{file}'), exist_ok=True)
            with open(f'{self.dir}/given/{file}', 'w') as f:
                f.write('kept\n')
        subprocess.run(['sh', ROOT + '/docs/walkthrough/demo.sh', self.dir + '/given'], check=True, capture_output=True)
        self.assertEqual(sorted(os.listdir(self.dir + '/given')), ['mine.txt', 'record.jsonl', 'shop', 'till'])
        for name in 'shop', 'till':
            self.assertFalse(os.path.exists(f'{self.dir}/given/{name}/old.txt'))
            self.assertTrue(os.path.exists(f'{self.dir}/given/{name}/.git'))

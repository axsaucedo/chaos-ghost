"""ADR-003: what a terminal shows, and that everything else stays plain."""
from tests.common import Case

CHECK = 'grep -q STEP step.py'


class Letters(Case):
    source = 'real program'  # the C library's locale

    def test_a_letter_that_the_locale_cannot_show_does_not_end_the_run(self):
        project = self.project({'step.py': 'STEP = 1\n', 'old.py': 'old = 1  # café 中文\n'})
        process = self.start(project, '--check', CHECK, '--build', 'true', env={'LC_ALL': 'en_US.ISO8859-1'}, text=False)
        out, err = process.communicate()
        self.assertEqual(process.returncode, 1, err)
        self.assertIn(b'# caf\xe9 ??\n', out)
        self.assertIn(b'\nnotes:\n', out)

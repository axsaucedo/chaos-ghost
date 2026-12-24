"""Fails on an import from outside the standard library, and on a forbidden name in the product."""
import ast, pathlib, re, sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.')
listed = next(line for line in (root / 'FORBIDDEN.md').read_text().splitlines() if 'tools that plant faults' in line)
forbidden = [name.strip(' .').lower() for name in listed.split(':', 1)[1].split(',')]
wrong = []
for top in 'fault_planter', 'tests', 'holdout', 'examples':
    for path in sorted((root / top).rglob('*.py')):
        own = {'fault_planter', 'tests', 'holdout'} | {p.stem for p in path.parent.glob('*.py')}
        for node in ast.walk(ast.parse(path.read_bytes(), str(path))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
            wrong += [f'{path}:{node.lineno}: {name} is not in the standard library' for name in names
                      if name.split('.')[0] not in sys.stdlib_module_names | own]
            # A program is started by a name in a string, so strings are searched as well as imports.
            text = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ' '.join(names)
            if top == 'fault_planter':
                wrong += [f'{path}:{node.lineno}: {name} is forbidden' for name in forbidden
                          if re.search(rf'(?<![a-z]){re.escape(name)}(?![a-z])', text.lower().replace('_', '-'))]
print('\n'.join(wrong) or f'lint: standard library only, none of {len(forbidden)} forbidden names')
sys.exit(bool(wrong))

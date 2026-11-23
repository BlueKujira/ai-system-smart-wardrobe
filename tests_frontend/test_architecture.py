import ast
from pathlib import Path

def test_frontend_does_not_import_ml_runtime_or_backend():
    root=Path(__file__).resolve().parent.parent/'frontend'
    forbidden={'tensorflow','keras','joblib','pickle','torch','app'}
    for path in root.glob('*.py'):
        tree=ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):
                names=[a.name for a in node.names]
            elif isinstance(node,ast.ImportFrom):
                names=[node.module or '']
            else:
                continue
            assert not any(name.split('.')[0] in forbidden for name in names),path.name

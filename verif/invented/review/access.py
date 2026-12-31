"""Cross-check the manual call tracing against every delivered module, including setup."""
import ast
from pathlib import Path

programs=Path(__file__).resolve().parents[1]/'programs'
files=sorted(programs.glob('*/candidate.py'))
assert len(files)==40
print('id\timports\tALONE true\tserve lines\tdesk fields\tselected call sites (including dictionary gets and setup)')
for path in files:
    tree=ast.parse(path.read_bytes())
    nodes=list(ast.walk(tree))
    imports={n.module for n in nodes if isinstance(n,ast.ImportFrom)}
    imports.update(a.name for n in nodes if isinstance(n,ast.Import) for a in n.names)
    alone=any(isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ALONE' for t in n.targets)
              and isinstance(n.value,ast.Constant) and n.value.value is True for n in nodes)
    serve,=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='serve']
    assert alone==(len(serve.body)==1 and isinstance(serve.body[0],ast.Pass))
    fields={n.attr for n in nodes if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=='desk'}
    calls=sorted((n.lineno,n.func.attr) for n in nodes if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                 and n.func.attr in {'get','get_blocking','poll','read','read_stream','xfer','xfer_nibble',
                 'interrupt','flag','tx_level','rx_level','put_blocking','sm_clear_fifos','tx_full','rx_empty'})
    print(path.parent.name,','.join(sorted(imports)),alone,f'{serve.lineno}-{serve.end_lineno}',
          ','.join(sorted(fields)),','.join(f'{f}@{i}' for i,f in calls) or '-',sep='\t')

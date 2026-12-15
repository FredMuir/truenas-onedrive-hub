"""Export a consistent copy of private/edits.sqlite into a NEW private directory."""
import json, os, sqlite3, sys
from pathlib import Path

def export(source, dest):
    os.umask(0o077)
    dest.mkdir(mode=0o700)
    con=sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        con.execute('BEGIN')
        with (dest/'manifest.jsonl').open('x',encoding='utf8') as index:
            for table in ('files','flight','archive'):
                for i,(path,data) in enumerate(con.execute('select p,data from '+table)):
                    name=f'{table}-{i}.bin' if data is not None else None
                    if name:
                        with (dest/name).open('xb') as f:f.write(data)
                    print(json.dumps(dict(table=table,path=path,file=name),ensure_ascii=False),file=index)
    finally:con.close()

if __name__=='__main__':
    export(Path(sys.argv[1]),Path(sys.argv[2]))

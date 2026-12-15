import tempfile,os,uuid,shutil
from pathlib import Path
tmp=tempfile.TemporaryDirectory()
root=Path(tmp.name)
os.environ.update(ROOT=str(root),REMOTE=str(root/'cloud'),RC=os.getenv('RC','rclone'))
import hub as h
cloud=root/'cloud'
(cloud/'目录').mkdir(parents=True)
(cloud/'目录'/'文本.md').write_text('abc')
(cloud/'文件.txt').write_text('abc')
(cloud/'别的.txt').write_text('xyz')
for p,d in [('目录',True),('文件.txt',False)]:
 h.action(dict(op='add',items=[dict(path=p,dir=d)]))
 r=h.db['pins'][p]
 h.sync(p,r)
 sub='目录/文本.md' if d else p
 a=h.LIVE/sub;b=cloud/sub
 assert a.read_text()=='abc'
 a.write_text('modified local')
 h.sync(p,r)
 assert b.read_text()=='modified local'
 b.write_text('cloud')
 h.sync(p,r)
 assert a.read_text()=='cloud'
 a.write_text('dirty')
 try:h.release(p,r);raise AssertionError()
 except ValueError:pass
 h.sync(p,r)
 h.release(p,r)
 assert not a.exists() and b.read_text()=='dirty'
 assert not (h.LIVE/'别的.txt').exists()
 print('passed',p)
for p in ['../file','a/../b','/root','x:y','a\\b','']:
 try:h.path(p);raise AssertionError()
 except ValueError:pass
print('paths passed')
h.edits.sql.close()

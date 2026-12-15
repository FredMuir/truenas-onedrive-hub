import os,tempfile,time
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    cloud=root/'cloud'
    cloud.mkdir()
    os.environ.update(ROOT=tmp,REMOTE=str(cloud),RC=os.environ.get('RC','rclone'))
    import hub as h
    (h.S/'rclone.conf').touch()
    box=h.edits
    h.db['pins']['Pinned']={'dir':True}
    for p in ['Pinned/sub','pINNed','../file']:
        try:box.handle('new',p);raise AssertionError()
        except (ValueError,PermissionError):pass
    box.handle('new','a')
    box.handle('write','a',b'one')
    try:h.action({'op':'add','items':[dict(path='a',dir=False)]});raise AssertionError()
    except ValueError:pass
    box.current=lambda p: (_ for _ in ()).throw(OSError())
    box.step(0)
    assert box.info()['errors']
    box.sql.close()
    box=h.outbox.Outbox(h)
    assert box.handle('get','a')==b'one'
    box.handle('write','a',b'two')
    box.step(0)
    assert (cloud/'a').read_bytes()==b'one'
    box.step(0)
    assert (cloud/'a').read_bytes()==b'two'
    box.rename('a','b')
    box.step(0);box.step(0)
    assert (cloud/'b').read_bytes()==b'two' and not (cloud/'a').exists()
    box.handle('unlink','b')
    box.step(0)
    assert not (cloud/'b').exists()
    box.handle('new','conflict')
    box.handle('write','conflict',b'local')
    (cloud/'conflict').write_bytes(b'remote')
    box.step(0)
    assert box.info()['errors'] and (cloud/'conflict').read_bytes()==b'remote'
    assert box.handle('get','conflict')==b'local'
    box.sql.close()
    print('pins, offline, restart, concurrent revision, rename, delete, conflict OK')


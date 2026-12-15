"""One writer, durable NAS outbox. No acknowledged changes live in the VFS cache."""
import shutil, sqlite3, time, hashlib, json, hmac, base64, threading, uuid, unicodedata
from pathlib import Path

MAX=64*1024*1024
def digest(b):return hashlib.sha256(b).hexdigest()
def norm(p):return unicodedata.normalize('NFKC',p).casefold()
def overlaps(p,q):
    a,b=norm(p)+'/',norm(q)+'/'
    return a.startswith(b) or b.startswith(a)

class Outbox:
    def __init__(self,h):
        self.h=h
        self.lock=h.lock
        self.sql=sqlite3.connect(h.S/'edits.sqlite',check_same_thread=False)
        self.sql.execute('pragma synchronous=FULL')
        self.sql.executescript("""
        create table if not exists files(p text primary key,data blob,base text,dirty int,stamp real,seq int,err text);
        create table if not exists flight(p text primary key,data blob,base text,seq int);
        create table if not exists archive(id integer primary key,p text,stamp real,data blob);
        """)
        self.active=False
        self.next=0
    def paths(self):
        return [x[0] for x in self.sql.execute('select p from files where dirty=1')]
    def info(self):
        rows=self.sql.execute('select p,err from files where dirty=1 order by seq').fetchall()
        return dict(pending=len(rows),errors=[p+' '+e for p,e in rows if e][:10],uploading=self.active,
            archived=self.sql.execute('select count(*) from archive').fetchone()[0])
    def guard(self,p):
        self.h.path(p)
        if any(c in norm(p) for c in '\\:*?"<>|') or any(x!=x.strip(' .') or not x or x.startswith('.zfs') for x in norm(p).split('/')) or norm(p).count('/')!=p.count('/'):
            raise ValueError('invalid name')
        if any(overlaps(p,q) for q in self.h.db['pins']):raise PermissionError()
        if any(norm(p)==norm(q) and p!=q for q, in self.sql.execute('select p from files')):raise PermissionError()
    def handle(self,op,p='',body=b'',offset=0,count=MAX):
        with self.lock,self.sql:
            s=self.sql.execute
            if op=='state':
                return json.dumps(dict(pins=list(self.h.db['pins']),files=s('select p,length(data),stamp,dirty,err from files').fetchall())).encode()
            self.guard(p)
            if op=='get':
                if offset<0 or count<0:raise ValueError()
                result=s('select substr(data,?,?) from files where p=?',(offset+1,min(count,MAX),p)).fetchone()
                if not result or result[0] is None:raise FileNotFoundError()
                return result[0]
            if shutil.disk_usage(self.h.S).free<3*MAX:raise OSError('reserve')
            if op=='write':
                if offset<0 or offset+len(body)>MAX:raise ValueError()
                f=s('select rowid,length(data) from files where p=?',(p,)).fetchone()
                if not f or f[1] is None:raise FileNotFoundError()
                more=offset+len(body)-f[1]
                if more>0:s('update files set data=cast(data || zeroblob(?) as blob) where p=?',(more,p))
                if body:
                    with self.sql.blobopen('files','data',f[0]) as blob:
                        blob.seek(offset)
                        blob.write(body)
                s('update files set dirty=1,seq=(select max(seq)+1 from files),stamp=? where p=?',(time.time(),p))
                return b''
            row=s('select data,base,dirty from files where p=?',(p,)).fetchone()
            if op=='stage':
                if not row:s('insert into files values(?,?,?,0,?,0,"")',(p,body,digest(body),time.time()))
                return b''
            if op not in ('new','write','truncate','unlink','retry'):raise ValueError()
            if op=='retry':
                s('update files set err="",stamp=? where p=?',(time.time(),p))
                return b''
            if op=='new':
                if row and row[0] is not None:raise FileExistsError()
                data=b''
            else:
                if not row or row[0] is None:raise FileNotFoundError()
                data=row[0]
                if offset<0 or offset+len(body)>MAX:raise ValueError()
                if op=='truncate':data=data[:offset].ljust(offset,b'\0')
                elif op=='unlink':
                    s('insert into archive(p,stamp,data) values(?,?,?)',(p,time.time(),data))
                    data=None
            seq=s('select coalesce(max(seq),0)+1 from files').fetchone()[0]
            s('insert or replace into files values(?,?,?,1,?,?,"")',(p,data,row[1] if row else '',time.time(),seq))
            return b''
    def rename(self,p,q):
        with self.lock,self.sql:
            self.guard(p);self.guard(q)
            if norm(p)==norm(q):raise ValueError()
            s=self.sql.execute
            if shutil.disk_usage(self.h.S).free<3*MAX:raise OSError()
            # A file move is an ordered destination write then source retirement.
            a=s('select data,base from files where p=?',(p,)).fetchone()
            b=s('select data,base from files where p=?',(q,)).fetchone()
            if not a or a[0] is None:raise FileNotFoundError()
            if b and b[0] is not None:s('insert into archive(p,stamp,data) values(?,?,?)',(q,time.time(),b[0]))
            s('insert into archive(p,stamp,data) values(?,?,?)',(p,time.time(),a[0]))
            seq=s('select coalesce(max(seq),0)+1 from files').fetchone()[0]
            s('insert or replace into files values(?,?,?,1,?,?,"")',(q,a[0],b[1] if b else '',time.time(),seq))
            s('update files set data=NULL,dirty=1,stamp=?,seq=?,err="" where p=?',(time.time(),seq+1,p))
            return b''
    def current(self,p):
        h=self.h
        parent,_,name=p.rpartition('/')
        matches=[x for x in h.listing(parent) if norm(x['name'])==norm(name)]
        if not matches:return None
        if len(matches)!=1 or matches[0]['name']!=name or matches[0]['dir'] or matches[0]['size']>MAX:raise PermissionError()
        return h.run('cat',h.remote(p),'--count',str(MAX+1),timeout=600)
    def push(self,p,data,base):
        h=self.h
        old=self.current(p)
        if old==data:return
        if (digest(old) if old is not None else '')!=base:raise PermissionError()
        if old is not None:
            with self.lock,self.sql:
                self.sql.execute('insert into archive(p,stamp,data) values(?,?,?)',(p,time.time(),old))
        if data is None:
            h.run('deletefile',h.remote(p))
        else:
            tmp=h.S/'edit-upload.tmp'
            try:
                tmp.write_bytes(data)
                h.run('copyto',tmp,h.remote(p),'--ignore-times',timeout=900)
            finally:tmp.unlink(missing_ok=True)
        if self.current(p)!=data:raise IOError()
    def step(self,delay=10):
        with self.lock,self.sql:
            if self.active or self.h.db['paused'] or time.time()<self.next:return
            s=self.sql.execute
            s('delete from files where dirty=0 and stamp<?',(time.time()-240,))
            row=s('select p,data,base,seq from flight').fetchone()
            if not row:
                # Preserve FIFO ordering even when a destination is edited again.
                row=s('select p,data,base,seq from files where dirty=1 order by data is null,seq limit 1').fetchone()
                if not row:return
                if s('select stamp from files where p=?',(row[0],)).fetchone()[0]>time.time()-delay:return
                s('insert into flight values(?,?,?,?)',row)
            p,data,base,seq=row
            self.guard(p)
        self.active=True
        try:
            if shutil.disk_usage(self.h.S).free<2*MAX:raise OSError()
            self.push(p,data,base)
            with self.lock,self.sql:
                s('update files set base=?,dirty=(seq!=?),stamp=?,err="" where p=?',(digest(data) if data is not None else '',seq,time.time(),p))
                s('delete from flight where p=?',(p,))
            with self.lock:self.h.save('按需上传已验证 '+p)
        except Exception as e:
            with self.lock,self.sql:
                s('update files set err=? where p=?',('冲突，保留两端，队列等待处理' if isinstance(e,PermissionError) else '上传失败，等待重试',p))
                self.next=time.time()+45
        finally:self.active=False
    def loop(self):
        while True:
            time.sleep(2)
            try:self.step()
            except Exception:time.sleep(10)

def serve(handler,box):
    try:
        key=(box.h.S/'edit.key').read_text().strip()
        if not key or not hmac.compare_digest(handler.headers.get('Authorization',''),'Bearer '+key):
            return handler.send(b'',status=403)
        q=json.loads(base64.b64decode(handler.headers['X-Edit']))
        size=int(handler.headers['Content-Length'])
        if not 0<=size<=MAX:return handler.send(b'',status=413)
        body=handler.rfile.read(size)
        if len(body)!=size:raise IOError()
        if q['op']=='rename':result=box.rename(q['p'],q['to'])
        else:result=box.handle(q['op'],q.get('p',''),body,q.get('offset',0),q.get('count',MAX))
        handler.send(result,'application/octet-stream')
    except PermissionError:handler.send(b'',status=403)
    except FileNotFoundError:handler.send(b'',status=404)
    except FileExistsError:handler.send(b'',status=409)
    except (KeyError,ValueError):handler.send(b'',status=400)
    except Exception:handler.send(b'',status=507)


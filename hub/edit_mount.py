"""Linux FUSE overlay. Read via a read-only mount and commit edits synchronously to NAS."""
import base64,errno,http.client,json,os,ssl,stat,sys,time,unicodedata
from pathlib import Path
from fuse import FUSE,Operations,FuseOSError

home=Path.home()
base=Path(os.getenv('OD_BASE',home/'od-cloud'))
cfg=home/'.config/od-hub'
host=sys.argv[1]
key=(cfg/'edit.key').read_text().strip()
tls=ssl.create_default_context(cafile=str(cfg/'odhub.crt'))
limit=64*1024*1024

def call(op,p='',body=b'',**kwargs):
    c=http.client.HTTPSConnection(host,18444,context=tls,timeout=60)
    try:
        arg=base64.b64encode(json.dumps(dict(op=op,p=p.lstrip('/'),**kwargs)).encode()).decode()
        c.request('POST','/edit',body,{'Authorization':'Bearer '+key,'X-Edit':arg})
        r=c.getresponse()
        if r.status!=200:raise FuseOSError({403:errno.EACCES,404:errno.ENOENT,409:errno.EEXIST,413:errno.EFBIG,507:errno.ENOSPC}.get(r.status,errno.EIO))
        return r.read()
    except http.client.HTTPException:raise FuseOSError(errno.EIO)
    finally:c.close()

def norm(p):return unicodedata.normalize('NFKC',p.strip('/')).casefold()+'/'
class Edit(Operations):
    def __init__(self):
        self.expiry=0
        self.handles={}
        self.num=0
    def refresh(self):
        if time.monotonic()<self.expiry:return
        state=json.loads(call('state'))
        self.files={'/'+x[0]:x[1:] for x in state['files']}
        self.pins=state['pins']
        self.expiry=time.monotonic()+1
    def protected(self,p):
        return any(norm(p).startswith(norm(q)) or norm(q).startswith(norm(p)) for q in self.pins)
    def getattr(self,p,fh=None):
        self.refresh()
        if p in self.files and not self.protected(p):
            n,t,_,_=self.files[p]
            if n is None:raise FuseOSError(errno.ENOENT)
            return dict(st_mode=stat.S_IFREG|0o600,st_nlink=1,st_size=n,st_uid=os.getuid(),st_gid=os.getgid(),st_mtime=t,st_ctime=t,st_atime=t)
        st=os.stat(base/p.lstrip('/'))
        attrs={k:getattr(st,k) for k in ('st_mode','st_size','st_nlink','st_uid','st_gid','st_atime','st_mtime','st_ctime')}
        if not self.protected(p):attrs['st_mode']|=0o200
        return attrs
    def readdir(self,p,fh):
        self.refresh()
        names=set(os.listdir(base/p.lstrip('/')))
        for f,(size,*_) in self.files.items():
            if str(Path(f).parent)==p and not self.protected(f):
                (names.discard if size is None else names.add)(Path(f).name)
        return ['.','..',*sorted(names)]
    def stage(self,p):
        self.expiry=0;self.refresh()
        if self.protected(p):raise FuseOSError(errno.EACCES)
        if p in self.files:
            if self.files[p][0] is None:raise FuseOSError(errno.ENOENT)
            return
        with (base/p.lstrip('/')).open('rb') as f:
            if os.fstat(f.fileno()).st_size>limit:raise FuseOSError(errno.EFBIG)
            data=f.read(limit+1)
            if len(data)!=os.fstat(f.fileno()).st_size:raise FuseOSError(errno.EIO)
        call('stage',p,data)
        self.expiry=0
    def open(self,p,flags):
        self.refresh()
        if flags & (os.O_WRONLY|os.O_RDWR):self.stage(p)
        self.num+=1
        self.handles[self.num]=p
        return self.num
    def create(self,p,mode):
        call('new',p);self.expiry=0
        return self.open(p,os.O_WRONLY)
    def read(self,p,size,offset,fh):
        p=self.handles.get(fh,p)
        self.refresh()
        if p in self.files and not self.protected(p):return call('get',p,offset=offset,count=size)
        with (base/p.lstrip('/')).open('rb') as f:
            f.seek(offset);return f.read(size)
    def write(self,p,data,offset,fh):
        p=self.handles.get(fh,p)
        if offset+len(data)>limit:raise FuseOSError(errno.EFBIG)
        self.stage(p)
        call('write',p,data,offset=offset);self.expiry=0
        return len(data)
    def truncate(self,p,length,fh=None):
        if length>limit:raise FuseOSError(errno.EFBIG)
        self.stage(p);call('truncate',p,offset=length);self.expiry=0
    def unlink(self,p):
        self.stage(p);call('unlink',p);self.expiry=0
    def rename(self,p,to):
        if p==to:return
        self.stage(p)
        try:self.stage(to)
        except OSError as e:
            if e.errno!=errno.ENOENT:raise
        call('rename',p,to=to.lstrip('/'));self.expiry=0
        for k,v in self.handles.items():
            if v==p:self.handles[k]=to
    def release(self,p,fh):
        self.handles.pop(fh,None)
        return 0
    def statfs(self,p):
        s=os.statvfs(base)
        return {k:getattr(s,k) for k in ('f_bsize','f_frsize','f_blocks','f_bavail','f_bfree')}
    def utimens(self,p,times=None):return 0
    def chmod(self,p,mode):return 0

if __name__=='__main__':
    if not os.path.ismount(base):sys.exit('Read mount missing')
    FUSE(Edit(),sys.argv[2],foreground=True,nothreads=True,fsname='od-edit',direct_io=True,attr_timeout=0,entry_timeout=0,negative_timeout=0)


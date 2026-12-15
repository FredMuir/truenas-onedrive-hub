import os,json,time,hashlib,threading,subprocess,ssl,base64,hmac,shutil,signal,uuid,sys
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
ROOT=Path(os.getenv("ROOT","/data")).resolve()
S=ROOT/"private"; LIVE=ROOT/"live"; CACHE=ROOT/"cache"
RC=os.getenv("RC","/usr/local/bin/rclone")
REMOTE=os.getenv("REMOTE","od:")
for d in (S,LIVE,CACHE):d.mkdir(exist_ok=True)
os.environ["RCLONE_CONFIG"]=str(S/"rclone.conf")
file=S/"status.json"
db=json.loads(file.read_text("utf8")) if file.exists() else dict(pins={},limit=5,paused=False,events=[])
lock=threading.RLock(); wake=threading.Event(); gateway=None; busy=""; stop=False
def save(msg=None):
 with lock:
  if msg:db["events"]= [time.strftime("%m-%d %H:%M ")+msg]+db["events"][:39]
  tmp=S/"new.json";tmp.write_text(json.dumps(db),"utf8");tmp.replace(file)
def path(p):
 if not isinstance(p,str) or not p or len(p)>3500 or any(ord(c)<32 for c in p) or any(x in p for x in '\\:') or any(x in ('','.','..','.zfs') for x in p.split('/')):raise ValueError('路径不支持')
 a=LIVE
 for x in p.split('/'):
  a=a/x
  if a.is_symlink():raise ValueError("不支持符号链接")
 return a
def remote(p):return REMOTE+('' if REMOTE.endswith(':') else '/')+p
def run(*args,timeout=180):
 t=subprocess.run([RC,*map(str,args),'--retries','2','--low-level-retries','3','--contimeout','15s'],capture_output=True,timeout=timeout)
 if t.returncode:
  lines=t.stderr.decode('utf8','replace').strip().splitlines()
  raise ValueError('操作失败 '+str(t.returncode)+' '+(' '.join(lines[-2:]))[-300:])
 return t.stdout
def listing(p):
 if not (S/'rclone.conf').is_file():raise ValueError('等待个人 OneDrive 授权')
 if p:path(p)
 return [dict(name=x['Name'],dir=x['IsDir'],size=x['Size'],date=x.get('ModTime','')[:10]) for x in json.loads(run('lsjson',remote(p),'--no-mimetype'))]
def pair(p,r,a):
 if r['dir']:return [str(a),remote(p),'--create-empty-src-dirs']
 n=a.name
 if any(c in n for c in '*?[]{}'):raise ValueError("特殊字符文件请选上级目录")
 return [str(a.parent),remote(p.rpartition('/')[0]),'--filter','+ /'+n,'--filter','- **']
def sync(p,r):
 a=path(p); first=not r.get('ready')
 if not first and (not a.exists() or not (S/r['id']).exists()):raise ValueError('本地路径或同步记录丢失，暂停以保护云端')
 if first:
  marker=S/('seed-'+r['id'])
  if a.exists() and (not r['dir'] or not a.is_dir() or any(a.iterdir())):
   if not r['dir'] or not marker.exists() or marker.read_text('utf8')!=p:raise ValueError('本地已有内容，禁止覆盖，请核对')
   # Only administrator-staged, hash-verified OneDrive directories may seed a new job.
   filters=['--exclude','/.obsidian/workspace*.json','--exclude','*.tmp'] if p.casefold()=='apps/obsidianonedrive' else []
   run('check',str(a),remote(p),*filters,'--checkers','8',timeout=7200)
   marker.unlink()
   r['id']=uuid.uuid4().hex
   save('已验证迁移副本 '+p)
  item=json.loads(run('lsjson',remote(p),'--stat'))
  if item['IsDir']!=r['dir']:raise ValueError('云端对象类型已改变')
  (a if r['dir'] else a.parent).mkdir(parents=True,exist_ok=True)
 args=pair(p,r,a)
 if p.casefold()=='apps/obsidianonedrive':
  args+=['--exclude','/.obsidian/workspace*.json','--exclude','*.tmp']
 cmd=['bisync',*args,'--workdir',S/r['id'],'--max-delete','25','--conflict-resolve','none','--transfers','2','--checkers','4','--resilient','--recover']
 try:run(*cmd,*(['--resync-mode','path2'] if first else []),timeout=86400)
 except ValueError as e:
  if first or 'all files were changed' not in str(e):raise
  # Single-file jobs have no unchanged sibling. Only retry with equal nonempty inventories.
  def names(base):
   return {x['Path'] for x in json.loads(run('lsjson',base,'-R','--no-modtime','--no-mimetype',*(args[2:] if not r['dir'] else [])))}
  left=names(args[0])
  if not left or left!=names(args[1]):raise
  run(*cmd,'--force',timeout=86400)
 if not a.exists():raise ValueError('未找到所选文件，检查是否在云端移动')
 r.update(ready=True,last=int(time.time()),error='')
def release(p,r):
 a=path(p)
 if not a.exists():return
 if not r.get('ready'):raise ValueError('首次同步未完成，请先核对本地文件')
 if a.is_dir() and any(x.is_symlink() for x in a.rglob('*')):raise ValueError('包含符号链接')
 args=pair(p,r,a)
 if r['dir']:args=args[:2]
 def stamp():
  def one(x):
   t=x.stat();return (t.st_size,t.st_mtime_ns,t.st_ctime_ns)
  return {str(x):one(x) for x in ([a,*a.rglob('*')] if a.is_dir() else [a])}
 old=stamp()
 run('check',*args,'--download','--one-way',timeout=86400)
 if old!=stamp():raise ValueError('校验期间有写入，请关闭文件重试')
 # Remove the pin before retiring data. A failed cleanup must never propagate deletes.
 r.update(retired=True);save()
 tmp=S/('released-'+r['id']);a.rename(tmp)
 if tmp.is_dir():shutil.rmtree(tmp)
 else:tmp.unlink()
def restart(clear=False):
 global gateway
 if not (S/'rclone.conf').is_file():return
 if gateway and gateway.poll() is None:
  gateway.terminate();gateway.wait(timeout=25)
 if clear:
  disk['at']=0
  for name in ['vfs','vfsMeta']:
   d=CACHE/name
   if d.is_dir() and not d.is_symlink():shutil.rmtree(d)
 gateway=subprocess.Popen([RC,'serve','webdav',remote(''),'--addr',':8443','--cert',str(S/'cert.pem'),'--key',str(S/'key.pem'),'--htpasswd',str(S/'dav.users'),'--read-only','--vfs-cache-mode','full','--cache-dir',str(CACHE),'--vfs-cache-max-size',str(db['limit'])+'G','--vfs-cache-max-age','24h','--vfs-cache-poll-interval','30s','--rc','--rc-addr','127.0.0.1:5572','--rc-no-auth','--dir-cache-time','2m'])
disk={'at':0,'size':0}
def stats():
 try:
  with urlopen(Request('http://127.0.0.1:5572/vfs/stats',data=b'{}',headers={'Content-Type':'application/json'}),timeout=2) as f:result=json.load(f)['diskCache']
  if time.time()-disk['at']>10:
   total=0
   for parent,dirs,files in os.walk(CACHE):
    for name in files:
     try:
      t=(Path(parent)/name).stat()
      total+=t.st_blocks*512 if hasattr(t,'st_blocks') else t.st_size
     except OSError:pass
   disk.update(at=time.time(),size=total)
  result['allocated']=disk['size']
  return result
 except Exception:return None
def worker():
 global busy
 while not stop:
  if not (S/'rclone.conf').is_file():time.sleep(4);continue
  with lock:
   job=next(((p,r) for p,r in db['pins'].items() if not r.get('retired') and not r.get('error') and (r.get('release') or (not db['paused'] and not r.get('pause') and time.time()-r.get('last',0)>180))),None)
   if job:
    p,r=job;busy=p
  if not job:wake.wait(5);wake.clear();continue
  try:
   if r.get('release'):
    release(p,r)
    with lock:del db['pins'][p];save('已释放 '+p)
   else:
    sync(p,r);save('同步完成 '+p)
  except Exception as e:
   with lock:
    r.update(error=str(e),release=False);save('已暂停 '+p+' '+str(e))
  finally:
   with lock:busy=''
import outbox
edits=outbox.Outbox(sys.modules[__name__])
def action(q):
 with lock:
  op=q['op'];pins=db['pins']
  if op=='clearCache':
   restart(True);save('已清空只读磁盘缓存');return
  if op=='limit':
   v=int(q['value'])
   if not 1<=v<=100:raise ValueError('范围为 1 至 100 GiB')
   db['limit']=v;save('调整缓存为 '+str(v)+' GiB');restart();return
  if op=='pauseAll':db['paused']=not db['paused']
  elif op=='add':
   batch={}
   for x in q['items']:
    p=x['path'];a=path(p)
    if any(outbox.overlaps(p,k) for k in edits.paths()):raise ValueError('该路径有待上传内容')
    with edits.sql:
     for k, in edits.sql.execute('select p from files').fetchall():
      if outbox.overlaps(p,k):edits.sql.execute('delete from files where p=?',(k,))
    if not isinstance(x['dir'],bool):raise ValueError('类型错误')
    for k in [*pins,*batch]:
     u,v=p.casefold()+'/',k.casefold()+'/'
     if u.startswith(v) or v.startswith(u):raise ValueError('与现有规则重叠，请先处理 '+k)
    r=dict(dir=x['dir'],id=uuid.uuid4().hex)
    pair(p,r,a);batch[p]=r
   pins.update(batch)
  else:
   p=q['path'];r=pins[p]
   if p==busy or r.get('retired'):raise ValueError('正在处理或已隔离')
   if op=='pause':r['pause']=not r.get('pause')
   elif op=='now':r.update(error='',pause=False,last=0,release=False)
   elif op=='release':r.update(release=True,error='')
   elif op=='detach':del pins[p]
   else:raise ValueError('未知操作')
  save();wake.set()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,b,typ='application/json',status=200):
  self.send_response(status);self.send_header('Content-Type',typ+'; charset=utf-8')
  if status==401:self.send_header('WWW-Authenticate','Basic realm="OneDrive Hub", charset="UTF-8"')
  self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def auth(self):
  from access import authenticate
  h=self.headers.get('Authorization','')
  if not h.startswith('Basic '):return False
  try:return authenticate(base64.b64decode(h[6:],validate=True))
  except Exception:return False
 def do_GET(self):
  if not self.auth():return self.send(b'Login required',status=401)
  self.send(Path(__file__).with_name('index.html').read_bytes(),'text/html')
 def do_POST(self):
  if self.path=="/edit":return outbox.serve(self,edits)
  if not self.auth():return self.send(b'{}',status=401)
  if self.headers.get('X-Hub')!='1' or self.headers.get('Origin')!='https://'+self.headers.get('Host',''):return self.send(b'{}',status=403)
  try:
   q=json.loads(self.rfile.read(min(100000,int(self.headers['Content-Length']))))
   if q['op']=='list':return self.send(json.dumps(listing(q['path'])).encode())
   if q['op']!='status':action(q)
   cache=stats()
   with lock:self.send(json.dumps(dict(**db,edits=edits.info(),cache=cache,busy=busy,free=shutil.disk_usage(LIVE).free)).encode())
  except Exception as e:self.send(json.dumps({'error':str(e)}).encode(),status=400)
def health():
 while True:
  time.sleep(20)
  with lock:
   if not gateway and (S/'rclone.conf').is_file():restart()
   if gateway and gateway.poll() is not None:
    save('只读网关停止，正在重启');restart()
if __name__=='__main__':
 os.umask(0o077)
 if not (S/'.hub-ready').is_file():sys.exit('Mount or config missing')
 server=ThreadingHTTPServer(('',8444),Handler)
 ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(S/'cert.pem',S/'key.pem')
 server.socket=ctx.wrap_socket(server.socket,server_side=True)
 restart();threading.Thread(target=worker,daemon=True).start()
 threading.Thread(target=health,daemon=True).start()
 threading.Thread(target=edits.loop,daemon=True).start()
 server.serve_forever()

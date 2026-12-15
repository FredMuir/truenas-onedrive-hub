import base64,hashlib,hmac,http.client,json,os,secrets,ssl,threading,time
from pathlib import Path

IP=os.environ.get('NAS_IP','127.0.0.1')
PIN=os.environ.get('NAS_TLS_SHA256','')
policy=Path(os.environ.get('POLICY_DIR','/data/private/hub-auth'))/'login.json'
_lock=threading.Lock()
_cache=(None,0)
_salt=secrets.token_bytes(32)
_fail=[]

def nas_check(password):
    conn=http.client.HTTPSConnection(IP,context=ssl._create_unverified_context(),timeout=8)
    try:
        conn.connect()
        if hashlib.sha256(conn.sock.getpeercert(True)).hexdigest()!=PIN:raise OSError('certificate changed')
        header='Basic '+base64.b64encode(b'admin:'+password).decode()
        conn.request('GET','/api/v2.0/system/version',headers={'Authorization':header})
        r=conn.getresponse()
        if r.status in (401,403):return False
        if r.status!=200:raise OSError('NAS API unavailable')
        return json.loads(r.read(512)).startswith('TrueNAS-')
    finally:conn.close()

def authenticate(raw,system_only=False):
    global _cache
    if not raw.startswith(b'admin:') or not 6<len(raw)<4096:return False
    password=raw[6:]
    with _lock:
        conf=b'{"mode":"nas"}' if system_only else policy.read_bytes()
        fingerprint=hmac.digest(_salt,conf+b'\0'+password,'sha256')
        now=time.monotonic()
        if not system_only and _cache[1]>now and hmac.compare_digest(_cache[0],fingerprint):return True
        _fail[:]=[t for t in _fail if now-t<60]
        if len(_fail)>=6:return False
        settings=json.loads(conf)
        if settings['mode']=='nas':
            ok=nas_check(password)
        elif settings['mode']=='local':
            key=hashlib.pbkdf2_hmac('sha256',password,bytes.fromhex(settings['salt']),600000)
            ok=hmac.compare_digest(key.hex(),settings['hash'])
        else:return False
        if ok and not system_only:_cache=(fingerprint,now+30)
        if not ok:_fail.append(now)
        return ok

def save_policy(password=None):
    settings={'mode':'nas'}
    if password is not None:
        salt=secrets.token_bytes(16)
        settings={'mode':'local','salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',password,salt,600000).hex()}
    tmp=policy.with_name(secrets.token_hex(16)+'.new')
    with tmp.open('x') as f:json.dump(settings,f)
    tmp.replace(policy)

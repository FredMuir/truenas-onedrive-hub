"""Generate TrueNAS Custom App Compose files. No secrets are embedded."""
import argparse
import base64
import gzip
import ipaddress
import json
from pathlib import Path
import re

BASE = Path(__file__).parent / "hub"
VERSION = "1.0.0"
HUB = """## OneDrive Hub · v1.0.0
在 NAS 上选择性双向同步 OneDrive 个人版。常驻文件可通过 NFS 编辑，其他文件通过 WebDAV 只读访问。

### 使用方法
1. 打开「网盘管理」，用 admin 登录。在「云端文件」勾选文件或目录，点「始终保留」。
2. 等「常驻管理」显示已常驻，再从 live 共享编辑。约每 3 分钟检查一次，右键或 ⋯ 可立即同步、暂停和重试。
3. 按需缓存默认 5 GiB。调整或清空会短暂断开 WebDAV。异常请查看「活动记录」。
4. 释放前关闭写入。释放会校验并移除 NAS 副本，停止同步则保留副本。直接删除可能同步到云端。不要释放正在被其他应用使用的目录。

密码管理见 od-hub-admin。请保留两个应用。"""
ADMIN = """## OneDrive Hub Admin · v1.0.0
管理网盘网页 admin 的登录方式。同步、常驻文件和只读缓存由 od-hub 负责。

### 使用方法
1. 点击「修改或重置密码」，核对当前登录模式，输入 TrueNAS 系统 admin 密码。无需旧 Hub 密码。
2. 选择「恢复跟随 TrueNAS 密码」，或展开「改用独立的 Hub 密码」输入两次新密码并保存。
3. 通过「网盘管理」重新登录。跟随模式最多缓存 30 秒，必要时用隐私窗口打开。

不会修改系统、微软或 WebDAV 密码。请勿在应用说明或 YAML 中保存密码。"""

def packed_command(main, files):
    sources = {name:(BASE/name).read_text("utf8") for name in files}
    payload = base64.b64encode(gzip.compress(json.dumps(sources, ensure_ascii=False).encode(), mtime=0)).decode()
    return f"""import base64,json,gzip,pathlib,os
for name,data in json.loads(gzip.decompress(base64.b64decode('{payload}'))).items():
 pathlib.Path('/tmp/'+name).write_text(data,encoding='utf8')
os.execv('/usr/local/bin/python',['python','-u','/tmp/{main}'])"""

def build(ip, dataset, uid, pin):
    ip = str(ipaddress.IPv4Address(ip))
    pin = pin.replace(':','').lower()
    if not re.fullmatch('[0-9a-f]{64}',pin):raise ValueError('Expected SHA-256 fingerprint')
    if not re.fullmatch('[1-9][0-9]*:[1-9][0-9]*',uid):raise ValueError('Use a non-root UID:GID')
    if not re.fullmatch('/mnt/[^:$\n]+/[^:$\n]+',dataset) or '..' in Path(dataset).parts:raise ValueError('Expected a dedicated dataset under /mnt/pool/')
    def service(main,files,ports,volumes,extra):
        return dict(image='python:3.12-alpine',user=uid,entrypoint=['python','-c'],
            command=[packed_command(main,files)],environment=dict(NAS_IP=ip,NAS_TLS_SHA256=pin,PYTHONUTF8='1',**extra),
            ports=[f'{ip}:{port}:{port-10000}' for port in ports],volumes=volumes,
            restart='unless-stopped',init=True,security_opt=['no-new-privileges:true'],cap_drop=['ALL'],
            logging={'options':{'max-size':'5m','max-file':'3'}})
    def bind(path,dest,ro=False):
        return {'type':'bind','source':dataset+path,'target':dest,'read_only':ro,'bind':{'create_host_path':False}}
    portals=[dict(name='网盘管理',host=ip,port=18444,scheme='https',path='/'),
             dict(name='修改或重置密码',host=ip,port=18445,scheme='https',path='/password')]
    binary=dict(image='rclone/rclone:1.76.1',entrypoint=['/bin/sh','-ec'],
        command=['cp /usr/local/bin/rclone /binshare/rc.new && chmod 755 /binshare/rc.new && mv /binshare/rc.new /binshare/rclone'],
        volumes=['binary:/binshare'],restart='no')
    main=service('hub.py',['hub.py','access.py','index.html'],[18444,18443],['binary:/binshare:ro',bind('','/data')],
        dict(RC='/binshare/rclone',HOME='/data/private',TZ='CST-8'))
    main.update(depends_on={'binary':{'condition':'service_completed_successfully'}},stop_grace_period='90s')
    admin=service('manage.py',['manage.py','access.py'],[18445],
        [bind('/private/hub-auth','/policy'),bind('/private/cert.pem','/tls/cert.pem',True),bind('/private/key.pem','/tls/key.pem',True)],
        dict(POLICY_DIR='/policy'))
    return {'od-hub-admin':{'x-notes':ADMIN,'x-portals':list(reversed(portals)),'services':{'settings':admin}},
            'od-hub':{'x-notes':HUB,'x-portals':portals,'services':{'binary':binary,'hub':main},'volumes':{'binary':{}}}}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ['ip','dataset','uid','pin']:p.add_argument('--'+key,required=True)
    args=p.parse_args()
    out=Path('generated')
    out.mkdir(exist_ok=True)
    for name,config in build(**vars(args)).items():
        (out/(name+'.yaml')).write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding='utf8')
        print(out/(name+'.yaml'))

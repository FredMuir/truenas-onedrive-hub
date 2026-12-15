import os,ssl,json
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs
from access import IP,policy,authenticate,save_policy

class UI(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def page(self,msg='',code=200):
        mode='跟随 TrueNAS 管理员密码' if json.loads(policy.read_bytes())['mode']=='nas' else '使用独立密码'
        body=f'''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OneDrive Hub · 密码管理</title>
<style>*{{box-sizing:border-box}}body{{background:#f3f7fb;color:#18324d;font:16px/1.65 system-ui;margin:6vh auto;max-width:570px;padding:16px}}main{{padding:30px;background:white;border:1px solid #dae3ed;border-radius:18px}}a,small{{color:#145bb4}}h1{{font-size:25px}}input,button{{font:inherit;border-radius:9px;border:1px solid #becfe0;padding:9px;width:100%;margin:5px 0 14px}}button{{background:#1058c4;color:white;cursor:pointer}}details{{margin-top:12px}}summary{{cursor:pointer}}strong{{color:#11614f}}</style>
<main><small>OneDrive Hub Admin　/　v1.0.0</small><h1>修改或重置网页密码</h1>
<p>管理网盘网页的 admin 登录方式。即使忘记独立网页密码，也能用 TrueNAS 管理员身份重设。</p>
<p>当前模式　{mode}</p><strong role="status">{msg}</strong>
<details><summary>使用方法　·　如何选择登录模式</summary><ol>
<li>先在下方填写当前 TrueNAS 系统 admin 密码。</li>
<li>希望系统改密后自动生效，点「恢复跟随 TrueNAS 密码」。已通过的验证最多缓存 30 秒。</li>
<li>希望分别管理，展开「改用独立的 Hub 密码」，两次输入新密码并保存。</li>
<li>返回网盘重新登录。如浏览器仍记住旧密码，请打开隐私窗口。</li></ol></details>
<p>只影响 Hub 网页。TrueNAS 系统密码、Ubuntu 和 WebDAV 都保持不变。无需旧 Hub 密码。</p>
<form method="post" action="/password"><label>当前 TrueNAS 系统 admin 密码<input type="password" autocomplete="current-password" name="nas" required></label>
<button name="action" value="nas" formnovalidate>恢复跟随 TrueNAS 密码</button>
<details><summary>改用独立的 Hub 密码</summary><p>此模式下，系统密码的变动不会影响 Hub。</p>
<label>新密码<input type="password" name="new" autocomplete="new-password"></label>
<label>确认新密码<input type="password" name="again" autocomplete="new-password"></label>
<button name="action" value="local">保存独立密码</button></details></form>
<p><a href="https://{IP}:18444/">打开网盘管理</a></p></main></html>'''.encode()
        self.send_response(code)
        self.send_header('Content-Type','text/html;charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; form-action 'self'; frame-ancestors 'none'; style-src 'unsafe-inline'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers();self.wfile.write(body)
    def do_POST(self):
        if self.path!='/password' or self.headers.get('Origin')!='https://'+IP+':18445':return self.send_error(403)
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<16384:return self.send_error(400)
            values=parse_qs(self.rfile.read(size).decode(),keep_blank_values=True,max_num_fields=8)
            action=values['action'][0]
            admin=values['nas'][0].encode()
            if not admin or not authenticate(b'admin:'+admin,True):return self.page('系统密码未通过验证，请核对或稍后再试。',403)
            if action=='nas':save_policy()
            elif action=='local':
                new=values['new'][0]
                if not new.strip() or new!=values['again'][0] or len(new.encode())>1024:return self.page('请填写两次相同的有效密码。',400)
                save_policy(new.encode())
            else:return self.send_error(400)
            self.send_response(303);self.send_header('Location','/done');self.end_headers()
        except (ValueError,KeyError):self.send_error(400)
        except Exception:self.page('暂时不能完成验证，请检查 NAS 连接和证书。',503)
    def do_GET(self):
        self.page('保存成功，请重新登录网盘。' if self.path=='/done' else '')

if __name__=='__main__':
    os.umask(0o077)
    if not policy.exists():save_policy()
    server=ThreadingHTTPServer(('',8445),UI)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain('/tls/cert.pem','/tls/key.pem')
    server.socket=tls.wrap_socket(server.socket,server_side=True)
    server.serve_forever()

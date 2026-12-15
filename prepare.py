"""Prepare a new private bundle on a trusted workstation. Never overwrite a live deployment."""
from pathlib import Path
import argparse
import configparser
import os
import shutil,secrets
import ipaddress
from hub.keys import keys

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--ip',required=True)
    cli.add_argument('--config',required=True,type=Path)
    opts=cli.parse_args()
    ip=str(ipaddress.IPv4Address(opts.ip))
    conf=configparser.RawConfigParser()
    conf.read(opts.config,encoding='utf-8-sig')
    if conf.sections()!=['od'] or conf['od'].get('type')!='onedrive' or not conf['od'].get('token') or conf['od'].get('drive_type')!='personal':
        cli.error('Expected a dedicated rclone config with one personal OneDrive remote named od')
    os.umask(0o077)
    dest=Path('generated/private')
    if dest.exists():
        cli.error('Private bundle already exists. Never replace existing credentials during an upgrade.')
    dest.mkdir(parents=True)
    (_,password)=keys(dest,ip)
    (dest/'hub-auth').mkdir()
    (dest/'edit.key').write_text(secrets.token_urlsafe(48))
    shutil.copyfile(opts.config,dest/'rclone.conf')
    (dest/'.hub-ready').touch()
    print('Store this WebDAV password in a password manager. User: odread')
    print(password)
if __name__=='__main__':
    main()

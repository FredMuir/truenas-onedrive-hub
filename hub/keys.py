import datetime,ipaddress,base64,secrets,hashlib,os
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
def keys(d,ip):
 d.mkdir(exist_ok=True,parents=True)
 k=rsa.generate_private_key(65537,2048)
 t=datetime.datetime.now(datetime.timezone.utc)
 n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,ip)])
 c=x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(t-datetime.timedelta(minutes=5)).not_valid_after(t+datetime.timedelta(days=365)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]),False).sign(k,hashes.SHA256())
 (d/'key.pem').write_bytes(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
 (d/'cert.pem').write_bytes(c.public_bytes(serialization.Encoding.PEM))
 user=secrets.token_urlsafe(21);dav=secrets.token_urlsafe(21)
 (d/'dav.users').write_text('odread:{SHA}'+base64.b64encode(hashlib.sha1(dav.encode()).digest()).decode()+'\n')
 return user,dav

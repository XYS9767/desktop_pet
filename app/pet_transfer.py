"""Single approved file, one successful download, two-minute LAN-only lifetime."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import ipaddress,secrets,threading,time
from urllib.parse import quote
from pathlib import Path
from PySide6.QtNetwork import QNetworkInterface

def lan_addresses():
    out=[]
    for nic in QNetworkInterface.allInterfaces():
        if not nic.flags() & QNetworkInterface.IsUp:continue
        for entry in nic.addressEntries():
            v=entry.ip().toString()
            try:ip=ipaddress.IPv4Address(v)
            except ValueError:continue
            if any(ip in net for net in NETWORKS) and v not in out:out.append(v)
    return out
NETWORKS=tuple(map(ipaddress.ip_network,['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']))
class Transfer:
    def __init__(self,file,address,lifetime=120):
        self.file=Path(file);self.lock=threading.Lock();self.done=False;self.busy=False
        if not self.file.is_file():raise ValueError('请选择一个文件。')
        if not any(ipaddress.ip_address(address) in n for n in NETWORKS):raise ValueError('只支持局域网 IPv4 地址。')
        self.deadline=time.monotonic()+lifetime
        route='/'+secrets.token_urlsafe(32);owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                if not any(ipaddress.ip_address(self.client_address[0]) in n for n in NETWORKS):
                    self.send_error(403);return
                with owner.lock:
                    if self.path!=route or owner.done or owner.busy or time.monotonic()>=owner.deadline:
                        self.send_error(404);return
                    owner.busy=True
                try:
                    self.connection.settimeout(5)
                    with owner.file.open('rb') as f:
                        import os
                        size=os.fstat(f.fileno()).st_size
                        self.send_response(200);self.send_header('Content-Length',str(size))
                        self.send_header('Cache-Control','no-store')
                        self.send_header('Content-Type','application/octet-stream')
                        self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(owner.file.name))
                        self.end_headers()
                        while chunk:=f.read(65536):
                            if owner.done:return
                            self.wfile.write(chunk)
                        self.wfile.flush();owner.done=True
                except OSError:pass
                finally:
                    with owner.lock:owner.busy=False
        self.server=ThreadingHTTPServer((address,0),Handler)
        self.url=f'http://{address}:{self.server.server_port}{route}'
        threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.05},daemon=True).start()
    def close(self):
        self.done=True;self.server.shutdown();self.server.server_close()

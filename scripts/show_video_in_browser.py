import socket, struct, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

class VideoClient:
    def __init__(self, host='localhost', port=8310):
        self.host, self.port = host, port
        self.lock = threading.Lock()
        self.latest = None

    def _recv(self, s, n):
        buf = b''
        while len(buf) < n:
            if not (c := s.recv(min(n - len(buf), 65536))): return None
            buf += c
        return buf

    def run(self):
        while True:
            try:
                s = socket.create_connection((self.host, self.port))
                while True:
                    h = self._recv(s, 5)
                    if not h: break
                    typ, ln = h[0], struct.unpack('>I', h[1:])[0]
                    d = self._recv(s, ln)
                    if not d: break
                    if typ == 1:
                        with self.lock: self.latest = d
            except (ConnectionError, struct.error, OSError) as e:
                print(f'Reconnecting in 2s: {e}')
                time.sleep(2)
            except Exception as e:
                print(f'Error: {e}')
                time.sleep(2)

    def get(self):
        with self.lock: return self.latest


client = VideoClient()
threading.Thread(target=client.run, daemon=True).start()

class MJPEGHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/':
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n<!DOCTYPE html><html><head><meta charset='utf-8'><title>Cam</title><style>body{margin:0;display:flex;justify-content:center;align-items:center;min-height:100vh;background:#111}img{max-width:100%;max-height:100vh}</style></head><body><img src='/stream'></body></html>")
        elif self.path == '/stream':
            self.send_response(200)
            self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            boundary = b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '
            while True:
                f = client.get()
                if f:
                    try:
                        self.wfile.write(boundary)
                        self.wfile.write(str(len(f)).encode() + b'\r\n\r\n')
                        self.wfile.write(f + b'\r\n')
                    except (BrokenPipeError, ConnectionResetError): break
                else: time.sleep(0.03)
        elif self.path == '/snapshot':
            f = client.get()
            if f:
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(f)))
                self.end_headers()
                self.wfile.write(f)
            else: self.send_error(503, 'No frame')
        else: self.send_error(404)

    def log_message(self, fmt, *args):
        if self.path == '/stream': return  # suppress stream noise
        super().log_message(fmt, *args)


server = ThreadingHTTPServer(('0.0.0.0', 8300), MJPEGHandler)
print("http://localhost:8300")
try: server.serve_forever()
except KeyboardInterrupt: server.shutdown()

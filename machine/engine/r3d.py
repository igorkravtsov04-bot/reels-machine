"""r3d.py — headless 3D renderer. render(spec, outdir|None, fps, opaque) yields frames."""
import base64, functools, http.server, threading, pathlib, io, time
from playwright.sync_api import sync_playwright
HERE = pathlib.Path(__file__).resolve().parent
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
class R3D:
    def __enter__(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(HERE)))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.pw = sync_playwright().start()
        self.br = self.pw.chromium.launch(channel="chrome", args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--no-sandbox"])
        self.pg = self.br.new_page(); self.pg.on("pageerror", lambda e: print("JS", e)); self.pg.on("console", lambda m: print("C", m.text) if m.type == "error" else None)
        self.pg.goto(f"http://127.0.0.1:{self.srv.server_port}/index.html"); return self
    def load(self, spec): self.pg.evaluate("s=>initScene(s)", spec); self.spec = spec
    def frame(self, t, opaque=True):
        u = self.pg.evaluate("([t,k,q])=>renderAt(t,k,q)", [t, "image/jpeg" if opaque else "image/png", 0.93]); return base64.b64decode(u.split(",", 1)[1])
    def __exit__(self, *a): self.br.close(); self.pw.stop(); self.srv.shutdown()

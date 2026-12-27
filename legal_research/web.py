"""Local-only dossier download view. Research starts via CLI or MCP."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import html,json,re
from . import core

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host","").split(":")[0] not in {"localhost","127.0.0.1"}:
            self.send_error(403); return
        if self.path=="/":
            rows=[]
            if core.ROOT.exists():
                for p in sorted(core.ROOT.iterdir(),reverse=True):
                    if not re.fullmatch(r"[a-f0-9]{32}",p.name) or not (p/"research.json").is_file(): continue
                    data=json.loads((p/"research.json").read_text(encoding="utf-8"))
                    rows.append(f'<article><h2>{html.escape(data["query"])}</h2><p>{html.escape(data["created_at"])} · {len(data["sources"])} indexed sources</p><a href="/download/{p.name}">Download dossier ZIP</a></article>')
            body=f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TLG Research Dossiers</title><style>body{{font:16px system-ui;background:#f4f1eb;color:#1b271f;max-width:820px;margin:64px auto;padding:0 20px}}h1{{font:42px Georgia}}article{{background:white;border:1px solid #dedbd2;padding:24px;margin:16px 0;border-radius:12px}}a{{display:inline-block;background:#244d3a;color:white;border-radius:8px;padding:12px 18px;text-decoration:none}}h2{{margin:0}}p{{color:#565e56}}</style><h1>Research dossiers</h1><p>Private local evidence bundles. Start a research assignment via the CLI or MCP client.</p>{''.join(rows) or '<p>No research dossiers yet.</p>'}</html>"""
            self.respond(body.encode(),"text/html; charset=utf-8"); return
        m=re.fullmatch(r"/download/([a-f0-9]{32})",self.path)
        if m:
            try: path=Path(core.package(core.locate(m.group(1))))
            except ValueError: self.send_error(404); return
            self.respond(path.read_bytes(),"application/zip",f'attachment; filename="legal-dossier-{m.group(1)}.zip"'); return
        self.send_error(404)
    def respond(self,body,ctype,disposition=None):
        self.send_response(200); self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff")
        if disposition: self.send_header("Content-Disposition",disposition)
        self.end_headers(); self.wfile.write(body)
if __name__=="__main__":
    print("Private dossier browser: http://127.0.0.1:8766")
    ThreadingHTTPServer(("127.0.0.1",8766),Handler).serve_forever()

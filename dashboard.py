"""Read-only local research queue dashboard. No network resources."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from html import escape
import json
from pathlib import Path
from urllib.parse import urlsplit

LABELS={"waiting":"En attente","processing":"Analyse en cours","ready":"Prêt à retourner","sending":"Transmission","delivered":"Retourné au PACS","failed":"Erreur analyse","return_failed":"Erreur retour"}
def page(o):
    jobs=o.list();events=o.events()
    counts={k:sum(j["state"]==k for j in jobs) for k in LABELS}
    def h(x):return escape(str(x if x is not None else "—"))
    def row(j):
        expected=len(json.loads(j["uids"]));received=len(list((o.inbox/j["study"]/j["series"]).glob("*.dcm")))
        outputs=len(json.loads(j["outputs"])) if j["outputs"] else 0
        return f'<tr><td><strong>{h(j["id"][:10])}</strong><small>{h(j["created"])}</small></td><td>{h(j["route"] or j["view"] or "À identifier")}</td><td>{received}/{expected}</td><td><span class="state {h(j["state"])}">{h(LABELS[j["state"]])}</span><small class="error">{h(j["error"] or "")}</small></td><td>{outputs}</td><td>{h(j["elapsed"])} s</td><td>{j["attempts"]} / {j["returns"]}</td></tr>'
    rows="".join(map(row,jobs)) or '<tr><td colspan="7" class="empty">Aucun examen enregistré.</td></tr>'
    history="".join(f'<li><span>{h(e["ts"])}</span><strong>{h(e["job"][:10])}</strong><span>{h(LABELS.get(e["state"],e["state"]))}</span><div>{h(e["msg"])}</div></li>' for e in events[:15]) or "<li>Aucun événement.</li>"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="5"><title>AtlasMedAI Dental | Supervision</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#f4f7fa;color:#182535;font:14px/1.5 system-ui,sans-serif}}header{{background:#0e253b;color:#fff;padding:22px 5%;display:flex;justify-content:space-between;align-items:center}}.brand{{font-size:21px;font-weight:700;letter-spacing:-.6px}}.brand span{{color:#6ee2c3}}header small{{color:#c3d1de}}main{{max-width:1450px;margin:auto;padding:34px 5%}}h1{{font-size:30px;letter-spacing:-1px;margin:0 0 6px}}h2{{font-size:17px;margin:0 0 15px}}p{{color:#64748b;margin:0 0 24px}}.notice{{border:1px solid #f3d494;background:#fff6df;color:#855611;padding:10px 14px;border-radius:8px;margin:0 0 24px}}.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-bottom:25px}}.card,.panel{{background:#fff;border:1px solid #dce5ec;border-radius:12px;box-shadow:0 2px 8px #12263606}}.card{{padding:18px}}.card b{{display:block;font-size:32px;letter-spacing:-1px;margin:6px 0}}.card span{{color:#64748b}}.card.ok b{{color:#057957}}.card.bad b{{color:#b54a3a}}.panel{{padding:20px;margin-bottom:20px}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;text-align:left;min-width:800px}}th{{font-size:12px;color:#64748b;font-weight:600;background:#f7f9fb}}th,td{{padding:12px;border-bottom:1px solid #e7edf1;vertical-align:top}}td small{{display:block;color:#64748b;font-size:11px;max-width:260px;overflow-wrap:anywhere}}td .error{{color:#b54a3a}}.state{{white-space:nowrap;background:#e9eef2;border-radius:6px;padding:4px 8px;font-size:12px;font-weight:600}}.delivered{{background:#d9f5e9;color:#057957}}.failed,.return_failed{{background:#fce6e3;color:#a2392e}}.processing,.sending{{background:#def0ff;color:#175e9b}}.empty{{text-align:center;color:#64748b}}ul{{list-style:none;padding:0;margin:0}}li{{display:grid;grid-template-columns:175px 110px 155px 1fr;gap:12px;border-bottom:1px solid #e7edf1;padding:10px 0}}li span{{color:#64748b;font-size:12px}}footer{{color:#64748b;font-size:12px;text-align:right}}@media(max-width:750px){{.grid{{grid-template-columns:repeat(2,1fr)}}li{{grid-template-columns:1fr 1fr}}header{{gap:12px}}}}
    </style></head><body><header><div class="brand">AtlasMedAI <span>Dental</span><small> / V0.5</small></div><small>Supervision locale · Lecture seule</small></header><main><h1>Suivi des examens</h1><p>File de traitement, exécution des modèles et transmission DICOM.</p><div class="notice">Prototype de recherche — données synthétiques uniquement. Aucune utilisation clinique.</div><div class="grid">
    <div class="card"><span>Examens enregistrés</span><b>{len(jobs)}</b></div><div class="card"><span>En attente / en cours</span><b>{sum(counts[k] for k in ("waiting","processing","ready","sending"))}</b></div><div class="card ok"><span>Retournés au PACS</span><b>{counts["delivered"]}</b></div><div class="card bad"><span>Erreurs à traiter</span><b>{counts["failed"]+counts["return_failed"]}</b></div></div>
    <section class="panel"><h2>Examens</h2><div class="scroll"><table><thead><tr><th>Job / UTC</th><th>Route</th><th>Sources reçues</th><th>Statut</th><th>DICOM générés</th><th>Durée traitement</th><th>Essais / retours</th></tr></thead><tbody>{rows}</tbody></table></div></section>
    <section class="panel"><h2>Journal des événements</h2><ul>{history}</ul></section><footer>Actualisation automatique toutes les 5 secondes · Heure UTC</footer></main></body></html>"""

def start_dashboard(o,port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path=urlsplit(self.path).path
            if path=="/":data=page(o).encode();ctype="text/html; charset=utf-8"
            elif path=="/api/status":
                data=json.dumps({"jobs":o.list(),"events":o.events(),"clinical_use":False}).encode();ctype="application/json"
            else:self.send_error(404);return
            self.send_response(200);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers();self.wfile.write(data)
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    Thread(target=server.serve_forever,daemon=True).start()
    return server

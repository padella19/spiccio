"""Verifica dei calcoli della dashboard con dati di prova e risultati calcolati a mano.
Uso: python3 tests/verifica_calcoli.py  (serve playwright + chromium)
Copia la dashboard in una cartella temporanea senza modalità protetta, carica i dati finti e confronta."""
import json, os, re, shutil, sys, tempfile, threading, http.server, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
for f in ("icons.js", "core.js"): shutil.copy(os.path.join(ROOT, f), tmp)
html = open(os.path.join(ROOT, "dashboard.html"), encoding="utf-8").read()
html = re.sub(r'const SECURE = [^;]+;', 'const SECURE = false;', html, count=1)
html = html.replace('if (L.token && L.gistId && !SECURE) sync(false);', '')
open(os.path.join(tmp, "dashboard.html"), "w", encoding="utf-8").write(html)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp, ))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/dashboard.html"

POS = lambda imp, d, nome: f"Pagam. POS - PAGAMENTO POS {imp} EUR DEL {d} A (ITA) {nome}  CARTA ****1234"
mov = [  # (data, importo, descrizione)
    ("2026-09-01", -25, POS("25,00", "01.09.2026", "BAR SPORT")),            # mese parziale (ago): escluso
    ("2026-09-07", -100, "Addebito SDD BLACK ROCK PAC"),                      # mese parziale: escluso
    ("2026-09-10", 2000, "Bonifico a vostro favore ORD. MYES SRL STIPENDIO SETTEMBRE"),
    ("2026-09-12", -600, "Bonifico MUTUO CASA quota Luca"),
    ("2026-09-15", -50, POS("50,00", "15.09.2026", "ESSELUNGA FELTRE")),
    ("2026-09-20", -30, POS("30,00", "20.09.2026", "TWAIN")),                 # = spesa Spiccio 30,00
    ("2026-09-25", -2, POS("2,00", "25.09.2026", "IL CORTESE")),              # Spiccio dice 2,50: prima contata 2 volte
    ("2026-10-07", -100, "Addebito SDD BLACK ROCK PAC"),                      # PAC = risparmio
    ("2026-10-09", 2000, "Bonifico a vostro favore ORD. MYES SRL STIPENDIO OTTOBRE"),  # arriva il 9: è del mese che apre
    ("2026-10-12", -600, "Bonifico MUTUO CASA quota Luca"),
    ("2026-10-15", -40, POS("40,00", "15.10.2026", "ESSELUNGA FELTRE")),
    ("2026-10-20", 300, "Bonifico a vostro favore RIMBORSO SPESE TRASFERTA"),
    ("2026-11-07", -100, "Addebito SDD BLACK ROCK PAC"),
    ("2026-11-10", 2000, "Bonifico a vostro favore ORD. MYES SRL STIPENDIO NOVEMBRE"),
    ("2026-11-12", -600, "Bonifico MUTUO CASA quota Luca"),
    ("2026-11-20", -35, POS("35,00", "20.11.2026", "PIZZERIA DA GINO")),
    ("2026-11-25", -15, POS("15,00", "25.11.2026", "TABACCHI 12")),           # Spiccio dice 15,40
    ("2026-12-05", -20, POS("20,00", "05.12.2026", "COOP LOMBARDIA")),
]
E = {"mov": [{"id": f"bk_{i}", "conto": "Conto", "data": d + "T12:00:00", "importo": v, "desc": t} for i, (d, v, t) in enumerate(mov)], "conti": {"Conto": {"carta": False}}}
spese = [  # spese segnate a mano in Spiccio
    ("2026-08-01", 5, "bar", "caffè", "Contanti"),
    ("2026-09-20", 30, "aperitivo", "Twain", "Carta principale"),
    ("2026-09-25", 2.5, "bar", "caffè cortese", "Carta principale"),
    ("2026-09-28", 10, "bar", "colazione", "Contanti"),
    ("2026-10-03", 4, "bar", "caffè senza metodo", ""),       # senza metodo e senza movimento in banca: contanti, va contata
    ("2026-11-25", 15.4, "sigarette", "tabacchi", "Carta principale"),
]

ATTESI = {
    "cicli": ["2026-09", "2026-10"],
    "stipendi": 4000, "extra": 0, "uscite": 1036, "risparmio": 200,  # i 300 di rimborso trasferta riducono le uscite
    "oggi_speso": 70.40, "oggi_stipendio": 2000,
}

errori = []
def check(nome, val, att, tol=0.005):
    ok = (val == att) if not isinstance(att, (int, float)) else abs(val - att) <= tol
    print(("OK   " if ok else "ERR  ") + f"{nome}: {val}" + ("" if ok else f"  (atteso {att})"))
    if not ok: errori.append(nome)

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    pg.clock.install(time="2026-12-06T12:00:00")
    pg.on("pageerror", lambda e: errori.append(f"errore JS: {e}") or print("ERR  JS", e))
    pg.route("**/fonts.googleapis.com/**", lambda r: r.abort()); pg.route("**/fonts.gstatic.com/**", lambda r: r.abort())
    pg.goto(URL)
    pg.evaluate("""([E, spese]) => {
      const S = Core.defaults();
      S.fisse = [{ id: "f_mutuo", nome: "Mutuo", importo: 600, giorno: 12 }, { id: "f_pac", nome: "PAC BlackRock", importo: 100, giorno: 7, pac: true }];
      S.spese = spese.map(([d, imp, cat, nota, metodo], i) => ({ id: "sp" + i, ts: d + "T10:00:00", importo: imp, cat, nota, metodo, tipo: "spesa", u: 1 }));
      localStorage.setItem("spiccio.data.v1", JSON.stringify(S));
      localStorage.setItem("spiccio.local.v1", JSON.stringify({ token: "x", gistId: "y" }));
      localStorage.setItem("spiccio.estratti.v1", JSON.stringify(E));
    }""", [E, spese])
    if os.environ.get("TEMA"): pg.evaluate("localStorage.setItem('spiccio.dash.pref', JSON.stringify({ tema: 'scuro' }))")
    pg.goto(URL + "?t=1#anni"); pg.wait_for_timeout(1500)
    r = pg.evaluate("""() => { const D = window.__spiccioDash, fl = D.flusso(), V = fl.voci, sum = t => V.filter(v => v.tipo === t).reduce((a, v) => a + v.imp, 0);
      const stip = V.filter(v => v.tipo === "entrata" && v.grp === "Stipendio").reduce((a, v) => a + v.imp, 0);
      const KO = D.KV(), q = KO.quadroMese();
      return { cicli: fl.cicli, stip, extra: sum("entrata") - stip, usc: sum("uscita"), risp: sum("risparmio"), speso: q.speso, stipOggi: q.stip, riep: D.riepilogoPerClaude() }; }""")
    check("mesi completi", r["cicli"], ATTESI["cicli"])
    check("stipendi", r["stip"], ATTESI["stipendi"])
    check("entrate extra", r["extra"], ATTESI["extra"])
    check("uscite", r["usc"], ATTESI["uscite"])
    check("messo da parte (PAC)", r["risp"], ATTESI["risparmio"])
    check("Oggi: già speso", r["speso"], ATTESI["oggi_speso"])
    check("Oggi: stipendio", r["stipOggi"], ATTESI["oggi_stipendio"])
    riga = next((l for l in r["riep"].splitlines() if l.startswith("2026 |")), "")
    check("riepilogo: media uscite al mese", "518 €/mese" in riga, True)
    print("\n" + r["riep"])
    for v in ("oggi", "anni", "estratti", "stipendio", "obiettivi", "controllo", "budget"):
        pg.goto(URL + f"?t={v}#{v}"); pg.wait_for_timeout(1200)
        pg.screenshot(path=os.path.join(tempfile.gettempdir(), f"verifica_{v}.png"), full_page=True)
    b.close()
srv.shutdown()
print("\n" + ("TUTTO OK" if not errori else f"{len(errori)} ERRORI: {errori}"))
sys.exit(1 if errori else 0)

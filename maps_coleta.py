"""Coleta fichas completas do Google Maps numa janela minimizada do Chromium/Brave (CDP).

Nao toca na aba do WhatsApp. Abre uma janela separada, coleta e fecha ao terminar.
Uso: python3 maps_coleta.py <slug> [<slug> ...] [--refazer]
Entrada/Saida: leads/maps_full/<slug>.json (com campo maps_url).
"""
import json
import os
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

BASE = Path(__file__).resolve().parent
FULL = BASE / "leads" / "maps_full"
PORT = int(os.environ.get("CDP_PORT", "9222"))


class Aba:
    """Janela propria, minimizada e em segundo plano no navegador CDP (nao rouba foco)."""

    def __init__(self):
        ver = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version"))
        self.bws = connect(ver["webSocketDebuggerUrl"], max_size=50_000_000)
        self.bi = 0
        self.tid = self._b("Target.createTarget", url="about:blank", newWindow=True, background=True)["targetId"]
        try:
            win = self._b("Browser.getWindowForTarget", targetId=self.tid)["windowId"]
            self._b("Browser.setWindowBounds", windowId=win, bounds={"windowState": "minimized"})
        except Exception as e:
            print("aviso: nao minimizou:", e, flush=True)
        self.t = {"id": self.tid}
        self.ws = connect(f"ws://127.0.0.1:{PORT}/devtools/page/{self.tid}", max_size=50_000_000)
        self.i = 0
        for m, kw in (
            ("Emulation.setFocusEmulationEnabled", {"enabled": True}),
            ("Page.setWebLifecycleState", {"state": "active"}),
            ("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False}),
        ):
            try:
                self.cmd(m, **kw)
            except Exception as e:
                print("aviso:", m, e, flush=True)

    def _b(self, m, **p):
        self.bi += 1
        self.bws.send(json.dumps({"id": self.bi, "method": m, "params": p}))
        while True:
            r = json.loads(self.bws.recv(timeout=60))
            if r.get("id") == self.bi:
                if "error" in r:
                    raise RuntimeError(r["error"])
                return r.get("result", {})

    def cmd(self, m, **p):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": m, "params": p}))
        while True:
            r = json.loads(self.ws.recv(timeout=60))
            if r.get("id") == self.i:
                if "error" in r:
                    raise RuntimeError(r["error"])
                return r.get("result", {})

    def js(self, e):
        r = self.cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def ir(self, url, espera=6):
        self.cmd("Page.navigate", url="about:blank")
        time.sleep(0.5)
        self.cmd("Page.navigate", url=url)
        time.sleep(espera)

    def fechar(self):
        try:
            self.ws.close()
            self._b("Target.closeTarget", targetId=self.tid)
        finally:
            self.bws.close()


ROLAR = r"""(()=>{const r=[...document.querySelectorAll('div.jftiEf')].pop(); if(!r) return 0; r.scrollIntoView();
let p=r.parentElement; while(p&&!(p.scrollHeight>p.clientHeight+10&&getComputedStyle(p).overflowY!='visible')) p=p.parentElement;
if(p) p.scrollTop=p.scrollHeight; return document.querySelectorAll('div.jftiEf').length})()"""

EXPANDIR = "(()=>{const b=[...document.querySelectorAll('button.w8nwRe')];b.forEach(x=>x.click());return b.length})()"

LER_AVAL = r"""(()=>{
return [...document.querySelectorAll('div.jftiEf')].map(r=>({autor:(r.querySelector('.d4r55')||{}).innerText||'',
 nota:parseInt(((r.querySelector('span.kvMYJc')||{getAttribute:()=>''}).getAttribute('aria-label')||'0')),
 data:(r.querySelector('.rsqaWe')||{}).innerText||'', texto:((r.querySelector('span.wiI7pd')||{}).innerText||'').trim(),
 resposta_dono:((r.querySelector('.CDe7pd .wiI7pd')||{}).innerText||'').trim()}))})()"""

LER_SOBRE = r"""(()=>{const q=s=>document.querySelector(s);
const h=[...document.querySelectorAll('table.eK4R0e tr')].map(tr=>tr.innerText.replace(/\s+/g,' ').trim());
const ig=[...document.querySelectorAll('a[href*="instagram.com"]')].map(a=>a.href)[0]||'';
const serv=[...document.querySelectorAll('div[aria-label*="Serviços"] [role=listitem], .gSkmPd')].map(e=>e.innerText.replace(/\n/g,' · ').trim()).filter(Boolean);
const capa=(q('button.aoRNLd img')||{}).src||'';
const fn=(q('div.F7nice')||{}).innerText||'';const m=fn.match(/([\d,]+)\s*\(([\d.]+)\)/);
const total=m?parseInt(m[2].replace(/\./g,'')):0, nota=m?parseFloat(m[1].replace(',','.')):0;
return {horarios:h, instagram:ig, servicos:serv, capa, total, nota};})()"""

LER_FOTOS = r"""(()=>{const urls=new Set();
document.querySelectorAll('div.aHpZye [style*="googleusercontent"], div.aHpZye[style*="googleusercontent"], a.OKAoZd div.U39Pmb').forEach(d=>{const m=(d.style.backgroundImage||'').match(/url\("?(.*?)"?\)/); if(m&&m[1].includes('googleusercontent')) urls.add(m[1]);});
return [...urls];})()"""


def bairro_do_endereco(end, cidade):
    for parte in end.split(" - "):
        m = re.match(r"\s*(.+?),\s*" + re.escape(cidade) + r"\s*$", parte.strip()) if cidade else None
        if m:
            return m.group(1).strip()
    return ""


def alta(u):
    return u.split("=")[0] + "=w1600" if "googleusercontent" in u else u


def coletar(a, d, *, max_rolagens=80, preservar_texto=False):
    a.ir(d["maps_url"], 8)
    sobre = a.js(LER_SOBRE) or {}
    for _ in range(4):
        if len(sobre.get("horarios") or []) >= 7:
            break
        time.sleep(2)
        sobre = a.js(LER_SOBRE) or sobre
    a.js("(()=>{const b=[...document.querySelectorAll('button[role=tab]')].find(b=>/Avalia/.test(b.getAttribute('aria-label')||''));b&&b.click()})()")
    time.sleep(4)
    for _ in range(3):
        a.js("(()=>{const c=document.querySelector('div.m6QErb.DxyBCb');c&&(c.scrollTop=c.scrollHeight)})()")
        time.sleep(2)
    ult, parado = 0, 0
    for _ in range(max_rolagens):
        n = a.js(ROLAR) or 0
        time.sleep(1.3)
        parado = parado + 1 if n == ult else 0
        ult = n
        if parado >= 4:
            break
    for _ in range(3):
        if not a.js(EXPANDIR):
            break
        time.sleep(1.5)
    aval = a.js(LER_AVAL) or []
    if not preservar_texto:
        for r in aval:
            r["texto"] = r["texto"].rstrip(" …").strip()
    a.ir(d["maps_url"], 7)
    abas = a.js("[...document.querySelectorAll('button.K4UgGe')].map(b=>(b.getAttribute('aria-label')||b.innerText).trim())") or []
    dono = next((x for x in abas if "propriet" in x.lower()), None)
    if dono:
        a.js("(()=>{const b=[...document.querySelectorAll('button.K4UgGe')].find(b=>/propriet/i.test(b.getAttribute('aria-label')||''));b&&b.click()})()")
        time.sleep(6)
        for _ in range(8):
            a.js("(()=>{const t=[...document.querySelectorAll('div.aHpZye')].pop(); t&&t.scrollIntoView()})()")
            time.sleep(1.2)
    fotos = [alta(u) for u in (a.js(LER_FOTOS) or [])] if dono else []
    return sobre, aval, fotos, abas


def main():
    if len(sys.argv) < 2 or "-h" in sys.argv or "--help" in sys.argv:
        print("Uso: python3 maps_coleta.py <slug> [<slug> ...] [--refazer]")
        return
    a = Aba()
    try:
        for slug in [x for x in sys.argv[1:] if not x.startswith("--")]:
            p = FULL / f"{slug}.json"
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("maps_completo") and "--refazer" not in sys.argv:
                continue
            try:
                sobre, aval, fotos, abas = coletar(a, d)
            except Exception as e:
                print(f"{slug}: ERRO {e}", flush=True)
                continue
            d["avaliacoes"] = aval
            d["fotos_dono_urls"] = list(dict.fromkeys(fotos))
            if sobre.get("horarios"):
                d["horarios"] = [
                    re.sub(r"^([a-zçá-]+)(?=\d|Fechado|Aberto)", r"\1: ", re.sub(r"[\ue000-\uf8ff]", "", h)).strip()
                    for h in sobre["horarios"]
                ]
                d["horarios"] = [re.sub(r"(\d{2}:\d{2})(?=\d{2}:\d{2})", r"\1, ", h) for h in d["horarios"]]
            d["instagram"] = sobre.get("instagram") or d.get("instagram", "")
            d["servicos"] = sobre.get("servicos") or d.get("servicos", [])
            d["capa_url"] = alta(sobre.get("capa", ""))
            d["abas_fotos"] = abas
            if sobre.get("total"):
                d["num_avaliacoes"] = sobre["total"]
            if sobre.get("nota"):
                d["nota"] = sobre["nota"]
            d["bairro"] = bairro_do_endereco(d.get("endereco", ""), d.get("cidade", "")) or d.get("bairro", "")
            esperado = d.get("num_avaliacoes") or 0
            ok_aval = len(aval) >= min(0.8 * esperado, 100) if esperado else True
            ok_foto = bool(d["fotos_dono_urls"]) or not any("propriet" in x.lower() for x in abas)
            d["maps_completo"] = bool(ok_aval and ok_foto)
            p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            com_texto = sum(1 for r in aval if r["texto"])
            print(f"{slug}: {len(aval)} avaliacoes ({com_texto} com texto), {len(d['fotos_dono_urls'])} fotos do dono", flush=True)
            time.sleep(random.uniform(5, 12))
    finally:
        a.fechar()


if __name__ == "__main__":
    main()

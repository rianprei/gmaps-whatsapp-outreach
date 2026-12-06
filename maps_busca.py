"""Busca no Google Maps (via CDP, janela minimizada) negocios locais sem site proprio.

Filtra por minimo de avaliacoes, nota >= 4.5 (configuravel), ausencia de site proprio
e telefone celular brasileiro (55 + DDD + 9XXXXXXXX).
Saida: leads/_busca.jsonl e leads/candidatos.json.

Uso:
  python3 maps_busca.py 100 "barbearia Centro" "restaurante Bairro"
"""
import argparse
import json
import re
import time
import urllib.parse
from pathlib import Path

from maps_coleta import Aba

BASE = Path(__file__).resolve().parent
OUT = BASE / "leads"

CARDS = r"""(()=>{const f=document.querySelector('div[role=feed]');if(!f)return [];
return [...f.querySelectorAll('a.hfpxzc')].map(a=>{const c=a.parentElement;const t=c.innerText||'';
const m=t.match(/(\d,\d)\s*\(([\d.]+)\)/);
const site=[...c.querySelectorAll('a')].some(x=>/site/i.test((x.getAttribute('aria-label')||'')+(x.getAttribute('data-value')||'')));
return {nome:a.getAttribute('aria-label'),url:a.href.split('?')[0],nota:m?+m[1].replace(',','.'):0,n:m?+m[2].replace(/\./g,''):0,site_card:site,patrocinado:/Patrocinado/.test(t)}})})()"""

PLACE = r"""(()=>{const g=s=>document.querySelector(s);
const tel=g('button[data-item-id^="phone:tel:"]');const site=g('a[data-item-id=authority]');
const r=(g('div.F7nice')||{}).innerText||'';const m=r.match(/([\d,]+)\s*\(([\d.]+)\)/);
const links=[...document.querySelectorAll('a[href^="http"]')].map(a=>a.href).filter(h=>!/google\.|gstatic|ggpht|googleusercontent/.test(h)).slice(0,15);
return {telefone:tel?tel.getAttribute('data-item-id').replace('phone:tel:',''):null,site:site?site.href:null,
categoria:(g('button.DkEaL')||{}).innerText||null,endereco:(g('button[data-item-id=address]')||{}).innerText||null,
nota:m?+m[1].replace(',','.'):0,n:m?+m[2].replace(/\./g,''):0,links}})()"""


def wa_de(tel):
    d = re.sub(r"\D", "", tel or "")
    if d.startswith("0"):
        d = d.lstrip("0")
    if d.startswith("55"):
        d = d[2:]
    return "55" + d if len(d) == 11 and d[2] == "9" else None


def main():
    ap = argparse.ArgumentParser(description="Busca negocios no Google Maps sem site proprio.")
    ap.add_argument("min_avaliacoes", type=int, help="Minimo de avaliacoes no Google")
    ap.add_argument("buscas", nargs="+", help="Termos de busca (ex: 'barbearia Centro')")
    ap.add_argument("--nota-min", type=float, default=4.5, help="Nota minima (padrao: 4.5)")
    ap.add_argument("--rolagens", type=int, default=15, help="Rolagens da lista por busca (padrao: 15)")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    cand_p = OUT / "candidatos.json"
    busca_p = OUT / "_busca.jsonl"
    cand = json.loads(cand_p.read_text(encoding="utf-8")) if cand_p.exists() else {}
    vistos = {json.loads(l)["url"] for l in busca_p.read_text(encoding="utf-8").splitlines() if l.strip()} if busca_p.exists() else set()

    a = Aba()
    try:
        for q in args.buscas:
            a.ir("https://www.google.com/maps/search/" + urllib.parse.quote(q) + "?hl=pt-BR", 7)
            for _ in range(args.rolagens):
                a.js("(()=>{const f=document.querySelector('div[role=feed]');f&&f.scrollBy(0,5000)})()")
                time.sleep(1.8)
            cards = a.js(CARDS) or []
            novos = list({c["url"]: c for c in cards if c["url"] not in vistos}.values())
            with busca_p.open("a", encoding="utf-8") as f:
                for c in novos:
                    c["busca"] = q
                    f.write(json.dumps(c, ensure_ascii=False) + "\n")
                    vistos.add(c["url"])
            alvo = [
                c for c in novos
                if c["n"] >= args.min_avaliacoes and c["nota"] >= args.nota_min and not c["site_card"] and not c["patrocinado"]
            ]
            print(f"{q}: {len(cards)} cards, {len(alvo)} candidatos sem site", flush=True)
            for c in alvo:
                a.ir(c["url"] + "?hl=pt-BR", 7)
                p = a.js(PLACE) or {}
                w = wa_de(p.get("telefone"))
                site = p.get("site") or ""
                real = site and not re.search(r"wa\.me|whatsapp|instagram|facebook", site)
                ok = (not real) and bool(w)
                cand[c["url"]] = {**c, **p, "whatsapp": w, "valido": ok}
                cand_p.write_text(json.dumps(cand, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"  {'OK ' if ok else '-- '}{c['nome']} {p.get('nota')} ({p.get('n')}) site={p.get('site')} tel={p.get('telefone')}", flush=True)
                time.sleep(3)
    finally:
        a.fechar()


if __name__ == "__main__":
    main()

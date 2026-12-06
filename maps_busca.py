"""Busca no Google Maps (via CDP, janela minimizada) negocios locais sem site ou com site quebrado.

Filtra por minimo de avaliacoes, nota >= 4.5 (configuravel), ausencia de site proprio
(ou site fora do ar/expirado) e celular brasileiro (55 + DDD + 9XXXXXXXX),
incluindo WhatsApp secundario divulgado em links wa.me/ ou api.whatsapp.com.
Saida: leads/_busca.jsonl e leads/candidatos.json.

Uso:
  python3 maps_busca.py 100 "barbearia Centro" "restaurante Bairro" [--so-sem-site]
"""
import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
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

REDE_SOCIAL = re.compile(r"wa\.me|whatsapp|instagram|facebook|linktr\.ee|bio\.link|g\.page", re.I)
EXPIRADO = re.compile(r"domain.{0,20}expired|dom[ií]nio.{0,20}expirad|account suspended|conta suspensa|this domain is for sale", re.I)


def wa_de(tel):
    d = re.sub(r"\D", "", tel or "")
    if d.startswith("0"):
        d = d.lstrip("0")
    if d.startswith("55"):
        d = d[2:]
    return "55" + d if len(d) == 11 and d[2] == "9" else None


def wa_dos_links(links):
    achados = []
    for u in links or []:
        m = re.search(r"(?:wa\.me/|api\.whatsapp\.com/send\?[^#]*phone=)(\+?\d{10,15})", u or "", re.I)
        if m:
            w = wa_de(m.group(1))
            if w and w not in achados:
                achados.append(w)
    return achados


def testar_site(url, timeout=6):
    if not url:
        return "sem_site"
    if REDE_SOCIAL.search(url):
        return "rede_social"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code = getattr(r, "status", 200)
            body = r.read(16384).decode("utf-8", errors="ignore")
            if code in (404, 410) or code >= 500:
                return f"quebrado_{code}"
            if EXPIRADO.search(body):
                return "quebrado_expirado"
            return "ok"
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            return f"inconclusivo_{e.code}"
        if e.code in (404, 410) or e.code >= 500:
            return f"quebrado_{e.code}"
        return f"inconclusivo_{e.code}"
    except Exception as e:
        return f"quebrado_{type(e).__name__}"


def main():
    ap = argparse.ArgumentParser(description="Busca negocios no Google Maps sem site ou com site quebrado.")
    ap.add_argument("min_avaliacoes", type=int, help="Minimo de avaliacoes no Google")
    ap.add_argument("buscas", nargs="+", help="Termos de busca (ex: 'barbearia Centro')")
    ap.add_argument("--nota-min", type=float, default=4.5, help="Nota minima (padrao: 4.5)")
    ap.add_argument("--rolagens", type=int, default=15, help="Rolagens da lista por busca (padrao: 15)")
    ap.add_argument("--so-sem-site", action="store_true", help="Pula cards com botao Site (modo rapido)")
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
                if c["n"] >= args.min_avaliacoes and c["nota"] >= args.nota_min and not c["patrocinado"] and (not args.so_sem_site or not c["site_card"])
            ]
            print(f"{q}: {len(cards)} cards, {len(alvo)} para conferir", flush=True)
            for c in alvo:
                a.ir(c["url"] + "?hl=pt-BR", 7)
                p = a.js(PLACE) or {}
                w_tel = wa_de(p.get("telefone"))
                w_links = wa_dos_links(p.get("links"))
                w = w_tel or (w_links[0] if w_links else None)
                w_extra = [x for x in w_links if x != w]
                st_site = testar_site(p.get("site") or "")
                ok = (st_site in ("sem_site", "rede_social") or st_site.startswith("quebrado_")) and bool(w)
                cand[c["url"]] = {**c, **p, "whatsapp": w, "whatsapp_extra": w_extra, "site_status": st_site, "valido": ok}
                cand_p.write_text(json.dumps(cand, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"  {'OK ' if ok else '-- '}{c['nome']} {p.get('nota')} ({p.get('n')}) site={st_site} tel={p.get('telefone')} extra={w_extra}", flush=True)
                time.sleep(3)
    finally:
        a.fechar()


if __name__ == "__main__":
    main()

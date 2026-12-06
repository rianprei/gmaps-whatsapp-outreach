"""Envia mensagens da fila (msgs/fila.csv) via WhatsApp Web (CDP) com limite diario.

Uso:
  python3 enviar.py --max 20 --min-intervalo 1080 --max-intervalo 1440 --ate-hora 19 --limite-dia 20
Regras: so status=pendente; pula optout (msgs/optout.txt); registra tudo em msgs/envios.jsonl.
"""
import argparse
import csv
import json
import random
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

from cdp import Tab
from trava import trava

BASE = Path(__file__).resolve().parent
FILA = BASE / "msgs" / "fila.csv"
LOG = BASE / "msgs" / "envios.jsonl"
OPTOUT = BASE / "msgs" / "optout.txt"


def ler_fila():
    with FILA.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def salvar_fila(rows):
    with FILA.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def log(**kw):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    kw["ts"] = datetime.now().isoformat(timespec="seconds")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")


def enviados_hoje(caminho=LOG):
    if not caminho.exists():
        return 0
    hoje = datetime.now().date().isoformat()
    total = 0
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if not linha.strip():
            continue
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        st = d.get("status") or d.get("resultado")
        if st == "enviado" and str(d.get("ts", "")).startswith(hoje) and d.get("msg", "msg1") != "resposta":
            total += 1
    return total


def esperar(t, expr, timeout):
    fim = time.time() + timeout
    while time.time() < fim:
        try:
            v = t.js(expr)
            if v:
                return v
        except Exception:
            pass
        time.sleep(1)
    return None


ESTADO = r"""(()=>{
const txt=document.body.innerText||'';
if(/inválido|invalid/i.test(txt) && document.querySelector('[role=dialog],[data-animate-modal-popup]')) return 'invalido';
const box=document.querySelector('footer div[contenteditable=true]');
if(box && box.innerText.trim().length>20) return 'pronto';
return '';})()"""

CLICAR_ENVIAR = r"""(()=>{
const b=document.querySelector('footer button[aria-label="Enviar"],footer button[aria-label="Send"],footer span[data-icon="send"],footer span[data-icon="wds-ic-send-filled"]');
if(!b) return false; (b.closest('button')||b).click(); return true;})()"""

ENVIADO = r"""(()=>{
const box=document.querySelector('footer div[contenteditable=true]');
return !!box && box.innerText.trim()==='';})()"""


def enviar(t, numero, texto):
    url = f"https://web.whatsapp.com/send?phone={numero}&text={urllib.parse.quote(texto)}"
    t.cmd("Page.navigate", url=url)
    time.sleep(6)
    st = esperar(t, ESTADO, 60)
    if st == "invalido":
        return "invalido"
    if st != "pronto":
        return "timeout"
    time.sleep(1.5)
    if not t.js(CLICAR_ENVIAR):
        return "sem_botao"
    return "enviado" if esperar(t, ENVIADO, 15) else "nao_confirmado"


def main():
    ap = argparse.ArgumentParser(description="Envia mensagens espacadas via WhatsApp Web (CDP).")
    ap.add_argument("--max", type=int, default=20, help="Maximo nesta execucao (padrao: 20)")
    ap.add_argument("--min-intervalo", type=int, default=1080, help="Intervalo minimo em segundos (padrao: 1080 = 18 min)")
    ap.add_argument("--max-intervalo", type=int, default=1440, help="Intervalo maximo em segundos (padrao: 1440 = 24 min)")
    ap.add_argument("--ate-hora", type=int, default=19, help="Hora de corte local (padrao: 19)")
    ap.add_argument("--limite-dia", type=int, default=20, help="Teto total de novos contatos no dia (padrao: 20)")
    a = ap.parse_args()

    ja = enviados_hoje()
    a.max = max(0, min(a.max, a.limite_dia - ja))
    print(f"ja enviados hoje: {ja}; vou enviar no maximo {a.max}", flush=True)
    if a.max == 0:
        return
    optout = set(OPTOUT.read_text(encoding="utf-8").split()) if OPTOUT.exists() else set()
    feitos = 0
    for r in ler_fila():
        if feitos >= a.max or datetime.now().hour >= a.ate_hora:
            break
        if r["status"] != "pendente" or r["whatsapp"] in optout:
            continue
        with trava():
            t = Tab()
            try:
                res = enviar(t, r["whatsapp"], r["msg1"])
            finally:
                t.close()
        rows = ler_fila()
        for x in rows:
            if x["whatsapp"] == r["whatsapp"]:
                x["status"] = res if res != "enviado" else "msg1_enviada"
        salvar_fila(rows)
        log(whatsapp=r["whatsapp"], nome=r["nome"], etapa="msg1", resultado=res)
        print(datetime.now().strftime("%H:%M:%S"), res, r["nome"], flush=True)
        if res == "enviado":
            feitos += 1
            if feitos < a.max:
                time.sleep(random.randint(a.min_intervalo, a.max_intervalo))
        else:
            time.sleep(10)
    print("total enviados:", feitos, flush=True)


if __name__ == "__main__":
    main()

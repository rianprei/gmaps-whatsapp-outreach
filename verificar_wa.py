"""Verifica via WhatsApp Web (CDP) quais numeros possuem conta registrada no WhatsApp.

Uso:
  python3 verificar_wa.py 5500900000001 5500900000002
  python3 verificar_wa.py --arquivo numeros.txt
"""
import argparse
import json
import re
from pathlib import Path

from cdp import Tab
from trava import trava


def checar(t, numero):
    digits = re.sub(r"\D", "", numero)
    expr = (
        f'(async()=>{{const W=require("WAWebWidFactory").createWid({json.dumps(digits + "@c.us")});'
        'const r=await require("WAWebQueryExistsJob").queryWidExists(W);'
        'return Boolean(r&&r.wid);})()'
    )
    return bool(t.js(expr))


def main():
    ap = argparse.ArgumentParser(description="Valida se numeros existem no WhatsApp Web.")
    ap.add_argument("numeros", nargs="*", help="Numeros no formato DDI+DDD+numero (ex: 5500900000001)")
    ap.add_argument("--arquivo", type=Path, help="Arquivo com um numero por linha")
    args = ap.parse_args()

    lista = list(args.numeros)
    if args.arquivo:
        lista.extend(l.strip() for l in args.arquivo.read_text(encoding="utf-8").splitlines() if l.strip())
    if not lista:
        ap.error("informe ao menos um numero ou --arquivo")

    with trava():
        t = Tab()
        try:
            for num in lista:
                try:
                    ok = checar(t, num)
                    print(f"{num}\t{'OK' if ok else 'NAO_EXISTE'}", flush=True)
                except Exception as e:
                    print(f"{num}\tERRO\t{str(e).splitlines()[0]}", flush=True)
        finally:
            t.close()


if __name__ == "__main__":
    main()

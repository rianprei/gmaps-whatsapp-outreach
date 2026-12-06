"""Envia uma mensagem aprovada para um unico numero via WhatsApp Web (CDP).

Uso:
  python3 enviar_um.py <numero_55...> <arquivo_texto> <slug> [--resposta]
Registra em msgs/envios.jsonl e atualiza msgs/fila.csv quando existir.
"""
import csv
import json
import sys
from pathlib import Path

from cdp import Tab
from enviar import FILA, LOG, enviar, log
from trava import trava


def ja_enviado(numero):
    if not LOG.exists():
        return False
    for linha in LOG.read_text(encoding="utf-8").splitlines():
        if not linha.strip():
            continue
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        num = d.get("numero") or d.get("whatsapp")
        st = d.get("status") or d.get("resultado")
        if num == numero and st == "enviado" and d.get("msg", "msg1") != "resposta":
            return True
    return False


def main():
    if len(sys.argv) < 4 or "-h" in sys.argv or "--help" in sys.argv:
        print("Uso: python3 enviar_um.py <numero_55...> <arquivo_texto> <slug> [--resposta]")
        return
    numero, arquivo, slug = sys.argv[1], sys.argv[2], sys.argv[3]
    resposta = "--resposta" in sys.argv
    if not resposta and ja_enviado(numero):
        print("ja_enviado")
        return
    texto = Path(arquivo).read_text(encoding="utf-8").strip()
    with trava():
        t = Tab()
        try:
            st = enviar(t, numero, texto)
        finally:
            t.close()
    log(slug=slug, numero=numero, status=st, msg="resposta" if resposta else "msg1", texto=texto)
    print(st)
    if st == "enviado" and FILA.exists():
        with FILA.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        campos = list(rows[0].keys()) if rows else []
        for r in rows:
            if r.get("whatsapp") == numero:
                r["status"] = "msg1_enviada"
        if rows:
            with FILA.open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=campos)
                w.writeheader()
                w.writerows(rows)


if __name__ == "__main__":
    main()

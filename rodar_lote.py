"""Executor automatico de lote diario (ate 20 envios/dia por padrao).

Le um arquivo TSV (slug<TAB>numero<TAB>nome) e um .txt individual por lead (<msgs-dir>/<slug>.txt).
Mantem espacamento aleatorio (18-24 min por padrao), respeita horario de corte (19h) e
deduplica contra msgs/envios.jsonl.

Uso:
  python3 rodar_lote.py --lista msgs/lote/_lista.tsv --msgs-dir msgs/lote
"""
import argparse
import os
import random
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from enviar import enviados_hoje

BASE = Path(__file__).resolve().parent
PORT = int(os.environ.get("CDP_PORT", "9222"))


def main():
    ap = argparse.ArgumentParser(description="Roda um lote diario de envios espacados no WhatsApp Web.")
    ap.add_argument("--lista", type=Path, required=True, help="TSV com colunas: slug, numero, nome")
    ap.add_argument("--msgs-dir", type=Path, required=True, help="Pasta com os arquivos <slug>.txt")
    ap.add_argument("--log", type=Path, help="Arquivo de log (padrao: <msgs-dir>/envio.log)")
    ap.add_argument("--limite-dia", type=int, default=20, help="Limite diario de novos contatos (padrao: 20)")
    ap.add_argument("--min-intervalo", type=int, default=1080, help="Espera minima em segundos (padrao: 1080)")
    ap.add_argument("--max-intervalo", type=int, default=1440, help="Espera maxima em segundos (padrao: 1440)")
    ap.add_argument("--ate-hora", type=int, default=19, help="Hora de corte local (padrao: 19)")
    ap.add_argument("--pular-espera-inicial", action="store_true", help="Envia o primeiro item imediatamente")
    args = ap.parse_args()

    logf = args.log or (args.msgs_dir / "envio.log")
    logf.parent.mkdir(parents=True, exist_ok=True)

    def reg(msg):
        line = f"{datetime.now().strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        with logf.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    rows = [l.split("\t") for l in args.lista.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    for idx, cols in enumerate(rows):
        slug, num = cols[0].strip(), cols[1].strip()
        if idx > 0 or not args.pular_espera_inicial:
            wait = random.randint(args.min_intervalo, args.max_intervalo)
            reg(f"AGUARDANDO {wait}s antes de {slug}")
            time.sleep(wait)
        if datetime.now().hour >= args.ate_hora:
            reg(f"PAROU: passou das {args.ate_hora}h")
            break
        if enviados_hoje() >= args.limite_dia:
            reg(f"PAROU: limite diario ({args.limite_dia}) atingido")
            break
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=5).read()
        except Exception as e:
            reg(f"PAROU: CDP {PORT} indisponivel ({e})")
            break
        txt_file = args.msgs_dir / f"{slug}.txt"
        if not txt_file.exists():
            reg(f"PULOU: arquivo ausente {txt_file}")
            continue
        r = subprocess.run(
            [sys.executable, str(BASE / "enviar_um.py"), num, str(txt_file), slug],
            cwd=str(BASE),
            capture_output=True,
            text=True,
        )
        out = (r.stdout or "").strip() or (r.stderr or "").strip()
        reg(f"{slug} ({num}): rc={r.returncode} out={out}")

    reg("LOTE_CONCLUIDO")


if __name__ == "__main__":
    main()

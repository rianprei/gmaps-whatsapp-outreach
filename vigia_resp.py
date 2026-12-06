"""Monitora respostas de leads pela colecao interna de chats do WhatsApp Web (CDP).

Imprime "RESPOSTA: {...}" a cada mensagem nova de um numero presente em msgs/envios.jsonl
e "DONO: {...}" quando ha nova mensagem no chat consigo mesmo (self-chat).
Salva estado em msgs/vigia_estado.json para retomar sem perder mensagens entre reinicios.

Uso:
  python3 vigia_resp.py 10 12 [--inicio] [--um] [--prefixo-ignorar "[AUTO]"]
"""
import argparse
import json
import time
from pathlib import Path

from cdp import Tab

BASE = Path(__file__).resolve().parent
ENVIOS = BASE / "msgs" / "envios.jsonl"
ESTADO = BASE / "msgs" / "vigia_estado.json"

LER = r"""(()=>{const C=require("WAWebCollections");let me=null,ml=null;try{const U=require("WAWebUserPrefsMeUser");me=U.getMaybeMePnUser().user;ml=(U.getMaybeMeLidUser()||{}).user}catch(e){}
return C.Chat.getModelsArray().filter(c=>!c.isGroup).map(c=>{const m=c.msgs&&c.msgs.last();
const pn=(c.contact&&c.contact.phoneNumber&&c.contact.phoneNumber.user)||c.id.user;
return {pn,eu:(!!me&&pn===me)||(!!ml&&c.id.user===ml),nome:c.formattedTitle,unread:c.unreadCount,mid:m?m.id.id:null,deles:m?(!m.id.fromMe&&["chat","ptt","audio","image","video","document","sticker","vcard","location"].includes(m.type)):false,
tipo:m?m.type:null,texto:m?((m.type==='chat'?m.body:m.caption)||'').slice(0,400):'',
dur:m&&m.duration?+m.duration:null,t:m?m.t:0}})})()"""


def leads():
    out = {}
    if not ENVIOS.exists():
        return out
    for linha in ENVIOS.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        st = d.get("status") or d.get("resultado")
        num = d.get("numero") or d.get("whatsapp")
        if st == "enviado" and num:
            out[str(num)[-8:]] = {"slug": d.get("slug") or d.get("nome") or num, "numero": num}
    return out


def _safe(obj):
    return json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace").decode("utf-8")


def main():
    ap = argparse.ArgumentParser(description="Monitora respostas novas no WhatsApp Web.")
    ap.add_argument("passo", type=int, help="Intervalo entre leituras em segundos")
    ap.add_argument("horas", type=float, help="Duracao maxima em horas")
    ap.add_argument("--inicio", action="store_true", help="Na 1a leitura, reporta leads cuja ultima msg e deles")
    ap.add_argument("--um", action="store_true", help="Sai assim que detectar o primeiro evento")
    ap.add_argument("--prefixo-ignorar", default="[AUTO]", help="Ignora mensagens proprias no self-chat com este prefixo")
    args = ap.parse_args()

    vistos = None
    dono = None
    tvistos = {}
    eventos = 0
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    if ESTADO.exists():
        e = json.loads(ESTADO.read_text(encoding="utf-8"))
        vistos, dono = e.get("vistos"), e.get("dono")
        tvistos.update(e.get("tvistos") or {})

    fim = time.time() + args.horas * 3600
    t = None
    while t is None:
        try:
            t = Tab()
        except SystemExit as e:
            print(time.strftime("%H:%M:%S"), "sem_aba", str(e)[:80], flush=True)
            time.sleep(30)

    ultimo_vivo = 0
    while time.time() < fim:
        try:
            chats = t.js(LER) or []
        except Exception as e:
            print(time.strftime("%H:%M:%S"), "falha_leitura", str(e).splitlines()[0][:100], flush=True)
            time.sleep(args.passo)
            try:
                t = Tab()
            except SystemExit:
                pass
            continue

        L = leads()
        atual = {}
        for c in chats:
            if c.get("eu"):
                if dono is not None and c["mid"] and c["mid"] != dono and not (c.get("texto") or "").startswith(args.prefixo_ignorar):
                    print(time.strftime("%H:%M:%S"), "DONO:", _safe(c), flush=True)
                    eventos += 1
                dono = c["mid"] or dono
                continue
            lead = L.get(str(c["pn"])[-8:])
            if lead:
                atual[lead["slug"]] = (c, lead)

        if vistos is None:
            vistos = {s: c["mid"] for s, (c, _) in atual.items()}
            tvistos.update({s: c["t"] for s, (c, _) in atual.items()})
            if args.inicio:
                for c, lead in atual.values():
                    if c["deles"]:
                        eventos += 1
                        print(time.strftime("%H:%M:%S"), "RESPOSTA:", _safe({**c, **lead}), flush=True)
        else:
            for s, (c, lead) in atual.items():
                if c["mid"] and c["mid"] != vistos.get(s) and c["t"] > tvistos.get(s, 0):
                    vistos[s] = c["mid"]
                    tvistos[s] = c["t"]
                    if c["deles"]:
                        eventos += 1
                        print(time.strftime("%H:%M:%S"), "RESPOSTA:", _safe({**c, **lead}), flush=True)

        ESTADO.write_text(json.dumps({"vistos": vistos, "dono": dono, "tvistos": tvistos}), encoding="utf-8")
        if args.um and eventos:
            return
        if time.time() - ultimo_vivo > 600:
            ultimo_vivo = time.time()
            print(time.strftime("%H:%M:%S"), "vivo:", len(chats), "chats,", len(atual), "leads", flush=True)
        time.sleep(args.passo)


if __name__ == "__main__":
    main()

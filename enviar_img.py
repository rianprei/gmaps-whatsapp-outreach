"""Envia uma imagem (ex.: print da previa) com legenda curta via WhatsApp Web (CDP).

Usa trava exclusiva (trava.py), deduplica contra msgs/envios.jsonl e registra o envio.
Uso:
  python3 enviar_img.py <numero_55...> <imagem.jpg> <arquivo_legenda.txt> <slug> [--resposta] [--dry-run]
"""
import argparse
import json
import time
from pathlib import Path

from cdp import Tab
from enviar import esperar, log
from enviar_um import ja_enviado
from trava import trava

CHAT_PRONTO = r"""(()=>{
const txt=document.body.innerText||'';
if(/inválido|invalid/i.test(txt) && document.querySelector('[role=dialog],[data-animate-modal-popup]')) return 'invalido';
const box=document.querySelector('footer div[contenteditable=true]');
return box ? 'pronto' : '';})()"""

ABRIR_ANEXO = r"""(()=>{
const b=document.querySelector('footer button[aria-label*="Anex"],footer button[aria-label*="Attach"],footer span[data-icon="plus"],footer span[data-icon="plus-rounded"],footer span[data-icon="clip"]');
if(!b) return false; (b.closest('button')||b).click(); return true;})()"""

PREVIEW_PRONTO = r"""(()=>{
const send=document.querySelector('div[role="button"][aria-label="Enviar"],button[aria-label="Enviar"],div[role="button"][aria-label="Send"],button[aria-label="Send"],span[data-icon="send"],span[data-icon="wds-ic-send-filled"]');
const cap=document.querySelector('div[contenteditable="true"][aria-label*="legenda" i],div[contenteditable="true"][aria-label*="caption" i],div[contenteditable="true"][aria-placeholder*="legenda" i],div[contenteditable="true"][aria-placeholder*="mensagem" i]');
return (send && !send.closest('footer')) ? (cap ? 'cap' : 'send') : '';})()"""

ENVIAR_PREVIEW = r"""(()=>{
const list=[...document.querySelectorAll('div[role="button"][aria-label="Enviar"],button[aria-label="Enviar"],div[role="button"][aria-label="Send"],button[aria-label="Send"],span[data-icon="send"],span[data-icon="wds-ic-send-filled"]')].filter(el=>!el.closest('footer'));
const b=list.pop();
if(!b) return false; (b.closest('button,[role="button"]')||b).click(); return true;})()"""


def enviar_imagem(t, numero, img_path, legenda):
    img_abs = str(Path(img_path).resolve())
    t.cmd("Page.navigate", url=f"https://web.whatsapp.com/send?phone={numero}")
    time.sleep(6)
    st = esperar(t, CHAT_PRONTO, 60)
    if st == "invalido":
        return "invalido"
    if st != "pronto":
        return "timeout_chat"

    t.js(ABRIR_ANEXO)
    time.sleep(1.2)
    t.cmd("DOM.enable")
    doc = t.cmd("DOM.getDocument", depth=-1)["root"]["nodeId"]
    q = t.cmd("DOM.querySelector", nodeId=doc, selector='input[type="file"][accept*="image"]')
    nid = q.get("nodeId", 0)
    if not nid:
        return "sem_input_img"
    t.cmd("DOM.setFileInputFiles", nodeId=nid, files=[img_abs])

    pv = esperar(t, PREVIEW_PRONTO, 20)
    if not pv:
        return "timeout_preview"
    time.sleep(1.0)

    if legenda:
        ok_focus = t.js(
            r"""(()=>{const el=document.querySelector('div[contenteditable="true"][aria-label*="legenda" i],div[contenteditable="true"][aria-label*="caption" i],div[contenteditable="true"][aria-placeholder*="legenda" i],div[contenteditable="true"][aria-placeholder*="mensagem" i]');
            if(!el) return false; el.focus(); return true;})()"""
        )
        if not ok_focus:
            return "sem_campo_legenda"
        t.cmd("Input.insertText", text=legenda)
        time.sleep(0.8)

    if not t.js(ENVIAR_PREVIEW):
        return "sem_botao_enviar"
    time.sleep(2.5)
    saiu = esperar(t, r"""!document.querySelector('div[aria-label*="legenda" i],div[aria-label*="caption" i]')""", 15)
    return "enviado" if saiu is not None else "enviado_nao_confirmado"


def main():
    ap = argparse.ArgumentParser(description="Envia imagem com legenda via WhatsApp Web (CDP).")
    ap.add_argument("numero")
    ap.add_argument("imagem", type=Path)
    ap.add_argument("legenda", type=Path)
    ap.add_argument("slug")
    ap.add_argument("--resposta", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not args.imagem.is_file():
        raise SystemExit(f"imagem nao encontrada: {args.imagem}")
    if not args.legenda.is_file():
        raise SystemExit(f"legenda nao encontrada: {args.legenda}")
    texto = args.legenda.read_text(encoding="utf-8").strip()
    if not args.resposta and ja_enviado(args.numero):
        print("ja_enviado")
        return
    if args.dry_run:
        print(json.dumps({"dry_run": True, "slug": args.slug, "numero": args.numero, "imagem": str(args.imagem), "bytes": args.imagem.stat().st_size, "legenda": texto}, ensure_ascii=False))
        return

    with trava():
        t = Tab()
        try:
            st = enviar_imagem(t, args.numero, args.imagem, texto)
        finally:
            t.close()
    log(slug=args.slug, numero=args.numero, status=st, msg="resposta" if args.resposta else "msg1_img", imagem=args.imagem.name, texto=texto)
    print(st)


if __name__ == "__main__":
    main()

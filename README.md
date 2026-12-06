# gmaps-whatsapp-outreach

Scripts locais em Python para buscar negocios no Google Maps sem site proprio, validar numeros no WhatsApp Web, disparar ate **20 mensagens/dia** com espacamento aleatorio (18 a 24 min) e monitorar respostas — tudo pela sessao logada do seu navegador via Chrome DevTools Protocol (CDP), sem API paga e sem servidor externo.

## Arquitetura

- `cdp.py` — cliente CDP minimo (`127.0.0.1:9222`, configuravel via `CDP_PORT`).
- `trava.py` — trava de arquivo (`fcntl.flock`) para impedir concorrencia na aba do WhatsApp.
- `maps_busca.py` — busca negocios no Google Maps (janela minimizada) filtrando nota minima, minimo de avaliacoes, ausencia de site proprio e celular brasileiro (`55 + DDD + 9XXXXXXXX`).
- `maps_coleta.py` — coleta ficha detalhada (horarios, avaliacoes, fotos do proprietario, Instagram) a partir de `leads/maps_full/<slug>.json`.
- `verificar_wa.py` — consulta `WAWebQueryExistsJob.queryWidExists` antes do disparo para pular numeros sem WhatsApp.
- `enviar_um.py` — envia uma mensagem para um numero, deduplica contra `msgs/envios.jsonl` e registra o resultado.
- `enviar.py` — dispara a partir de `msgs/fila.csv` respeitando `optout.txt`, janela horaria e limite diario.
- `rodar_lote.py` — dispara um lote diario a partir de `_lista.tsv` + arquivos `<slug>.txt` individuais (padrao: **20/dia**, intervalo **1080–1440 s**, corte **19h**).
- `vigia_resp.py` — acompanha respostas novas em `WAWebCollections.Chat` com estado persistido (`msgs/vigia_estado.json`) e protecao contra surrogates UTF-8.

## Requisitos

- Python 3.10+ (Linux/macOS com `fcntl`)
- Navegador Chromium/Brave iniciado com `--remote-debugging-port=9222` e aba `https://web.whatsapp.com/` logada
- Dependencia unica:

```bash
pip install -r requirements.txt
```

## Subir o navegador com CDP

```bash
brave --remote-debugging-port=9222
```

(Se usar outra porta, exporte `CDP_PORT=9223`.)

## Fluxo de uso

### 1. Buscar negocios no Google Maps

```bash
python3 maps_busca.py 100 "barbearia Centro" "restaurante Bairro" --nota-min 4.5
```

Gera `leads/_busca.jsonl` e `leads/candidatos.json` (ignorados pelo `.gitignore`).

### 2. Validar quais numeros tem WhatsApp

```bash
python3 verificar_wa.py 5500900000001 5500900000002
```

### 3. Enviar lote automatico (20 msg/dia)

**Opcao A — TSV + `.txt` por negocio (`rodar_lote.py`):**

Copie `exemplos/lote.tsv.example` para `msgs/lote/_lista.tsv` e crie `msgs/lote/<slug>.txt` (veja `exemplos/exemplo-negocio.txt`).

```bash
python3 -u rodar_lote.py \
  --lista msgs/lote/_lista.tsv \
  --msgs-dir msgs/lote \
  --limite-dia 20 \
  --min-intervalo 1080 \
  --max-intervalo 1440 \
  --ate-hora 19 \
  --pular-espera-inicial
```

**Opcao B — CSV unico (`enviar.py`):**

Copie `exemplos/fila.csv.example` para `msgs/fila.csv` e `exemplos/optout.txt.example` para `msgs/optout.txt`.

```bash
python3 -u enviar.py \
  --max 20 \
  --min-intervalo 1080 \
  --max-intervalo 1440 \
  --ate-hora 19 \
  --limite-dia 20
```

### 4. Monitorar respostas

```bash
python3 -u vigia_resp.py 10 12 --um
```

## Boas praticas e avisos

- Nenhum numero real, lead ou log e versionado (`msgs/`, `leads/`, `*.jsonl`, `*.log` estao no `.gitignore`).
- Respeite pedidos de remocao (`msgs/optout.txt`), horarios comerciais, a LGPD e os termos de uso das plataformas.
- Seletores internos do WhatsApp Web e Google Maps podem mudar com atualizacoes das paginas.
- O envio em abas em segundo plano pode sofrer throttling em navegadores com economia agressiva de energia; `Page.navigate` acorda a aba no momento do disparo.

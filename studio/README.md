# ALL WIN STUDIO

Plataforma particular de edição automática de vídeos. Você envia pelo iPhone a sua gravação e um vídeo de referência, o estúdio estuda o estilo da referência, escuta a sua fala e devolve o vídeo editado naquele padrão, pronto para salvar no rolo da câmera.

Tudo roda na nuvem. O notebook pode ficar desligado.

## 1. O que existia no ambiente

Inspeção feita em 17/12/2026:

| Recurso | Situação |
| --- | --- |
| Repositório `allwin` | Público, com GitHub Pages ligado. Ótimo para páginas, inadequado para processar vídeo. |
| Google Cloud (gcloud) | Ferramenta instalada, sem conta conectada. Nenhum projeto acessível. |
| AWS | Chaves de ambiente presentes, mas inválidas (recusadas pela AWS). Nenhuma conta utilizável. |
| ffmpeg 6.1 com libass, zscale e tonemap | Disponível. É o motor de corte, cor, legenda e som. |
| Python 3, Node, Chromium | Disponíveis para desenvolver e testar. |
| Conectores (Lovable, Drive etc.) | Existem, mas consomem créditos e não renderizam vídeo pesado. Não foram usados. |

Conclusão: não há nenhuma nuvem contratada e pronta para receber o estúdio. Nada foi contratado nem instalado com custo. O código está pronto para subir no provedor que você autorizar.

## 2. Arquitetura escolhida

Um único serviço, simples de manter, que faz tudo:

```
iPhone (Safari / ícone na tela inicial)
   │  envio em partes de 8 MB, com nova tentativa automática
   ▼
ALL WIN STUDIO  (um container)
   ├─ Interface web (HTML/CSS/JS, sem build)
   ├─ API FastAPI  (acesso por código, envios, edições, download)
   ├─ Fila em SQLite + trabalhador dedicado
   └─ Pipeline de edição
        ├─ ffprobe/ffmpeg   leitura, análise visual, cortes, cor, legenda, som
        ├─ faster-whisper   escuta da fala, palavra por palavra (roda no próprio servidor)
        └─ Claude (opcional) olhar de diretora sobre os quadros da referência
   ▼
Disco do servidor (/data)  +  bucket R2/S3 opcional para guardar resultados
```

Por que assim:

* **Mais econômico**: a escuta da fala roda dentro do servidor com faster-whisper, sem pagar por minuto de áudio. A análise visual principal é matemática (ffmpeg), sem custo extra. A IA de visão é opcional e custa centavos por vídeo.
* **Mais simples**: um container, um volume de disco, uma URL. Sem filas externas, sem banco pago.
* **Escalável quando precisar**: o mesmo container sobe em Google Cloud Run, Fly.io, Railway ou num servidor próprio. Quando o volume crescer, separamos o trabalhador em Cloud Run Jobs ou Modal (com GPU) sem reescrever o pipeline.

## 3. Como cada vídeo é processado

1. **Envio**: o iPhone manda cada vídeo em partes de 8 MB. Se a conexão oscilar, a parte é reenviada. O servidor confere se o arquivo chegou inteiro e se é um vídeo legível (MOV/HEVC do iPhone incluso, inclusive HDR).
2. **Estudando a referência**:
   * detecção de cortes de cena: cortes por minuto e duração mediana de cada plano (o ritmo);
   * formato (9:16, 4:5, 1:1, 16:9);
   * luz, contraste, saturação e temperatura de cor, medidos em quadros espalhados;
   * proporção de silêncio no áudio (edição com respiro ou sem pausa nenhuma);
   * oito quadros-chave, usados pela IA de visão quando ligada.
3. **Ouvindo sua fala**: o áudio é escutado pelo faster-whisper com marcação de tempo de cada palavra, em português. Não depende de legenda nenhuma no arquivo. Em paralelo, a detecção de silêncio calibrada pelo volume médio da sua voz marca onde há pausas.
4. **Desenhando a edição**: nasce um plano com ritmo, zoom, enquadramento, legendas e cor.
   * Sem IA: o plano vem direto das medições.
   * Com IA (Claude): ela vê os quadros da referência e do original, lê as medições, a transcrição e suas instruções, e devolve o plano refinado, inclusive onde está seu rosto para o recorte vertical não cortar a cabeça.
   * Suas instruções sempre vencem: "sem legenda", "legenda dourada", "mais dinâmico", "preto e branco", "manter pausas", "formato Reels" e outras são aplicadas por último.
5. **Montando os cortes**: silêncios longos e hesitações ("hum", "é...") saem. A fala é fatiada no ritmo da referência e os planos alternam enquadramento aberto e fechado (o famoso *punch in*), o que dá vida a vídeos de fala.
6. **Efeitos sonoros**: o estúdio escuta a referência procurando vush nas trocas de cena, pops quando algo aparece e rajadas de teclado. Se encontrar, ou se você pedir ("som de teclado", "vush nos cortes", "pop quando o texto aparece", "sem efeitos"), ele coloca os mesmos tipos de som no seu vídeo. Com som de teclado, a legenda surge palavra por palavra, como se estivesse sendo digitada. Todos os sons são criados pelo próprio estúdio, então não há direito autoral envolvido. Música de fundo fica de fora por escolha.
7. **Cor, legenda e som**: correção de cor para aproximar da referência, legendas animadas com a palavra falada em destaque, som limpo e nivelado em -14 LUFS (padrão de Instagram e TikTok). Sai um MP4 H.264 1080p pronto para postar, a capa e um arquivo .srt.
8. **Resultado**: aparece no app com player, botão **Salvar no iPhone** (abre a folha de compartilhamento com a opção Salvar Vídeo) e download do arquivo.

Tempo esperado num servidor de 4 vCPU: um vídeo de 1 minuto fica pronto em 2 a 4 minutos.

## 4. Custos potenciais

Valores aproximados de dezembro de 2026. Confirme o preço na página de cada provedor antes de contratar.

| Item | Opção econômica | Custo estimado |
| --- | --- | --- |
| Servidor | Hetzner CX32 (4 vCPU, 8 GB, 80 GB) | cerca de € 7 a 9 por mês, fixo |
| Servidor, alternativa por uso | Google Cloud Run com CPU sempre alocada durante a edição | centavos por vídeo; cota grátis mensal cobre uso leve |
| Escuta da fala | faster-whisper no próprio servidor | zero por minuto |
| IA de visão (opcional) | Claude Opus 5.5, cerca de 10 mil tokens de entrada e 2 a 4 mil de saída por vídeo | cerca de US$ 0,05 a 0,15 por vídeo |
| Armazenamento extra (opcional) | Cloudflare R2 | 10 GB grátis, depois cerca de US$ 0,015 por GB ao mês, sem taxa de download |
| Domínio (opcional) | studio.seudominio.com | o que você já paga pelo domínio |

Cenário típico, 60 vídeos por mês com IA ligada: perto de **€ 8 de servidor + US$ 6 de IA**.

Sem IA ligada, o custo é só o servidor.

## 5. Publicar

### Opção gratuita: Oracle Cloud Always Free

Passo a passo pelo iPhone em [`deploy/oracle/COMO_PUBLICAR.md`](deploy/oracle/COMO_PUBLICAR.md). A máquina é criada com o roteiro [`deploy/oracle/instalar.sh`](deploy/oracle/instalar.sh), que instala tudo sozinho, cria o endereço com HTTPS e liga a atualização automática.

### Hugging Face Spaces (exige assinatura PRO)

Desde 2026 o Hugging Face cobra a assinatura PRO para espaços Docker. O botão de publicação continua disponível na aba Actions, para quem assinar. Passo a passo em [`deploy/huggingface/COMO_PUBLICAR.md`](deploy/huggingface/COMO_PUBLICAR.md).

### Opção paga e mais rápida: servidor próprio com HTTPS automático

1. Contrate um servidor Ubuntu com 4 vCPU e 8 GB (Hetzner, DigitalOcean, Contabo).
2. Aponte um subdomínio (ex.: `studio.seudominio.com`) para o IP do servidor.
3. No servidor:
   ```bash
   git clone https://github.com/oliveiraribeiromariaclara861-alt/allwin.git
   cd allwin/studio
   cp .env.example .env    # edite ACCESS_CODE e SECRET_KEY
   STUDIO_DOMAIN=studio.seudominio.com docker compose up -d --build
   ```
4. No iPhone, abra o endereço no Safari, toque em Compartilhar e depois em **Adicionar à Tela de Início**.

### Opção por uso: Google Cloud Run

```bash
gcloud run deploy allwin-studio --source . --region southamerica-east1 \
  --cpu 4 --memory 8Gi --no-cpu-throttling --min-instances 0 --max-instances 1 \
  --timeout 3600 --set-env-vars ACCESS_CODE=...,SECRET_KEY=...
```

Observação: no Cloud Run o disco é temporário. Para guardar os resultados entre reinícios, configure `S3_BUCKET` apontando para um bucket R2 ou GCS (modo S3).

### Rodar localmente para testar

```bash
cd studio
pip install -r requirements.txt
DATA_DIR=./data ACCESS_CODE=teste uvicorn app.main:app --reload --port 8000
```

## 6. Variáveis de ambiente

| Variável | Para quê |
| --- | --- |
| `ACCESS_CODE` | Código que você digita para entrar. Obrigatório em produção. |
| `SECRET_KEY` | Assina o acesso salvo no iPhone (gere com `openssl rand -hex 32`). |
| `ANTHROPIC_API_KEY` | Liga a IA de visão. Opcional. |
| `WHISPER_MODEL` | `small` (padrão, leve) ou `medium` (mais preciso, pede mais RAM). |
| `WHISPER_LANGUAGE` | `pt` por padrão. Vazio para detectar sozinho. |
| `RETENTION_DAYS` | Depois de quantos dias os vídeos são apagados do servidor (padrão 10). |
| `S3_BUCKET`, `S3_ENDPOINT` | Guardar resultados num bucket R2/S3. Opcional. |

## 7. Estrutura

```
studio/
├─ app/
│  ├─ main.py        API, acesso, envios, entrega dos vídeos
│  ├─ jobs.py        fila em SQLite, trabalhador e limpeza automática
│  ├─ pipeline.py    o caminho completo de uma edição
│  ├─ media.py       ffprobe/ffmpeg: leitura, cortes de cena, cor, silêncio, quadros
│  ├─ transcribe.py  escuta da fala com faster-whisper
│  ├─ plan.py        o plano de edição, leitura matemática e instruções
│  ├─ ai.py          olhar de diretora com Claude (opcional)
│  ├─ edit.py        cortes, planos, zoom e legendas animadas
│  ├─ sfx.py         efeitos sonoros: escuta na referência, síntese e mixagem
│  ├─ render.py      renderização final
│  └─ storage.py     disco local e bucket opcional
├─ web/              interface para iPhone
├─ Dockerfile
└─ docker-compose.yml
```

## 8. Próximos passos sugeridos

* Detecção de rosto para enquadramento automático mesmo sem IA.
* Trilha sonora de fundo com volume que abaixa sozinho quando você fala.
* B-roll: inserir imagens e textos de apoio nos momentos certos da fala.
* Biblioteca de estilos salvos ("meu estilo Reels", "meu estilo aula") para reutilizar sem enviar referência.
* Trabalhador com GPU (Modal ou Cloud Run GPU) para o modelo de escuta `large-v3` quando o volume crescer.

# 🤖 JARVIS pessoal

Meu assistente pessoal inspirado no JARVIS do Homem de Ferro. É **um só, com a
mesma memória no iPhone, no PC e na Alexa**: o que eu conto para um, os outros
lembram. Ele mexe na agenda e nas tarefas, pesquisa, faz o briefing do dia com um
orbe animado no monitor e continua funcionando **com o PC desligado**.

> ✅ Etapas 1, 2, 3 e 5 concluídas. Agora vem a publicação (vídeo e post).
> Veja o [roadmap](#-roadmap).

## 🧱 Construído sobre o OpenJarvis

Este projeto usa o [OpenJarvis](https://github.com/open-jarvis/OpenJarvis)
(licença Apache 2.0) como base. O OpenJarvis é usado como **dependência**:
não está copiado neste repositório, é instalado à parte. Todo o crédito pelo
OpenJarvis é dos seus autores.

| Do OpenJarvis | Feito por mim |
|---|---|
| Motor de IA, agentes e ferramentas | Configuração para o meu PC e minha rotina |
| Comando de briefing (`jarvis digest`) | JARVIS Hub: servidor FastAPI próprio que usa o OpenJarvis como biblioteca |
| Conectores de dados | Persona em português e briefing com notícias da Agência Brasil e do Tecnoblog |
| | Tela em tela cheia com orbe animado, cenas de clima (mapa de satélite), agenda, e-mail e notícias (`hub/`) |
| | Agenda do Google via iCal, caixa de e-mail do Gmail (somente leitura) e voz local com Whisper |
| | Skill "Alexa, pede pro Jarvis…" rodando na **Vercel** (grátis), com **Gemini** nas perguntas livres (`alexa_nuvem/`, `api/`) |
| | Ponte nuvem → PC: com o PC ligado, a Alexa acende a cena certa no monitor |
| | Cérebro único com memória em PostgreSQL, coordenador e especialistas (`cerebro/`) |
| | App para iPhone (PWA), com voz, login por código e Atalho da Siri (`public/`) |
| | "Hey Jarvis" no PC, processado localmente, e comandos do computador |

## 🏗️ Arquitetura

```
 iPhone (app PWA, Siri) ─► api/jarvis.py ─┐ login por aparelho
 PC ("Hey Jarvis", tela) ─► api/jarvis.py ─┤
 Alexa (Echo Spot) ──────► api/alexa.py ──┤ assinatura da Amazon
                                          ▼
                            cerebro/nucleo.py  (coordenador)
                   regras primeiro; se precisar, Gemini com ferramentas
                                          │
        ┌───────────┬──────────┬──────────┼───────────┬────────────┐
     agenda      e-mail     tarefas    pesquisa      dia        memória
     Google      Gmail      Notion     notícias e    clima e    PostgreSQL
     Agenda     (leitura)              Wikipédia     manchetes  (Neon)

 Sem internet, o PC responde com a IA local (Ollama, qwen3.5:2b).
 Com o PC ligado, a Alexa também acende a cena no monitor (ngrok ─► /ponte).
```

- **PC desligado:** a Alexa responde sozinha, da nuvem (inclusive o briefing do "bom dia").
- **PC ligado:** ela também acende a cena no monitor, e o "bom dia" começa o briefing na tela.
- **Princípio do projeto:** fato com número, data ou horário vem dos dados, nunca da IA.
  Se só a IA entendeu a data de um compromisso, ele confere comigo antes de marcar.

### Segurança

- Apagar, concluir ou esquecer algo só depois do meu "sim", no mesmo aparelho, em até 5 minutos.
- Texto de e-mail ou de site só é lido por uma chamada da IA **sem ferramentas**: se um
  e-mail disser "apague a agenda", não há o que obedecer (*prompt injection*).
- Cada aparelho tem a própria chave, que eu posso revogar. O banco guarda só o hash.
  O iPhone usa um cookie `HttpOnly`; o Atalho da Siri só pode conversar.
- "Abre X" só abre o que já está no Menu Iniciar, e só falando no próprio PC.

## ▶️ Como rodar

### No PC (tela do JARVIS)

1. Instale o OpenJarvis e o Ollama (ver *Meu ambiente*).
2. Copie `Personas/jarvis-br.md` para `~/.openjarvis/prompts/personas/` e use as
   configurações de `config/` em `~/.openjarvis/`.
3. Dê dois cliques em `scripts/instalar-dependencias.bat`.
4. Crie em `~/.openjarvis/connectors/` (arquivos com segredos, **nunca** vão para o Git):
   - `weather.json`: `{"api_key": "...", "location": "Porto Alegre,BR"}` (OpenWeatherMap, grátis)
   - `agenda.json`: `{"ics_url": "..."}` (Google Agenda → *Endereço secreto no formato iCal*)
   - `email.json`: `scripts/configurar-email.bat` (senha de app do Gmail)
5. Dê dois cliques em `scripts/iniciar-jarvis.bat`. A tela abre em tela cheia.

### Na nuvem (Alexa)

Passo a passo em [`alexa_nuvem/README.md`](alexa_nuvem/README.md). Resumindo:
chave grátis do Gemini (`scripts/configurar-gemini.bat`), projeto na Vercel
ligado a este repositório e a variável `JARVIS_SEGREDOS` (gerada por
`scripts/empacotar-alexa-nuvem.bat`). A cada `git push`, a Vercel publica sozinha.

### Agente pessoal (memória, iPhone e "Hey Jarvis")

`scripts/etapa5.bat` instala, configura, testa e publica, parando só para criar o
banco no Neon, dar acesso à agenda e colar as chaves na Vercel. Testes do cérebro:
`scripts/testar_etapa5.py`, com um PostgreSQL vazio na variável `JARVIS_BANCO_TESTE`.

## 🗺️ Roadmap

- [x] **Etapa 1: Instalar.** OpenJarvis rodando no Windows com modelo local
- [x] **Etapa 2: Aparência.** Tela cheia com orbe, cards de clima, agenda e notícias, e briefing falado em português
- [x] **Etapa 3: Alexa.** Skill no Echo Spot, túnel com conferência da assinatura da Amazon
- [x] **Etapa 3.1: Tela.** Cenas com mapa de satélite, e-mail, modo conversa, voz local (Whisper)
- [x] **Etapa 3.2: Alexa na nuvem.** Vercel + Gemini: funciona com o PC desligado
- [x] **Etapa 3.3: Extras.** Orbe interativo, agenda com escrita, Notion, Spotify e ícone na bandeja
- [x] **Etapa 5: Agente pessoal.** Memória compartilhada, app no iPhone, "Hey Jarvis" e especialistas
- [ ] **Etapa 4: Publicar.** Vídeo de demonstração e documentação final
- [ ] **Etapa 6: V2.** Versão física com ESP32, controle do computador e avisos proativos

## 🖥️ Meu ambiente

- Windows 11, GTX 1050 Ti (4 GB), 12 GB de RAM
- IA principal: Gemini (Google AI Studio, plano grátis). Reserva no PC: [Ollama](https://ollama.com) com `qwen3.5:2b`
- Memória: PostgreSQL no Neon (plano grátis)
- Nuvem: Vercel (plano Hobby, grátis). Túnel: ngrok (grátis)
- Voz: síntese pt-BR do Microsoft Edge e reconhecimento com faster-whisper, local
- Orçamento: R$ 0, só ferramentas gratuitas

## 🔧 Problemas que resolvi

### Instalação

- **`MSVC build tools not found`:** o OpenJarvis compila uma extensão em Rust
  e precisa do linker da Microsoft. Resolvido instalando o
  *Visual Studio Build Tools* com o workload de C++.
- **`CUDA error: the provided PTX was compiled with an unsupported toolchain`:**
  o driver da NVIDIA era antigo demais para o Ollama. Resolvido atualizando o driver.
- **`jarvis` não reconhecido após instalar:** o Windows Terminal não lia o PATH
  atualizado em abas novas. Resolvido fechando a janela inteira.

### Personalização

- **A persona em português não carregava:** lendo o código (`morning_digest.py`),
  descobri que o digest procura a persona num caminho relativo à pasta do terminal
  ou em `~/.openjarvis/prompts/personas/`. Resolvido usando a segunda pasta.
- **O modelo errava números e datas:** o `qwen3.5:2b` dizia que fazia frio com 30 °C,
  falava em Fahrenheit e trocava o dia da semana. Resolvido separando as tarefas: a
  saudação, o clima e a agenda são montados a partir dos dados reais (sem IA).
- **O G1 não aparecia no briefing:** cadeia de certificados incompleta
  (`CERTIFICATE_VERIFY_FAILED`), e o conector pulava o feed sem avisar. Troquei pela Agência Brasil.

### Alexa e nuvem

- **Endpoint público exposto:** cada pedido passa pela conferência oficial da
  assinatura da Amazon (`hub/verificacao.py`: certificado, cadeia, Signature-256 e
  horário de no máximo 150 s), a mesma no PC e na Vercel. Antes de abrir o túnel,
  desliguei as ferramentas da IA que rodavam comandos no PC (`shell_exec`).
- **A Amazon encerrou as skills hospedadas por ela (Alexa-hosted) em dezembro de 2026**
  no meio da migração. Reaproveitei o núcleo (que segue o formato de uma AWS Lambda) e
  publiquei numa função Python da Vercel, com deploy automático a cada `git push`.
- **Servidores em UTC:** a hora e a saudação saíam erradas na nuvem. Resolvido fixando
  o fuso de Brasília no formato POSIX (`TZ=<-03>3`), que funciona sem o banco de fusos.
- **Os nomes dos modelos do Gemini mudam:** o script de preparação pergunta à API quais
  modelos a chave pode usar, testa e grava o escolhido; o código ainda tenta reservas.
- **`Build Failed` no modelo da skill:** a sensibilidade do *fallback* só existe em
  inglês e alemão. Removida do modelo em pt-BR.

## 📁 Estrutura

```
cerebro/                   # cérebro único: coordenador, especialistas, memória e login dos aparelhos
public/                    # app do iPhone (PWA)
api/jarvis.py              # porta do app e do PC na Vercel
api/alexa.py               # porta da Alexa na Vercel (confere a assinatura e chama o núcleo)
alexa_nuvem/lambda/        # núcleo da skill na nuvem: intenções, fontes de dados, Gemini, ponte
alexa/                     # modelo de interação da skill (pt-BR), ícones e guia da Alexa
hub/                       # JARVIS Hub (PC): API FastAPI, tela, rota /ponte, frases, e-mail, agenda
config/                    # cópia versionada da configuração do OpenJarvis e feeds de notícias
Personas/jarvis-br.md      # persona do JARVIS em português
scripts/                   # iniciar, reiniciar, configurar chaves, preparar a nuvem e testes
vercel.json, requirements.txt, .vercelignore   # configuração da função na Vercel
```

## 📄 Licença

O código deste repositório está sob a licença [MIT](LICENSE).
O modelo "Hey Jarvis", do [openWakeWord](https://github.com/dscripka/openWakeWord), é CC BY-NC-SA 4.0:
ele é baixado na instalação e não está neste repositório.
O OpenJarvis tem a sua própria licença ([Apache 2.0](https://github.com/open-jarvis/OpenJarvis/blob/main/LICENSE)).

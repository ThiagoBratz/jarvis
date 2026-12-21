# Integração com a Alexa

"Alexa, pede pro Jarvis ..." no Echo Spot → skill personalizada da Alexa → **Vercel** (`api/alexa.py`, na nuvem) → resposta. Funciona com o PC desligado.

Desde a Etapa 3.2 a skill roda na nuvem (detalhes em [`../alexa_nuvem/README.md`](../alexa_nuvem/README.md)).
Na Etapa 3 ela rodava no PC, pelo túnel; essa rota (`POST /alexa` na porta 8081) continua no código como reserva.

## Como funciona

| Peça | Onde | O que faz |
|---|---|---|
| Skill "Jarvis" (pt-BR) | Alexa Developer Console | Entende a frase (modelo em `modelo-interacao.json`) e manda um JSON assinado para o endpoint |
| `api/alexa.py` | Vercel (grátis) | Endpoint `https://<projeto>.vercel.app/api/alexa`: confere a assinatura e chama o núcleo |
| `alexa_nuvem/lambda/` | Vercel | Núcleo da skill: agenda, clima, e-mail e notícias direto da internet; perguntas livres no Gemini |
| `hub/verificacao.py` | Vercel (e PC) | Confere a assinatura da Amazon (certificado, cadeia, Signature-256, horário de até 150 s) |
| `hub/frases.py` | Vercel (e PC) | Monta agenda, clima e resumo do dia com os dados reais, sem IA |
| Ponte: túnel ngrok + `POST /ponte` | PC, porta 8081 | Com o PC ligado, a nuvem manda recados (com token) para a tela mostrar a cena |

## O que dá pra pedir

- **"Alexa, abre o Jarvis"** → "Pois não, Thiago?" e o orbe do monitor entra em modo ouvindo. É o **modo conversa**: depois de cada resposta a Alexa continua ouvindo, então dá pra pedir várias coisas seguidas sem repetir "Alexa, pede pro Jarvis". "Valeu", "obrigado" ou "só isso" encerram
- "o que eu tenho hoje / amanhã / domingo / dia 25" (agenda das próximas 2 semanas; o slot é AMAZON.DATE, a Alexa já manda a data), "que horas são", "que dia é hoje" (relógio, fuso de Brasília), "como tá o tempo", "meus e-mails", "as notícias" (só 3 manchetes), "resumo do dia" → dados reais, sem IA. Com a tela aberta, o monitor mostra a cena correspondente enquanto a Alexa fala
- "bom dia" → PC ligado: o briefing começa na tela do monitor (abre o Edge em tela cheia se estiver fechado). PC desligado: a própria Alexa fala o briefing (clima, agenda, e-mails e 3 manchetes)
- "quem / o que / qual / como ... ", "me diz ..." → Gemini, na nuvem. Se demorar mais de 5,5 s: "ainda tô pensando, quer que eu fale?" → "sim"

## Ícone (o orbe no Echo Spot)

O Echo Spot (2024) não aceita telas próprias de skill (APL): durante a conversa ele mostra o **ícone** e o nome da skill, e o título do card. Por isso o ícone da skill é o orbe: `icone-512.png` e `icone-108.png` (Developer Console → Distribution → Skill Preview → ícones pequeno e grande). Os cantos são transparentes, para a imagem ser só o círculo do orbe, sem quadrado em volta.

## "Alexa, abre o Jarvis"

Use "abre" (ou "abrir"). Testado no Echo Spot: com "chama o Jarvis" a Alexa procura um contato chamado Jarvis em vez de abrir a skill.

## Segurança

- Todo pedido na Vercel precisa da assinatura da Amazon, do ID da skill e do ID do usuário (travado no meu)
- As chaves ficam na variável de ambiente `JARVIS_SEGREDOS` da Vercel, nunca no repositório
- O túnel só alcança a porta 8081, e na nuvem só a rota `/ponte` é usada: exige token e aceita apenas recados fixos para a tela (não executa nada). A tela e os dados (porta 8080) continuam só no PC
- A IA local não tem ferramentas: `shell_exec`, `code_interpreter` e `file_read` foram desligados no `config.toml`
- Segredos do PC em `~/.openjarvis/connectors/` (fora do repositório)

## Limitações

- Planos grátis: Vercel Hobby (uso pessoal) e Gemini (cota diária). Se a cota da IA acabar, a Alexa avisa e o resto (dados) continua funcionando
- A cena no monitor só aparece com o PC ligado e o JARVIS rodando (`scripts/iniciar-jarvis.bat` liga Hub + túnel + tela)
- Na pergunta direta, a Alexa às vezes não pega a frase livre; aí ela pede pra repetir e a segunda vez funciona
- Pergunta livre precisa começar com uma palavra de pergunta ("quem", "o que", "qual", "como"...) ou "me diz". É uma regra da Alexa: frase totalmente solta não tem como ser capturada numa skill

## Se a Alexa disser "um problema ocorreu com a resposta da skill"

1. Abra `https://<projeto>.vercel.app/api/alexa` no navegador: tem que aparecer `{"jarvis": "online", "configurado": true}`. Se `configurado` for `false`, falta a variável `JARVIS_SEGREDOS` na Vercel (ou falta o Redeploy depois de mudar)
2. No painel da Vercel, aba **Logs**: mostra cada pedido e o erro, se tiver
3. Confira no Developer Console: Build > Endpoint > HTTPS com o endereço da Vercel e a opção de certificado *wildcard*

## Se o monitor não reagir (PC ligado)

1. O JARVIS precisa estar ligado no PC (`scripts/iniciar-jarvis.bat`). Depois de rodar o `empacotar-alexa-nuvem.bat` pela primeira vez, reinicie o JARVIS para ele ler o token da ponte
2. Veja `%USERPROFILE%\.openjarvis\ngrok.log`. Se aparecer `unknown flag` ou `unknown version '3'`, o JARVIS pegou o ngrok antigo do winget: rode `scripts/atualizar-ngrok.bat` (baixa o ngrok novo do site oficial para `~/.openjarvis/bin`) e reinicie. O `hub.log` mostra qual ngrok foi usado e a versão

## Testes

- `scripts/testar-alexa-nuvem.bat`: núcleo na nuvem com dados falsos, porta da Vercel num servidor local e, com `--real`, Gemini, clima, agenda, notícias e e-mail de verdade
- `scripts/testar-alexa.bat` (rota do PC): porta 8081 fechada para tudo menos `/alexa`, pedido sem assinatura recusado, respostas com dados reais, IA, assinatura falsa/alterada/velha recusada e segredos fora do Git.

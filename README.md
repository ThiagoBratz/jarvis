# JARVIS pessoal

Um assistente pessoal inspirado no JARVIS do Homem de Ferro. É um agente só, com a
mesma memória no iPhone, no PC e na Alexa: o que eu conto para um, os outros lembram.
Ele cuida da agenda e das tarefas, resume e-mails, pesquisa, faz o briefing do dia num
orbe animado no monitor e, no celular e na Alexa, funciona com o PC desligado.

## Feito inteiramente com IA

Este é o meu primeiro projeto feito 100% com IA. O código foi escrito pelo Claude, da
Anthropic, a partir das minhas decisões. O meu papel foi outro:

- definir o que o JARVIS deveria ser e em que ordem construir;
- escolher entre as opções, sabendo o que eu ganhava e perdia em cada uma;
- impor os limites: custo zero, chaves fora do repositório, confirmação antes de apagar;
- criar as contas, configurar os serviços e testar tudo nos meus aparelhos;
- apontar o que não funcionava e decidir como deveria ser.

Trabalhar assim me ensinou que a parte difícil muda de lugar. Escrever código fica
rápido. Decidir bem, testar de verdade e desconfiar do resultado passam a ser o
trabalho. A seção [O que deu errado](#o-que-deu-errado) mostra isso na prática.

## Decisões e motivos

### Usar o OpenJarvis como dependência, e não como fork

O projeto parte do [OpenJarvis](https://github.com/open-jarvis/OpenJarvis). Em vez de
copiar e alterar o código dele, instalo à parte e construo em volta. Assim posso
atualizar a base sem refazer o meu trabalho, e fica claro o que é deles e o que é meu.

### Custo zero

Só usei serviços com plano grátis e sem cartão de crédito. Essa regra decidiu boa parte
da arquitetura. A AWS Lambda, por exemplo, não foi usada porque pede cartão.

### Números, datas e horários nunca vêm da IA

No começo, o modelo local dizia que fazia frio com 30 °C e errava o dia da semana. Desde
então, clima, agenda e hora são montados por código, a partir dos dados. A IA conversa,
resume e entende pedidos. Se só ela entendeu a data de um compromisso, o JARVIS confere
comigo antes de marcar.

### Começar com IA local e depois mudar para o Gemini

Comecei com o `qwen3.5:2b` no meu PC, porque não consegui criar a chave do Gemini. O
modelo era pequeno e só funcionava com o PC ligado. Quando a chave liberou, o Gemini
virou a IA principal e o modelo local ficou de reserva, para quando faltar internet.

O preço dessa escolha é a privacidade: no plano grátis, o Google pode usar as conversas
para melhorar os produtos dele.

### Levar a Alexa para a nuvem

Na primeira versão, a Alexa falava com o meu PC por um túnel. Com o PC desligado, ela
não respondia. Levei essa parte para a Vercel, que publica sozinha a cada `git push`. A
ideia inicial era a hospedagem da própria Amazon, mas ela foi encerrada em dezembro de
2026, no meio da mudança.

### Um cérebro só para todos os aparelhos

Com a Alexa na nuvem, eu tinha dois assistentes que não se conheciam. Preferi um cérebro
único, com o iPhone, o PC e a Alexa como entradas dele. É isso que permite a memória
compartilhada, e uma melhoria feita ali vale para os três.

### PostgreSQL no Neon para a memória

Eu já conhecia PostgreSQL. Entre os planos grátis, escolhi o Neon porque ele dorme quando
ninguém usa e acorda sozinho na consulta seguinte.

### Um coordenador com especialistas, sem exagero

Um coordenador entende o pedido e chama o especialista certo: agenda, e-mail, tarefas,
pesquisa, dia a dia ou memória. Pedidos comuns são resolvidos por regras, sem gastar uma
chamada de IA. Vários agentes trabalhando ao mesmo tempo gastariam mais do limite grátis
e deixariam a resposta mais lenta, com pouco ganho.

### App web no iPhone, e não um app nativo

É um PWA: um site instalado na Tela de Início, com ícone e tela cheia. Usa HTML, CSS e
JavaScript e dispensa Mac e App Store. Em troca, não fica escutando em segundo plano. Por
isso existe também um Atalho da Siri.

### "Hey Jarvis" processado no próprio PC

Um microfone sempre aberto só faz sentido se o áudio não sair dali. A escuta do chamado e
a transcrição da fala rodam no PC. Só o texto do pedido vai para a nuvem.

### Pedir confirmação antes do que não tem volta

Apagar um evento, concluir uma tarefa ou esquecer algo depende do meu "sim". Marcar um
compromisso com data clara é direto, porque é fácil de desfazer.

### Deixar o controle total do computador para depois

Hoje ele muda o volume, bloqueia a tela e abre programas que já estão no Menu Iniciar.
Mexer no mouse e no teclado ficou para a próxima versão.

## Arquitetura

```
 iPhone (app, Siri) ──────► api/jarvis.py ─┐  chave por aparelho
 PC (tela, "Hey Jarvis") ─► api/jarvis.py ─┤
 Alexa (Echo Spot) ───────► api/alexa.py ──┤  assinatura da Amazon
                                           ▼
                             cerebro/nucleo.py (coordenador)
                    regras primeiro; se precisar, Gemini com ferramentas
                                           │
      ┌───────────┬──────────┬─────────────┼───────────┬────────────┐
   agenda      e-mail     tarefas      pesquisa     dia a dia    memória
   Google      Gmail      Notion       notícias e   clima e      PostgreSQL
   Agenda     (leitura)                Wikipédia    manchetes    (Neon)
```

O cérebro roda em funções Python na Vercel. No PC, um servidor FastAPI cuida da tela, da
voz e dos comandos do Windows. Sem internet, ele responde com a IA local.

### Segurança

- Cada aparelho tem a própria chave, que posso revogar. O banco guarda só o hash dela.
- O celular entra com um código de uso único, criado no PC, que vale 10 minutos.
- Cada pedido da Alexa passa pela conferência da assinatura da Amazon.
- Textos de e-mails e sites só são lidos por uma chamada da IA sem ferramentas. Se um
  e-mail disser "apague a agenda", não há o que obedecer.
- As chaves ficam fora do repositório, e o script de envio bloqueia o commit se achar uma.

## O que deu errado

- **A IA disse que fez e não fez.** Pedi "aumentar o volume pra 70", ela confirmou, e nada
  mudou. Ela não tinha como mexer no volume e respondeu mesmo assim. Agora o volume é
  alterado pelo Windows, e o JARVIS fala o valor que ficou.
- **O "Hey Jarvis" só funcionava uma vez.** Os testes automáticos passavam. O problema só
  aparecia no meu PC, com microfone de verdade. Um diário com horários e notas do detector
  mostrou que ele precisava ser mais sensível e saber se recuperar quando o microfone some.
- **O assistente de instalação travou.** Ele ligava o JARVIS e ficava esperando ele fechar.
- **A persona em português era ignorada.** O OpenJarvis procurava o arquivo em outra pasta.

A lição é a mesma em todos: teste automático passando não quer dizer que funciona na vida real.

## O que é do OpenJarvis e o que é deste projeto

| OpenJarvis | Este projeto |
|---|---|
| Motor da IA local | Cérebro na nuvem, memória e especialistas (`cerebro/`) |
| Conector de notícias | App do iPhone (`public/`) e skill da Alexa (`alexa/`, `alexa_nuvem/`) |
| Comando de briefing usado no começo | Servidor do PC, tela com orbe, voz e comandos (`hub/`) |

## Tecnologias

Python, FastAPI, JavaScript, HTML e CSS, PostgreSQL (Neon), Vercel, Gemini, Ollama,
faster-whisper, openWakeWord, Alexa Skills Kit, ngrok, e as APIs do Google Agenda, Notion e
OpenWeatherMap.

Roda num PC com Windows 11, GTX 1050 Ti de 4 GB e 12 GB de RAM.

## Como rodar

O projeto foi feito para a minha rotina e as minhas contas, então espere adaptar. Em resumo:

1. Instale o OpenJarvis e o Ollama, com o modelo `qwen3.5:2b`.
2. Copie `Personas/jarvis-br.md` para `~/.openjarvis/prompts/personas/` e use `config/` como
   modelo de configuração.
3. Rode `scripts/instalar-dependencias.bat` e `scripts/instalar-extras.bat`.
4. Configure as chaves com os scripts `configurar-*.bat`. Elas ficam em
   `~/.openjarvis/connectors/`, fora do repositório.
5. Crie o projeto na Vercel e a skill da Alexa, seguindo
   [`alexa_nuvem/README.md`](alexa_nuvem/README.md) e [`alexa/README.md`](alexa/README.md).
6. Rode `scripts/etapa5.bat`, que prepara a memória, publica e liga tudo.

Para publicar uma mudança, rode `scripts/enviar.bat`: ele procura segredos, faz commit e push,
espera a Vercel publicar e testa a API no ar.

### Testes

São 97 verificações automáticas, em dois scripts:

- `scripts/testar_etapa5.py`: 53 para o cérebro. Precisa de um PostgreSQL vazio, só de teste, na
  variável `JARVIS_BANCO_TESTE`.
- `scripts/testar_alexa_nuvem.py`: 44 para a Alexa.

Gemini, Google e Notion são simulados. Voz, microfone e tela são testados à mão nos aparelhos.

## Limitações conhecidas

- **Neon:** no plano grátis, o banco é suspenso depois de 5 minutos parado. Ele acorda sozinho,
  mas a primeira consulta demora um pouco mais.
- **Busca na memória:** a procura em conversas antigas compara palavras (`ILIKE`), sem busca
  semântica. Sinônimos não são encontrados.
- **Echo Spot de 2024:** a tela da skill é da Amazon e mostra só ícone, nome e título. Não dá para
  desenhar uma tela própria nele.

## Próximos passos

- Versão física: uma telinha com ESP32 na mesa, ligada ao mesmo cérebro
- Avisos no iPhone sem eu precisar perguntar
- Reconhecer a minha voz
- Controle do mouse e do teclado, só em programas permitidos

## Licença

O código deste repositório usa a licença [MIT](LICENSE). O OpenJarvis tem licença própria, a
[Apache 2.0](https://github.com/open-jarvis/OpenJarvis/blob/main/LICENSE). O modelo "Hey Jarvis",
do [openWakeWord](https://github.com/dscripka/openWakeWord), é CC BY-NC-SA 4.0 (uso não
comercial): ele é baixado na instalação e não está neste repositório.

Projeto pessoal e sem fins comerciais, sem vínculo com a Marvel ou a Disney.
Feito por [Thiago Bratz](https://www.linkedin.com/in/thiago-bratz-31353a413).

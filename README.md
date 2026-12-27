# Roblox Profile Monitor

Monitora **seu próprio** perfil do Roblox e avisa no Discord quando mudam: quantidade de
amigos, seguidores e perfis seguidos, e o **Display Name** (não o Username).

Usa só informações públicas. Não pede senha nem cookie e não acessa listas de pessoas.

## 1. Instalação no Windows

1. Instale o [Python 3.10+](https://www.python.org/downloads/) marcando **Add python.exe to PATH**.
2. Instale o [VS Code](https://code.visualstudio.com/) e a extensão **Python**.
3. Extraia o ZIP e abra a pasta `roblox-profile-monitor` no VS Code (*Arquivo > Abrir Pasta*).
4. Dê dois cliques em `run.bat`. Ele cria o ambiente, instala tudo, cria o `.env` e mostra um menu.

Manualmente, no terminal do VS Code (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env
.venv\Scripts\python main.py --check-connection
```

## 2. Criar o Webhook do Discord

1. No seu servidor, clique na engrenagem do canal.
2. **Integrações > Webhooks > Novo webhook > Copiar URL do webhook**.
3. Cole no `.env`, em `DISCORD_WEBHOOK_URL=`.
4. No menu do `run.bat`, escolha **2** para testar.

Quem tiver essa URL pode postar no canal. Se ela vazar, apague o webhook e crie outro.

## 3. User ID

O `.env.example` já traz seu username. O programa descobre o User ID sozinho.
Recomendado: rode a opção **1** do menu, copie o User ID mostrado e coloque em `ROBLOX_USER_ID`.
Assim o monitor continua funcionando mesmo que você troque de username.
O número também aparece no endereço do perfil: `roblox.com/users/NUMERO/profile`.

## 4. Testes e simulação

```powershell
.venv\Scripts\python -m pytest -q                     # testes, sem internet
$env:RUN_LIVE="1"; .venv\Scripts\python -m pytest -q  # inclui a API real do Roblox
.venv\Scripts\python main.py --check-connection       # seus números atuais
.venv\Scripts\python main.py --test-discord           # mensagem real de teste
.venv\Scripts\python main.py --dry-run                # compara o perfil real, sem gravar/enviar
.venv\Scripts\python main.py --dry-run --simulate followers=+1 friends=-1 display_name=Novo
```

O `run.bat` grava em `data/local_state.json`, separado do estado da nuvem.
Não deixe o monitor local e o da nuvem ligados juntos: você receberia alertas em dobro.
No terminal, `main.py` usa `data/profile_history.json`, a menos que `DATA_FILE` esteja definido.

## 5. Publicar no GitHub

**Use um repositório público.** O Actions é gratuito sem limite de minutos nos públicos.
Nos privados há uma cota mensal, e rodar a cada 5 minutos (cerca de 8.600 execuções por mês,
cada uma contada como pelo menos 1 minuto) ultrapassa a cota do plano gratuito.

Consequência: qualquer pessoa poderá ver seu username, seus números e o histórico de mudanças.
O Webhook continua protegido, porque fica nos Secrets.

Com o [Git](https://git-scm.com/download/win) instalado, crie em github.com um repositório
**vazio** (sem README) chamado `roblox-profile-monitor` e rode na pasta do projeto:

```powershell
git init
git add .
git commit -m "Roblox Profile Monitor"
git branch -M main
git remote add origin https://github.com/SEU_USUARIO/roblox-profile-monitor.git
git push -u origin main
```

Antes do commit, `git status` não deve listar o `.env`.

Prefira o Git a arrastar arquivos no site: o envio pelo navegador pode deixar de fora a pasta
`.github`, e sem ela nada é executado.

## 6. Configurar os Secrets

No repositório: **Settings > Secrets and variables > Actions > New repository secret**.

| Nome | Valor | Obrigatório |
|---|---|---|
| `DISCORD_WEBHOOK_URL` | URL do webhook | sim |
| `ROBLOX_USER_ID` | seu User ID | recomendado |

Para trocar o username sem editar código, crie em **Variables** a variável `ROBLOX_USERNAME`.

## 7. Ativar o monitoramento 24/7

1. Aba **Actions** > habilite os workflows, se o GitHub pedir.
2. **Settings > Actions > General > Workflow permissions** > **Read and write permissions**.
3. **Actions > Roblox Profile Monitor > Run workflow**.
4. O log deve mostrar `valores iniciais registrados`. A primeira execução não envia alertas.

Depois disso o agendamento roda sozinho, com o computador desligado.

Para atualizar sua cópia local depois, use `git pull` (a nuvem faz commits no repositório).

### Frequência

Edite a linha `cron` em `.github/workflows/monitor.yml`. Exemplo de 15 em 15 minutos:
`"*/15 * * * *"`. No modo local, use `INTERVAL_MINUTES`.
Mesmo sem mudanças, o monitor envia um status completo com username, Display Name, avatar,
amizades, seguidores e usuários seguidos. No GitHub Actions, esse status é enviado uma vez por
hora; no modo local, o padrão é uma vez por dia (`HEARTBEAT_HOURS` no `.env`).

## 8. Limitações

- **O GitHub não garante 5 minutos.** Execuções agendadas podem atrasar bastante ou ser
  descartadas quando há muita carga. Se precisar de pontualidade, um agendador externo gratuito
  pode disparar o `workflow_dispatch` pela API do GitHub (exige um token seu; guarde com cuidado).
- **Inatividade:** o GitHub desativa agendamentos de repositórios públicos após 60 dias sem
  atividade. O monitor grava um registro diário, o que deve evitar isso. Se o workflow aparecer
  desativado, reative na aba Actions.
- **Só o saldo é visível.** Se alguém deixa de seguir e outra pessoa começa a seguir entre duas
  verificações, a contagem não muda e nada é detectado. O mesmo vale para amigos.
- **Não há como saber quem** entrou ou saiu.
- **Última verificação:** sem mudanças, `last_check` é gravado uma vez por hora no GitHub
  Actions e uma vez por dia no modo local padrão, evitando um commit a cada 5 minutos. O horário
  de cada execução fica nos logs do Actions.
- **Duplicidade:** cada mudança é registrada uma vez e marcada após o envio. Num caso raro
  (o envio funciona, mas salvar o estado no GitHub falha), o alerta pode se repetir.
- O Roblox pode mudar as APIs. Se isso acontecer, a execução falha e o GitHub avisa por e-mail,
  sem gravar valores errados.

## 9. Problemas comuns

| Sintoma no log | Solução |
|---|---|
| `Defina DISCORD_WEBHOOK_URL` | crie o Secret (seção 6) |
| `Discord: HTTP 404` / `401` | webhook apagado ou errado; crie outro |
| `Username não encontrado` | confira `ROBLOX_USERNAME` ou use o User ID |
| `HTTP 429` | limite do Roblox; a próxima execução tenta de novo |
| erro 403 em `git push` | ative Read and write permissions (seção 7) |

## Estrutura

`main.py` (lógica e comandos), `config.py`, `roblox_api.py`, `discord_notifier.py`,
`storage.py`, `data/` (estado e histórico), `tests/` e `.github/workflows/monitor.yml`.

Para monitorar um novo campo numérico: busque o valor em `roblox_api.py`, adicione-o a
`Profile`, `COUNT_FIELDS`, `COUNT_LABELS` e `empty_state()`.

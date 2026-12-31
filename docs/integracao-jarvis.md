# Integração com o Jarvis

Este documento é para quem opera o FinControl na VPS e para quem lê o repositório público.
Não há aqui domínio, endereço, token nem valor real: onde aparece `fcint_<token>` é um
marcador.

## O que é

O Jarvis é um app pessoal que roda na **mesma VPS** do FinControl. Ele lê o que vence e paga
uma conta fixa ou um compromisso **a pedido do dono**. Para isso o FinControl oferece duas
rotas, e só duas, fechadas a um token próprio (`fcint_…`), que não serve em nenhuma outra rota:

| Rota | Escopo do token | O que faz |
| --- | --- | --- |
| `GET /api/integracao/v1/vencimentos` | `leitura` | Lista o que vence e o que está atrasado, sem gravar nada. Traz o campo `avisos_vencimento_ativos`. |
| `POST /api/integracao/v1/pagamentos` | `pagar` | Paga uma conta fixa ou o que falta de um compromisso, uma única vez por chave de idempotência (`Idempotency-Key`). |

O contrato, com exemplos, está em `docs/contratos/integracao-v1.json`.

## Criar, listar e revogar o token

O token só nasce e só morre por quem tem acesso ao servidor: nenhuma rota HTTP o cria. Ele é
mostrado **uma vez**, na criação; no banco fica só o hash. No servidor, como o usuário do
serviço e **carregando o `.env`** (sem ele o comando recusa com `FINCONTROL_ENV ausente`):

```bash
cd /opt/fincontrol/backend
sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.token_integracao criar --nome jarvis --escopos leitura,pagar'
sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.token_integracao listar'
sudo -u fincontrol bash -c 'set -a; . ./.env; set +a; .venv/bin/python -m app.token_integracao revogar --nome jarvis'
```

O valor tem a forma `fcint_<token>`. Se ele vazar, revogue e crie outro. O repositório tem
uma regra no gitleaks (`fincontrol-token-integracao`) que barra um token commitado.

## O endereço público recusa a integração

O Jarvis chama o FinControl por `127.0.0.1:8000`, dentro da VPS. Por isso o `deploy/Caddyfile`
responde **404** a `/api/integracao` e `/api/integracao/*` no endereço público, antes de
encaminhar `/api/*` ao backend. Um token vazado só vale de dentro da máquina. O próprio token
continua sendo a segunda camada.

### Teto de pedidos e tentativas com token errado

As duas rotas aceitam 120 pedidos por minuto por endereço de quem chama (`429` acima disso). O
teto vale para chamadas com **token válido**: um token errado responde `401` sem entrar na
conta, porque o FastAPI confere a credencial antes de o limitador ver o pedido. Decisão: não
contar o `401`. O balde é por endereço, e o Jarvis chama de `127.0.0.1`, o mesmo endereço de
qualquer outro processo local; contar as falhas deixaria esse processo esgotar o teto e
trancar o Jarvis fora da leitura e do pagamento, um dano maior que o que se evita. O que
protege o token é o tamanho dele (256 bits, só o hash no banco) e a rota não ser alcançável
pelo endereço público. Cada tentativa errada custa uma varredura de poucas linhas.

O mesmo `deploy/Caddyfile` tem, fora do bloco do site, a linha:

```
import /etc/caddy/sites/*.caddy
```

É por ela que o Caddy lê o site do Jarvis, que ele grava em `/etc/caddy/sites/`. Pasta
inexistente ou sem arquivos não é erro (só um aviso no log do Caddy): o FinControl continua
válido sem o Jarvis.

### Ao atualizar a VPS: copie o Caddyfile ANTES do deploy

O `deploy/deploy.sh` nunca copia o Caddyfile. Depois de reiniciar o backend ele compara
`/etc/caddy/Caddyfile` com o `deploy/Caddyfile` do repositório e, se forem diferentes,
**aborta com erro** (o Caddy segue com a configuração antiga; o site e o backend já novo ficam
no ar, mas o deploy não termina). Por isso, na VPS:

```bash
cd /opt/fincontrol
sudo -u fincontrol -H git pull --ff-only
diff -u /etc/caddy/Caddyfile deploy/Caddyfile      # só devem aparecer linhas ACRESCENTADAS
cp deploy/Caddyfile /etc/caddy/Caddyfile
./deploy/deploy.sh
```

- Se esquecer o `cp` e rodar só o `./deploy/deploy.sh`: o backend novo sobe, o script mostra a
  diferença, termina com `FALHA: aplique com 'cp …' e rode de novo` e o Caddy não é recarregado.
  Nada quebra; faça o `cp` e rode o script outra vez (ele repete backup e reinício, sem dano).
  Enquanto isso o endereço público ainda não recusa `/api/integracao/*`, o que só importa
  depois de existir um token.
- Se o `diff` mostrar **remoções** (você editou o Caddyfile do servidor, por exemplo para
  preencher os valores de passkeys), não use `cp`: acrescente à mão ao arquivo do servidor a
  linha de `import` e o bloco `@integracao`, e rode
  `FINCONTROL_CADDY_MANUAL=1 ./deploy/deploy.sh`. Nesse modo o script mantém a sua
  configuração e **não** aplica as mudanças do repositório: confira que as duas mudanças
  estão no arquivo do servidor.
- Se a linha de `import` já foi acrescentada à mão ao arquivo do servidor (o roteiro de
  implantação do Jarvis faz isso na reserva temporária), o `diff` mostra só o que ainda
  falta (e, se ela estiver noutro lugar do arquivo, a mudança de posição). Se não houver
  mais nada seu ali, o `cp` continua certo: o arquivo do repositório já traz a linha.

## Variável dos avisos de vencimento

`FINCONTROL_AVISOS_VENCIMENTO` (arquivo `backend/.env` do serviço), padrão `1`.

- **Ausente, vazia ou diferente de `0`**: o FinControl avisa, como sempre, as contas fixas e
  os compromissos a vencer ou atrasados.
- **`0`** (só o texto exato): não envia mais nenhum aviso de conta fixa nem de compromisso,
  nem no job diário, nem em "Enviar agora" da tela de configurações, e a prévia
  (`GET /api/push/lembretes`) deixa de listá-los. **Seguem** os alertas de orçamento e o
  resumo do mês. É por isso que ela existe: `FINCONTROL_AGENDADOR=0` calaria tudo isso também.

O Jarvis só assume os avisos quando lê `avisos_vencimento_ativos: false` no `GET` de
vencimentos. Esse campo é falso quando a variável vale `0`, quando `FINCONTROL_AGENDADOR=0`,
quando não há chaves de push ou **quando nenhum aparelho está inscrito** (o FinControl não
avisaria mesmo: o job diário sai com "nenhum aparelho inscrito"). Enquanto o campo é
verdadeiro o Jarvis não avisa: assim ninguém é avisado duas vezes nem nenhuma vez.

"Aparelho inscrito" é qualquer linha da tabela de assinaturas: o job envia a todas, sem
conferir validade, e só apaga uma quando o serviço de push responde 404/410. Uma assinatura
expirada ainda conta (`true`) até o próximo envio apagá-la; a partir daí, sem outra, o campo
passa a `false`.

O que isso faz no Jarvis quando o único aparelho sai e volta (ele lê o campo a cada 5 minutos):

- **Sai** (campo vira `false`): o Jarvis passa a avisar a partir do dia seguinte ao último lote
  do FinControl (`nao_avisa_desde` + 1 dia, nunca antes do dia de corte). O que era devido
  antes disso ele trata como já avisado, então não repete o que o FinControl mandou. No
  intervalo não há aviso duplo: o FinControl não envia sem aparelho.
- **Volta** (campo vira `true`): o Jarvis para e volta a `Aguardando o FinControl`. O FinControl
  não gravou chave de envio enquanto estava sem aparelho, então o primeiro job depois do
  retorno solta o que estiver devido naquele dia e o atraso ainda dentro de 60 dias; é um
  lote único, não um aviso contínuo, porque a chave de cada item impede a repetição. Pode
  repetir, uma vez, um aviso que o Jarvis já mandou no intervalo.
- **Vencimento sem aviso**: no dia em que o aparelho sai, depois do lote das 08:00 do
  FinControl, o Jarvis só começa no dia seguinte. Perde-se, no máximo, o aviso de antecedência
  desse dia; o "vence hoje" e o de atraso daquele item o Jarvis ainda envia. Antes desta
  correção o campo ficava `true` sem aparelho e ninguém avisava, por tempo indefinido.

O nome `avisos_vencimento_ativos` quer dizer a mesma coisa em todo lugar: **o FinControl avisa
de fato as contas a vencer** (agendador e push ligados, ao menos um aparelho inscrito E a
variável diferente de `0`). Ele
aparece no `GET` de vencimentos e na prévia (`GET /api/push/lembretes`, a mesma resposta da
tela de configurações), e os dois concordam em toda combinação. Para conferir antes da virada,
olhe esse campo na prévia: tem de estar `false`. A prévia traz também
`variavel_avisos_vencimento_ligada`, que é só o que a variável diz (sem olhar agendador nem
push), e a lista que ela mostra segue essa segunda.

### Virada por dia de corte

1. Na véspera, ponha `FINCONTROL_AVISOS_VENCIMENTO=0` no `backend/.env` e reinicie o serviço
   (`systemctl restart fincontrol`); marque o dia de corte no Jarvis.
2. Para voltar atrás, **religue o FinControl primeiro**: remova a linha ou ponha `1` e reinicie
   o serviço. Espere o Jarvis mostrar `Aguardando o FinControl` (ele lê, a cada 5 minutos, que o
   FinControl voltou a avisar, e para de enviar sozinho) e só então tire o dia de corte do
   Jarvis. Tirar o dia de corte antes deixa um intervalo em que ninguém avisa. Se o FinControl
   não subir, **não** tire o dia de corte: o Jarvis continua avisando com os últimos dados.
   **Atenção:** nada é gravado em `lembretes_enviados` enquanto está em `0`; religar depois de
   semanas faz o primeiro job soltar de uma vez os avisos de atraso do período. No pior caso, um
   lote repetido, se o FinControl avisar antes de o Jarvis ler que ele voltou.

## Levar os lembretes pessoais para o Jarvis

Os lembretes pessoais ficam só no FinControl. O token de integração **não** tem escopo para
lê-los. A ponte é um arquivo, gerado por quem tem acesso ao servidor:

```bash
cd /opt/fincontrol/backend
sudo -u fincontrol .venv/bin/python -m app.exportar_lembretes_pessoais --saida /opt/fincontrol/backend/data/lembretes-pessoais.json
```

Rode como o usuário do serviço (`fincontrol`), como os comandos do token: como `root`, com o
serviço parado, o SQLite pode criar os arquivos `-wal`/`-shm` do banco pertencentes a `root`, e
o serviço, ao subir, deixa de conseguir abri-los. Como outro usuário comum o comando falha com
"Falha ao ler o banco". O arquivo fica em `data/`, que é do `fincontrol` e não é público.

- Grava só os **abertos** (id, título, nota, data, hora, repetição, dia âncora e criação) e a
  **quantidade** dos concluídos, no formato `fincontrol-lembretes-pessoais`, versão 1
  (exemplo: `docs/contratos/lembretes-pessoais-v1.json`).
- Abre o banco **só para leitura**: não migra, não escreve, funciona com o serviço no ar e pode
  rodar de uma cópia do código, antes de qualquer implantação. Ele não precisa do `.env`.
- O arquivo nasce com permissão `0600`. O comando recusa sobrescrever sem `--forcar` e recusa
  gerar mais de 500 lembretes abertos (o limite do importador do Jarvis), sem gravar nada.
- Imprime só contagens, nunca um título. Com `--saida -` o JSON vai para a saída padrão.
- **O arquivo tem dado pessoal.** Envie-o ao Jarvis pela tela de importação do Jarvis e
  **apague-o** depois.

## Ordem de implantação: dois PRs

A entrega vai em dois pull requests, e a ordem importa só para o segundo:

1. **PR de integração** (as duas rotas, o token, a variável, o comando de exportação, o
   Caddyfile e a regra do gitleaks). **Não remove nada** do FinControl e pode ser mesclado a
   qualquer momento, inclusive antes da importação: com a variável ausente os avisos
   continuam como antes, e a tela de lembretes pessoais continua existindo.
2. **PR de remoção da tela de lembretes pessoais.** Só é mesclado **depois** de gerar o
   arquivo, importar no Jarvis e conferir. Importar, conferir, só então mesclar a remoção da
   tela: a tabela `lembretes` continua no banco por mais uma versão.

Um deploy de rotina que leve a `main` antes da importação não perde nada, porque o PR de
integração não remove nada.

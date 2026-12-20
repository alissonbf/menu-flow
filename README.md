# menu-flow

Aplicação web de entregas para um único restaurante. Conecta cliente,
restaurante e entregador em um mesmo fluxo, do cardápio até a entrega.

> Projeto em fase inicial. Já existem o painel do restaurante, o pedido do
> cliente com Pix simulado e a entrega, com o aplicativo do entregador e o mapa
> ao vivo.

## Preparar

Requer [uv](https://docs.astral.sh/uv/), que cria o ambiente virtual e instala o
Python 3.12 se faltar, e Node.js 22.12 ou mais novo. Gerar o APK exige o Node.js 24;
com o 22, o `npm ci` de `courier-app` só mostra um aviso. Só esta etapa usa a internet:

```bash
cd backend
uv sync
cd ../frontend
npm ci
npm run build
cd ../courier-app
npm ci
npm run build:web
```

O repositório já traz o mapa da região central de São Paulo, que basta para a versão
offline. Para ter a cidade inteira, baixe cerca de 100 MB para `backend/data/map/`,
na pasta `backend`:

```bash
uv run python -m app.download_map
```

### Sem o uv

Com o Python 3.12 já instalado, o `pip` faz o papel do uv, inclusive com um espelho
de pacotes. Na pasta `backend`, no lugar de `uv sync`:

```bash
python3.12 -m venv .venv
.venv/bin/python -c "import tomllib; print(*tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies'], sep='\n')" > .venv/requirements.txt
.venv/bin/pip install -r .venv/requirements.txt
```

Os comandos do `npm` são os mesmos. Nos outros comandos deste arquivo, troque
`uv run python` por `.venv/bin/python`, `uv run uvicorn` por `.venv/bin/uvicorn` e
`uv run alembic` por `.venv/bin/alembic`. A versão offline, por exemplo:

```bash
.venv/bin/python -m app.demo
```

Essa instalação não inclui os testes nem `app.download_map`. O `pip` também não usa o
`uv.lock`: as bibliotecas indiretas podem vir em versões mais novas.

## Duas versões, uma chave

O mesmo código roda de dois jeitos. Quem escolhe é a variável de ambiente
`MENU_FLOW_OFFLINE`, lida quando o servidor inicia:

| | Desligada (padrão) | `MENU_FLOW_OFFLINE=1` |
| --- | --- | --- |
| Banco | PostgreSQL | SQLite, com dados de teste |
| Mapa | OpenStreetMap, pela internet | centro de São Paulo, guardado no servidor |
| Localização | GPS do aplicativo ou do navegador | simulada |
| Pagamento | `MENU_FLOW_SIMULATED_PAYMENT` | simulado |

O site e o aplicativo não mudam: eles seguem o que o servidor informa. **Não ligue
a chave em um restaurante de verdade**: as senhas de teste são públicas.

## Versão offline

Na pasta `backend`:

```bash
uv run --offline python -m app.demo
```

O comando liga `MENU_FLOW_OFFLINE` e mostra os endereços e os usuários.

Não precisa de Docker, de PostgreSQL nem de cadastrar nada. O repositório já traz
um banco SQLite pronto, `backend/app/demo.sqlite3`, com cardápio e equipe
fictícios. Na primeira vez, ele é copiado para `backend/data/demo.sqlite3`, e os dados
do restaurante, os clientes e os pedidos de teste são criados com a data de hoje; é nessa cópia que as
mudanças ficam. Os telefones são só de zeros. O terminal
mostra os endereços, entre eles o de um pedido na rua, para ver o mapa.

| Tela | Endereço | Usuários |
| --- | --- | --- |
| Cardápio | http://localhost:8000 | não precisa |
| Painel | http://localhost:8000/#/painel | `helena` (dona) ou `lucas` (atendente) |
| Entregador | http://localhost:8000/entregador/ | `marcos` ou `rita` |

A senha de todos é `demonstracao`. O pagamento e a localização são simulados: o
entregador anda sozinho pelas ruas até o endereço de cada parada. Ele conhece só
a região central, do Pacaembu à Vila Mariana e de Pinheiros à Liberdade.

- `--reset` descarta as mudanças e volta aos dados originais.
- `--port 8001` muda a porta.
- `--host 0.0.0.0` aceita celulares da mesma rede Wi-Fi, que também pode estar sem
  internet. Como a senha é pública, use só em rede confiável.

## Versão online, com PostgreSQL

Requer Docker, ou um PostgreSQL já instalado, indicado em `MENU_FLOW_DATABASE_URL`
como explicado abaixo. Com o Docker, na raiz do repositório e depois na pasta `backend`:

```bash
docker compose up -d --wait
cd backend
uv run alembic upgrade head
```

O `compose.yaml` é só para desenvolvimento: o banco aceita conexões apenas deste
computador, na porta 5433, com uma senha pública. Para usar outro banco, defina
`MENU_FLOW_DATABASE_URL`, no formato
`postgresql+psycopg://usuario:senha@servidor/banco`.

As migrações são só do PostgreSQL. O SQLite trava o banco inteiro a cada pedido:
serve à demonstração, não a um restaurante de verdade.

## Painel do restaurante

Crie o primeiro acesso de dono, na pasta `backend`:

```bash
uv run python -m app.create_owner
```

Rode o servidor, também na pasta `backend`:

```bash
MENU_FLOW_SIMULATED_PAYMENT=1 uv run uvicorn app.main:app --port 8000
```

O painel abre em http://localhost:8000/#/painel. Os outros acessos são criados
na aba Equipe. O atendente cuida dos pedidos, pausa o restaurante e marca itens
esgotados; só o dono muda o cardápio, as configurações e a equipe.

**Imprimir**, nos pedidos aceitos, abre a impressão do navegador com a comanda,
que cabe em bobina de 80 mm ou em folha comum.

A aba **Resumo**, só do dono, mostra os pedidos pagos, as taxas, os estornos e o
saldo de cada dia, no fuso do restaurante. O estorno conta no dia em que foi
feito. É por ela que se estorna um pedido encerrado há mais de 12 horas.

Deixe o painel aberto durante o funcionamento: ele toca enquanto houver pedido
sem resposta. O navegador só libera o som depois de um clique na página.

## Pedido do cliente

O cardápio abre em http://localhost:8000 e só aceita pedidos quando o painel
mostra **Aberto**.

O pagamento é só por Pix e sempre simulado, com dados fixos: QR Code, código
copia e cola, bancos e comprovante são fictícios, e nenhum valor é cobrado nem
devolvido. O código é inválido de propósito, para que nenhum banco o aceite. O
botão **Simular pagamento** faz o papel do aplicativo do banco.

`MENU_FLOW_SIMULATED_PAYMENT=1` liga esse pagamento. **Não a use em um
restaurante de verdade**: qualquer pessoa faria pedidos sem pagar. Sem ela, o
restaurante não abre.

Com o servidor rodando, um pedido não pago é cancelado em 15 minutos, e um
pedido pago sem resposta do restaurante, em 10. Antes do aceite, o cancelamento
ou a recusa devolve tudo. Depois, só o dono cancela ou estorna, no total ou em
parte, e cada estorno guarda valor, motivo, data e autor.

Fora do computador local, use o painel somente por HTTPS: sem ele, a senha
trafega aberta na rede.

## Entrega

1. Na aba Equipe, o dono cria um acesso do tipo **Entregador** para cada pessoa.
2. No pedido aceito, o restaurante escolhe o entregador. Dá para trocar a qualquer
   momento, mesmo com o pedido na rua.
3. No aplicativo, o entregador marca os pedidos que vai levar e toca em **Sair
   para entrega**. Ele pode mudar a ordem das paradas no caminho.
4. O cliente vê o entregador no mapa e quantas entregas há antes da dele, sem
   nenhum dado dos outros clientes.
5. Cada parada termina em **Entregue** ou **Não consegui entregar**. No segundo
   caso, o pedido volta para Prontos, com o motivo, e o restaurante decide.

O aplicativo só envia a localização durante a saída e para sozinho na última
parada. O servidor guarda apenas a posição mais recente e a apaga no fim.

O entregador também pode usar o navegador, em `/entregador/`. Ali o envio só
funciona com a página aberta e a tela ligada e, fora do próprio computador, exige
HTTPS. Para entregas de verdade, prefira o aplicativo.

Os dados do mapa são do OpenStreetMap, nas duas versões; mantenha o crédito no
canto do mapa.

Para simular o entregador com o PostgreSQL, rode o servidor com
`MENU_FLOW_SIMULATED_LOCATION=1`, depois de baixar o mapa com `app.download_map`.

O aviso de pedido novo aparece com o aplicativo aberto ou durante uma saída. Com
ele fechado, o Android não avisa: isso exigiria um serviço de notificações, ainda
não incluído.

Para gerar o aplicativo, veja [Aplicativo Android](#aplicativo-android). No
endereço do restaurante, informe o do site; fora da rede local, ele precisa de
HTTPS.

## Teste de localização

Verifica se o navegador do celular consegue enviar a posição do entregador
durante uma entrega inteira, com a tela ligada. O resultado mostra as
interrupções, a precisão do GPS, os atrasos de envio e o gasto de bateria.

Este teste não usa o banco de dados.

### Rodar

Na pasta `backend`:

```bash
uv run uvicorn app.main:app --port 8000
```

A página abre em http://localhost:8000/#/teste.

### Abrir no celular

O navegador só libera a localização em HTTPS. Há duas formas.

**Na mesma rede Wi-Fi**, com um certificado local. Na pasta `backend`, troque
`IP_DO_COMPUTADOR` pelo endereço do computador na rede:

```bash
mkdir -p .certs && openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout .certs/key.pem -out .certs/cert.pem -subj "/CN=menu-flow" -addext "subjectAltName=IP:IP_DO_COMPUTADOR"
```

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile .certs/key.pem --ssl-certfile .certs/cert.pem
```

Abra `https://IP_DO_COMPUTADOR:8443/#/teste` no celular e aceite o aviso de certificado.
Longe do Wi-Fi, as posições ficam guardadas no celular e são enviadas na volta,
desde que os dados do navegador não sejam apagados; o mapa ao vivo não funciona
nesse intervalo.

**De qualquer rede**, com um túnel temporário da Cloudflare:

```bash
docker run --rm --network host cloudflare/cloudflared:latest tunnel --url http://localhost:8000
```

O comando mostra um endereço `https://….trycloudflare.com`; acrescente `/#/teste`.
Enquanto o túnel
estiver aberto, qualquer pessoa com o endereço acessa a página: encerre com
Ctrl+C ao terminar.

### Roteiro na rua

1. No celular do entregador, abra o endereço e toque em **Criar teste**.
2. Copie o link de acompanhamento e abra-o em outro aparelho.
3. Toque em **Iniciar envio**, permita a localização e faça um trajeto de pelo
   menos 20 minutos.
4. No caminho, anote a hora em que você abrir outro aplicativo, receber uma ligação,
   apagar a tela ou perder o sinal.
5. Toque em **Encerrar** e veja o resultado na página de acompanhamento.

Repita em Android e em iPhone. O iPhone não informa a carga da bateria: anote
antes e depois.

### Aplicativo Android

Na web, o envio para quando a página sai da tela. O aplicativo em `courier-app`
continua enviando com outro aplicativo aberto ou com a tela apagada.

Para gerar o APK são necessários o Node.js 24, o JDK 21 e o SDK do Android, com as variáveis
`JAVA_HOME` e `ANDROID_HOME` definidas. Na pasta `courier-app`:

```bash
npm ci && npm run build && cd android && ./gradlew assembleDebug
```

Depois do primeiro build, `./gradlew --offline assembleDebug` dispensa a internet.

O arquivo fica em `android/app/build/outputs/apk/debug/app-debug.apk`. Esta é
uma versão de teste: aceita servidor sem HTTPS, o que só deve ser usado em rede
confiável.

Para usar na mesma rede Wi-Fi, rode o servidor na pasta `backend`:

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

No aplicativo, toque em **Testar a localização** e informe `IP_DO_COMPUTADOR:8000`. Para acompanhar na rua, informe
o endereço `https://` do túnel.

### Dados

Cada teste fica em um arquivo de `backend/data/`, fora do git. São dados de
localização de uma pessoa: apague-os quando não precisar mais.

## Design system

O tema, fazenda italiana, fica em `design-system/` e serve ao site e ao
aplicativo. As regras estão em [design-system/README.md](design-system/README.md);
os exemplos, em http://localhost:8000/#/design.

## Desenvolvimento

Testes do backend, na pasta `backend`, com o banco rodando. Eles usam um banco
próprio, `menuflow_test`, recriado a cada execução:

```bash
uv run python -m pytest
```

Os mesmos testes em SQLite, sem o Docker:

```bash
MENU_FLOW_TEST_DATABASE_URL=sqlite:// uv run python -m pytest
```

Depois de mudar `app/models.py`, crie a migração, revise o arquivo gerado e
aplique-a:

```bash
uv run alembic revision --autogenerate -m "O que mudou"
```

```bash
uv run alembic upgrade head
```

Refaça também o banco de teste da versão offline, e inclua o arquivo no commit:

```bash
uv run python -m app.demo --save-test-data
```

Para atualizar o mapa do repositório, baixe a cidade inteira e recorte o centro:

```bash
uv run python -m app.download_map && uv run python -m app.download_map --save-center
```

Frontend com recarga automática, na pasta `frontend`, com o backend rodando:

```bash
npm run dev
```

## Licença

MIT. As fontes, as bibliotecas e os dados do mapa têm licenças próprias, listadas
em [LICENCAS-DE-TERCEIROS.md](LICENCAS-DE-TERCEIROS.md).

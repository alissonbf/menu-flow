# menu-flow

Aplicação web de entregas para um único restaurante. Conecta cliente,
restaurante e entregador em um mesmo fluxo, do cardápio até a entrega.

> Projeto em fase inicial. Já existem o painel do restaurante, o pedido do
> cliente com Pix simulado e a entrega, com o aplicativo do entregador e o mapa
> ao vivo.

## Preparar

Requer Python 3.12, Node.js 24 e Docker.

```bash
docker compose up -d --wait
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/alembic upgrade head
cd ../frontend
npm ci
npm run build
```

O `compose.yaml` é só para desenvolvimento: o banco aceita conexões apenas deste
computador, na porta 5433, com uma senha pública. Para usar outro banco, defina
`MENU_FLOW_DATABASE_URL`, no formato
`postgresql+psycopg://usuario:senha@servidor/banco`.

## Painel do restaurante

Crie o primeiro acesso de dono, na pasta `backend`:

```bash
.venv/bin/python -m app.create_owner
```

Rode o servidor, também na pasta `backend`:

```bash
MENU_FLOW_SIMULATED_PAYMENT=1 .venv/bin/uvicorn app.main:app --port 8000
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

O mapa usa as imagens públicas do OpenStreetMap, sem chave nem custo. Elas são
para uso leve: com muitos acessos, contrate um servidor de mapas e troque o
endereço em `frontend/src/shared/LiveMap.tsx`.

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
.venv/bin/uvicorn app.main:app --port 8000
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
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile .certs/key.pem --ssl-certfile .certs/cert.pem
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
4. No caminho, anote a hora em que você abrir o Waze, receber uma ligação,
   apagar a tela ou perder o sinal.
5. Toque em **Encerrar** e veja o resultado na página de acompanhamento.

Repita em Android e em iPhone. O iPhone não informa a carga da bateria: anote
antes e depois.

### Aplicativo Android

Na web, o envio para quando a página sai da tela. O aplicativo em `courier-app`
continua enviando com outro aplicativo aberto ou com a tela apagada.

Para gerar o APK são necessários o JDK 21 e o SDK do Android, com as variáveis
`JAVA_HOME` e `ANDROID_HOME` definidas. Na pasta `courier-app`:

```bash
npm ci && npm run build && cd android && ./gradlew assembleDebug
```

O arquivo fica em `android/app/build/outputs/apk/debug/app-debug.apk`. Esta é
uma versão de teste: aceita servidor sem HTTPS, o que só deve ser usado em rede
confiável.

Para usar na mesma rede Wi-Fi, rode o servidor na pasta `backend`:

```bash
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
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
.venv/bin/python -m pytest
```

Depois de mudar `app/models.py`, crie a migração, revise o arquivo gerado e
aplique-a:

```bash
.venv/bin/alembic revision --autogenerate -m "O que mudou"
```

```bash
.venv/bin/alembic upgrade head
```

Frontend com recarga automática, na pasta `frontend`, com o backend rodando:

```bash
npm run dev
```

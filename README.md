# menu-flow

Aplicação web de entregas para um único restaurante. Conecta cliente,
restaurante e entregador em um mesmo fluxo, do cardápio até a entrega.

> Projeto em fase inicial. Por enquanto, o repositório contém só o protótipo do
> teste de localização: uma página web e um aplicativo Android.

## Teste de localização

Verifica se o navegador do celular consegue enviar a posição do entregador
durante uma entrega inteira, com a tela ligada. O resultado mostra as
interrupções, a precisão do GPS, os atrasos de envio e o gasto de bateria.

### Preparar

Requer Python 3.12 e Node.js 24.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cd ../frontend
npm ci
npm run build
```

### Rodar

Na pasta `backend`:

```bash
.venv/bin/uvicorn app.main:app --port 8000
```

A página abre em http://localhost:8000.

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

Abra `https://IP_DO_COMPUTADOR:8443` no celular e aceite o aviso de certificado.
Longe do Wi-Fi, as posições ficam guardadas no celular e são enviadas na volta,
desde que os dados do navegador não sejam apagados; o mapa ao vivo não funciona
nesse intervalo.

**De qualquer rede**, com um túnel temporário da Cloudflare:

```bash
docker run --rm --network host cloudflare/cloudflared:latest tunnel --url http://localhost:8000
```

O comando mostra um endereço `https://….trycloudflare.com`. Enquanto o túnel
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

No aplicativo, informe `IP_DO_COMPUTADOR:8000`. Para acompanhar na rua, informe
o endereço `https://` do túnel.

### Dados

Cada teste fica em um arquivo de `backend/data/`, fora do git. São dados de
localização de uma pessoa: apague-os quando não precisar mais.

## Desenvolvimento

Testes do backend, na pasta `backend`:

```bash
.venv/bin/python -m pytest
```

Frontend com recarga automática, na pasta `frontend`, com o backend rodando:

```bash
npm run dev
```

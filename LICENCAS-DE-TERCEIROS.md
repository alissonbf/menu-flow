# Licenças de terceiros

O código do menu-flow usa a licença MIT (arquivo `LICENSE`). Esta página lista o
que não foi feito para o projeto. Todas as licenças permitem uso comercial.

## No repositório

| Item | Autor | Licença |
| --- | --- | --- |
| `design-system/fonts/young-serif-*` | The Young Serif Project Authors | SIL OFL 1.1, em `young-serif-OFL.txt` |
| `design-system/fonts/alegreya-sans-*` | The Alegreya Sans Project Authors | SIL OFL 1.1, em `alegreya-sans-OFL.txt` |
| `courier-app/android/gradlew`, `gradlew.bat` e `gradle/wrapper/` | Autores do Gradle | Apache 2.0 |
| Estrutura de `courier-app/android/`, criada pelo Capacitor | Drifty Co. | MIT |
| `backend/app/map_center.zip`, mapa do centro de São Paulo | colaboradores do OpenStreetMap; montagem do Protomaps | ODbL 1.0, em `LICENCA.txt` dentro do zip |

As ilustrações dos pratos (`backend/app/demo_images/`), o ícone do aplicativo, os
padrões do tema e o QR Code foram feitos para o projeto. O som de pedido novo é
gerado pelo próprio navegador. Restaurante, pessoas, telefones e bancos são
inventados.

## Mapa

Na versão online, as imagens vêm dos servidores do OpenStreetMap, que têm uma
[política de uso](https://operations.osmfoundation.org/policies/tiles/). Na
offline, o servidor usa a região central, que vem no repositório, ou a cidade
inteira, que `app.download_map` grava em `backend/data/map/`:

- Dados: © colaboradores do OpenStreetMap, licença
  [ODbL](https://www.openstreetmap.org/copyright). **O crédito no canto do mapa é
  obrigatório: não o remova.** Quem distribuir os arquivos do mapa deve manter a
  mesma licença.
- Formato e estilo: Protomaps, licença BSD de 3 cláusulas.

## Bibliotecas, baixadas na instalação

O build grava os avisos das bibliotecas do site e das telas do aplicativo em
`licencas.md`, servido em `/licencas.md` e em `/entregador/licencas.md`. As do
backend trazem a licença no próprio pacote, em `.venv`; a do psycopg é a LGPL 3.

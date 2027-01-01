# Conector MCP de BORME API

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-bormeapi-borme-mcp-e870c69f/badge.svg)](https://www.tensorblock.co/mcp/servers/github-bormeapi-borme-mcp-e870c69f)

[![MCP Badge](https://lobehub.com/badge/mcp/bormeapi-borme-mcp)](https://lobehub.com/mcp/bormeapi-borme-mcp)
[![SealKeeper Service SEAL](https://api.sealkeeper.run/v1/agents/SGqDHdoesrZam8em3eFh3wRW3MRKsN1xHK1ho56RRlk/badge.svg)](https://sealkeeper.run/agents/bormeapi.com/mcp-bormeapi-com)

*English: [README.md](README.md)*

Conecte Microsoft Copilot, Claude, ChatGPT, Cursor, VS Code o cualquier
cliente MCP al servidor MCP alojado de **BORME API**: datos del Registro
Mercantil publicados en el BORME (Boletín Oficial del Registro Mercantil), con
más de 9,7 millones de eventos desde 2009, historial de sociedades, búsqueda de
sociedades por nombre, búsqueda por NIF, marcas y nombres comerciales, y
señales de riesgo.

El servidor está alojado en `mcp.bormeapi.com`; no tiene que instalar ni
ejecutar nada, y es la forma recomendada de conectarse. Este repositorio reúne
lo necesario a su alrededor: la configuración de cada cliente, una skill para
agentes, el vocabulario de tipos de acto y un servidor stdio local que da
acceso a los endpoints REST de BORME API, para los clientes que solo inician
servidores por stdio.

La guía completa y actualizada está en
[bormeapi.com/es/mcp](https://bormeapi.com/es/mcp). Si este README y esa
página no coinciden, prevalece la página.

## Dos formas de conectarse

**Clave de API: `https://mcp.bormeapi.com/mcp`**

- Transporte: Streamable HTTP. Cada petición recibe una respuesta JSON simple;
  no se mantiene ninguna sesión entre llamadas.
- Autenticación: su clave de API en la cabecera `X-API-Key`. Sin clave, se
  aplican los límites del plan gratuito.
- Para los clientes que pueden enviar una cabecera: Microsoft Copilot Studio,
  Claude Code, Cursor, VS Code, Claude Desktop (mediante mcp-remote) y
  cualquier otro cliente Streamable HTTP.

**OAuth: `https://mcp.bormeapi.com/mcp/oauth`**

- Para los asistentes con conectores personalizados que inician sesión
  mediante OAuth, como Claude.ai, ChatGPT o Copilot. No tiene que pegar
  ninguna clave de API en ningún sitio: inicie sesión con su cuenta de BORME
  API y la aplicación utilizará el plan de la cuenta que la autorizó.
- Esta URL del servidor requiere una cuenta de BORME API e ignora la cabecera
  `X-API-Key`. Sus llamadas comparten la cuota diaria de su clave de API con
  las llamadas a la API REST y a `/mcp` realizadas con esa clave.
- Si su cuenta no tiene ninguna clave de API activa, las herramientas
  devuelven un error que le remite a la página de su cuenta; vuelven a
  funcionar cuando su cuenta tiene una clave activa, sin necesidad de volver a
  conectar la aplicación.
- Si la aplicación no usa la conexión durante 30 días, tendrá que conectarla
  de nuevo. Puede desconectar la aplicación en cualquier momento en el
  apartado «Aplicaciones conectadas» de
  [su cuenta](https://bormeapi.com/es/account).
- Para desarrolladores de clientes: una llamada sin autenticar recibe `401`
  con
  `WWW-Authenticate: Bearer resource_metadata="https://mcp.bormeapi.com/.well-known/oauth-protected-resource/mcp/oauth"`.
  El servidor de autorización es `https://bormeapi.com` (metadatos en
  `/.well-known/oauth-authorization-server`), con registro dinámico de
  clientes, PKCE (`S256`) y el ámbito `mcp`.

Obtenga una clave de API en [su cuenta](https://bormeapi.com/es/account).

## Configure su cliente

### Claude.ai (OAuth)

1. Vaya a Customize > Connectors > Add custom connector.
2. Indique `https://mcp.bormeapi.com/mcp/oauth` como URL del servidor. Claude
   detecta cómo iniciar sesión y muestra Sign in now y Register
   automatically; mantenga esas opciones.
3. Pulse Add. Se abre nuestra página de acceso.
4. Inicie sesión con el enlace que le enviamos por correo electrónico y pulse
   Allow (Permitir, si la página se muestra en español).
5. De vuelta en Claude, si la página del conector indica que no tiene
   herramientas, recargue la página.

En los planes Team y Enterprise, un propietario añade el conector en
Organization settings.

Para usar su clave de API, indique `https://mcp.bormeapi.com/mcp`, elija No
sign-in y añada la cabecera `x-api-key` con su clave en Request headers.
Anthropic ofrece las cabeceras de petición en beta a un número limitado de
organizaciones; si no ve esa sección, use la configuración de Claude Desktop
que figura más abajo.

### ChatGPT (OAuth)

Las conexiones de ChatGPT a servidores MCP personalizados no pueden enviar una
cabecera con la clave de API, así que use OAuth:

1. En la versión web de ChatGPT, abra Plugins, pulse el botón **+** y elija
   Add custom MCP server.
2. Escriba un nombre, indique `https://mcp.bormeapi.com/mcp/oauth` en Server
   URL y elija OAuth como método de autenticación.
3. Lea el aviso de riesgo, marque «I understand and want to continue» y pulse
   Create as a plugin.
4. Abra el plugin, que aparece entre sus plugins personales o en el espacio de
   trabajo donde lo creó, y pulse el botón **+** para instalarlo.
5. Abra una conversación nueva, escriba `@` y seleccione el plugin. Si ve por
   separado las opciones Chat y Work, elija antes Work.

ChatGPT puede pedirle que inicie sesión al crear o instalar el plugin, o la
primera vez que lo use. Cuando lo haga, inicie sesión en su cuenta de BORME API
con el enlace que le enviamos por correo electrónico y pulse Allow (Permitir,
si la página se muestra en español).

Estos pasos siguen la documentación de OpenAI. Según OpenAI, las conexiones a
servidores MCP personalizados están disponibles en ChatGPT Business, Enterprise
y Edu. En Business solo pueden añadirlas los administradores y propietarios; en
Enterprise y Edu, los demás miembros necesitan el permiso de un administrador.

Sin OAuth, ChatGPT solo puede usar `https://mcp.bormeapi.com/mcp` sin clave,
con el plan gratuito.

### Microsoft Copilot Studio y Microsoft 365 Copilot (clave de API)

Estos pasos siguen la documentación de Microsoft. Pueden variar según su
inquilino (tenant) y sus directivas de prevención de pérdida de datos (DLP).

1. En Copilot Studio, abra el agente que vaya a usar y vaya a Herramientas >
   Agregar una herramienta > Nueva herramienta > Protocolo de contexto de
   modelo.
2. Indique el nombre del servidor (BORME API), una descripción y la URL del
   servidor: `https://mcp.bormeapi.com/mcp`
3. En el tipo de autenticación, seleccione Clave de API > Encabezado e
   indique `X-API-Key` como nombre. Pulse Crear; después, Crear una nueva
   conexión, introduzca su clave y seleccione Agregar al agente.
4. Pruebe primero el agente en Copilot Studio. Después, publíquelo y
   configure el canal Teams y Microsoft 365 Copilot, sujeto a los permisos y
   directivas de su organización. Si su organización tiene directivas de
   datos (DLP) en Power Platform, puede que un administrador tenga que
   permitir este conector.

### Claude Code (clave de API)

```bash
claude mcp add --transport http --scope user \
  --header "X-API-Key: SU_CLAVE" \
  borme https://mcp.bormeapi.com/mcp
```

`--scope user` deja el servidor disponible en todos sus proyectos; sin esa
opción, se añade solo al proyecto actual.

### Cursor (clave de API)

Añada esto a `~/.cursor/mcp.json` (todos los proyectos) o a
`.cursor/mcp.json` (un proyecto) y defina `BORME_API_KEY` en su entorno:

```json
{
  "mcpServers": {
    "borme": {
      "url": "https://mcp.bormeapi.com/mcp",
      "headers": { "X-API-Key": "${env:BORME_API_KEY}" }
    }
  }
}
```

### VS Code (clave de API)

Añada esto a `.vscode/mcp.json` en su espacio de trabajo. VS Code le pide la
clave la primera vez que se inicia el servidor:

```json
{
  "inputs": [
    {
      "type": "promptString",
      "id": "borme-api-key",
      "description": "BORME API key",
      "password": true
    }
  ],
  "servers": {
    "borme": {
      "type": "http",
      "url": "https://mcp.bormeapi.com/mcp",
      "headers": { "X-API-Key": "${input:borme-api-key}" }
    }
  }
}
```

### Claude Desktop (clave de API)

Añada el servidor a `claude_desktop_config.json` mediante
[mcp-remote](https://github.com/geelen/mcp-remote), un puente de terceros que
necesita Node.js:

```json
{
  "mcpServers": {
    "borme": {
      "command": "npx",
      "args": ["mcp-remote", "https://mcp.bormeapi.com/mcp",
               "--header", "X-API-Key:${BORME_API_KEY}"],
      "env": { "BORME_API_KEY": "SU_CLAVE" }
    }
  }
}
```

### Cualquier otro cliente Streamable HTTP (clave de API)

Envíe cada mensaje JSON-RPC con POST a `https://mcp.bormeapi.com/mcp`, con
`Content-Type: application/json`, una cabecera `Accept` que incluya
`application/json` y su clave en `X-API-Key`. Por ejemplo, para obtener la
lista de herramientas:

```bash
curl -s https://mcp.bormeapi.com/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "X-API-Key: SU_CLAVE" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

### Servidor stdio local

[`server.py`](server.py) es un servidor stdio local que da acceso a los
endpoints REST de BORME API; le recomendamos el servidor alojado en
mcp.bormeapi.com. Ofrece las mismas herramientas que el servidor alojado, con
los mismos nombres, títulos, descripciones, parámetros y anotaciones (todas
las herramientas son de solo lectura), copiados en [`tools.json`](tools.json).
Cada llamada a una herramienta realiza una o varias peticiones a
`https://api.bormeapi.com/v1/...`. No contiene datos; los directorios MCP
crean una imagen a partir de su [Dockerfile](Dockerfile) para listar las
herramientas.

- La versión v2.3.0 incluye las 19 herramientas del servidor alojado; la v2.2.0
  tiene 18, sin `account_status`.
- Para listar las herramientas no necesita clave ni conexión a la red.
- Para llamar a una herramienta necesita una clave de API, salvo con
  `list_act_types`, `registry_stats` y `account_status`: a diferencia del
  servidor MCP alojado, la API REST no ofrece un plan gratuito sin clave. Su
  clave gratuita está en su [cuenta](https://bormeapi.com/es/account).
  Indíquela en `BORME_API_KEY`.
- `daily_digest` y `registry_stats` devuelven menos campos que en el servidor
  alojado, porque la API REST no tiene un único endpoint que
  los proporcione: `daily_digest` devuelve el número de eventos del día, el
  grado de estructuración de su texto y hasta 200 anuncios concursales, y
  `registry_stats` devuelve la fecha de la última publicación y, con clave,
  el grado de estructuración del texto en los últimos 30 días de
  publicación.
- `search_events` con varios tipos de acto hace una petición por tipo, porque
  `GET /v1/events` admite un solo tipo de acto por petición, y combina las
  respuestas: esa página combinada no tiene `next_cursor`. Cada una de esas
  peticiones cuenta en la cuota diaria de su plan, de modo que una llamada con
  tres tipos de acto consume tres peticiones. Para paginar con `cursor`, pida
  un solo tipo de acto cada vez.
- No inicia sesión mediante OAuth.

Con Docker:

```bash
docker build -t borme-mcp .
docker run -i --rm -e BORME_API_KEY=SU_CLAVE borme-mcp
```

Con Python 3.12:

```bash
pip install -r requirements.txt
BORME_API_KEY=SU_CLAVE python server.py
```

Cuando el servidor alojado cambie sus herramientas, ejecute
`python scripts/update_tools.py` para regenerar `tools.json` y haga commit del
archivo actualizado. La CI falla mientras `tools.json` y el servidor alojado no
coincidan.

## Herramientas

- `search_companies`: busca sociedades por denominación actual o anterior y
  devuelve fichas ordenadas.
- `company_history`: la cronología registral de una sociedad: los actos
  publicados disponibles en su plan, del más reciente al más antiguo.
- `search_events`: busca anuncios del BORME por fecha, provincia, tipo de
  acto y denominación.
- `daily_digest`: un día de publicación en cifras, con sus anuncios
  concursales.
- `company_by_nif`: busca una sociedad por su NIF/CIF (plan Basic o
  superior).
- `brand_owner`: busca la sociedad a la que está vinculada una marca o un
  nombre comercial (plan Basic o superior).
- `company_brands`: marcas y nombres comerciales vinculados a una sociedad
  (plan Basic o superior).
- `recent_signals`: las señales de riesgo más recientes, como solicitudes de
  concurso o salidas masivas (plan Risk).
- `list_act_types`: los tipos de acto, con su etiqueta en inglés y el
  epígrafe original en español.
- `registry_stats`: tamaño y cobertura de los datos del registro.
- `account_status`: su plan, la cuota de hoy y lo que queda de ella, y el
  estado y la fecha de caducidad de su clave de API. Si la clave ha caducado,
  se ha revocado o está desactivada, la respuesta indica el estado de la clave
  (y la fecha de caducidad o de revocación, si está disponible) en lugar de un
  error.
- `company_snapshot`: la ficha de la sociedad con administradores y otros
  cargos, socio único y capital (plan Basic o superior).
- `company_signals`: las señales derivadas de una sociedad, con filtros por
  fecha y tipo (plan Pro o superior).
- `act_stats`: recuentos de actos por tipo, periodo y provincia, incluidas
  fusiones, escisiones y ampliaciones de capital (plan Pro o superior).
- `vat_check`: consulta la validez de un número de IVA de la UE (NIF-IVA)
  para operaciones intracomunitarias según VIES, en la fecha de comprobación
  indicada (plan Basic o superior).
- `company_grants`: las concesiones de ayudas públicas que constan en la BDNS
  para una sociedad (plan Basic o superior).
- `company_contracts`: las adjudicaciones de contratos públicos a una
  sociedad, recogidas en anuncios de contratación pública de España y de la
  UE (plan Basic o superior).
- `company_group`: la red identificada de sociedades vinculadas a una
  sociedad por relaciones de socio único (plan Pro o superior).
- `group_history`: los anuncios del BORME de todas las sociedades de esa red
  (plan Pro o superior).

La descripción y el esquema de parámetros de cada herramienta, tal como los
devuelve `tools/list`, explican sus parámetros. Están en inglés.

## Prompts y recursos

Además de las herramientas, el servidor alojado y el servidor stdio local
ofrecen **prompts**,
instrucciones predefinidas que su cliente puede ofrecerle (en Claude, desde el
menú **+**; en otros clientes, en la sección que muestre los prompts del
servidor), y **recursos**, datos de referencia que su cliente puede adjuntar
como contexto. Un prompt solo aporta las instrucciones: las llamadas a las
herramientas que genera se contabilizan en su plan de la forma habitual.

- `company_due_diligence` (company): un informe sobre la identificación de
  una sociedad, su historial publicado, los nombramientos de administradores
  y otros cargos y sus anuncios concursales, con el identificador del BORME
  de cada acto.
- `board_changes` (company, since): nombramientos, reelecciones, ceses y
  dimisiones, revocaciones y cancelaciones de oficio de nombramientos,
  opcionalmente desde una fecha.
- `new_companies_digest` (province, date): las sociedades cuyos actos de
  constitución se publicaron en el BORME en una fecha determinada, en una
  provincia o comunidad autónoma. Si omite date, se utiliza el último día de
  publicación disponible.
- `check_nif` (nif): a qué sociedad está vinculado un NIF/CIF en nuestros
  datos y sus actos publicados más recientes (plan Basic o superior).
- `visit_briefing` (company): un informe para preparar su visita a un cliente,
  con la ficha de la sociedad y su historial y señales de los últimos 24
  meses.

Los prompts indican al modelo que cite los identificadores del BORME, que
distinga una coincidencia de denominación de una identificación o una
titularidad confirmadas, y que no tome la falta de resultados como prueba de
que algo no existe.

- `borme://act-types`: los tipos de acto, tal como los devuelve
  `list_act_types`.
- `borme://provinces`: las provincias y comunidades autónomas que aceptan los
  filtros de provincia. Requiere `BORME_API_KEY`; sin clave, al leer el
  recurso se muestran instrucciones para obtener una clave de API gratuita.
- `borme://coverage`: hasta qué fecha están actualizados los datos, según
  `registry_stats` en este servidor.

Una plantilla de recurso recibe el slug de una sociedad:

- `borme://company/{slug}`: hasta 20 de los actos publicados más
  recientes de una sociedad, por su slug (por ejemplo
  `borme://company/vaz-metales-sl`), tal
  como los devuelve `company_history` con `limit` 20 y `order` `desc`, con
  las mismas reglas de su plan. En el servidor alojado sin clave de API, solo
  se pueden consultar los actos de los últimos 7 días; el servidor local
  requiere `BORME_API_KEY`. Para ver más actos, llame a `company_history`.

## Planes y límites

- **Sin clave o con clave gratuita:** 50 peticiones al día, eventos de los
  últimos 7 días, búsqueda de sociedades por nombre (primeros 5 resultados),
  historial de sociedades y resúmenes diarios dentro de esos 7 días, la lista
  de tipos de acto y las estadísticas del registro.
  No se muestran los nombres de personas físicas ni la calle y el número del
  domicilio social.
- **Basic:** 5.000 peticiones al día, 365 días de historial, búsqueda por
  NIF, el NIF en los resultados de la búsqueda de sociedades, y marcas y
  nombres comerciales.
- **Pro:** 50.000 peticiones al día y todo el historial desde 2009.
- **Risk:** 200.000 peticiones al día y la herramienta de señales de riesgo.

El servidor MCP utiliza la misma clave y la misma cuota diaria que la API
REST. Cada llamada a una herramienta cuenta como una petición en la cuota
diaria de su clave (o, sin clave, de su dirección IP). En el servidor
alojado, las llamadas a `list_act_types`, `registry_stats` y `account_status`
no consumen cuota. Los resultados tienen un máximo por llamada (por ejemplo,
200 eventos); pagine con `offset` cuando la herramienta lo ofrezca.

Planes y precios: [bormeapi.com/es#precios](https://bormeapi.com/es#precios).

## Datos

- Más de 9,7 millones de eventos desde 2009 del BORME-A (actos inscritos en
  el Registro Mercantil), actualizados cada día de publicación.
- Los resultados se basan en anuncios publicados en el BORME y otros datos
  públicos. Las asociaciones con marcas o NIF son coincidencias entre datos y
  no constituyen una confirmación jurídica.
- No se incluyen: cuentas anuales, anuncios del BORME-C (anuncios y avisos
  legales) ni anuncios publicados antes de 2009.

## En este repositorio

- [`skills/borme-registry-es`](skills/borme-registry-es/SKILL.md): una
  [Agent Skill](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
  que indica al agente qué herramienta usar, cómo encadenarlas y cómo
  presentar las respuestas. [`skills/borme-registry`](skills/borme-registry/SKILL.md)
  es la misma skill en inglés. Instale solo una de las dos. Para Claude Code:

  ```bash
  git clone https://github.com/bormeapi/borme-mcp.git
  mkdir -p ~/.claude/skills && cp -r borme-mcp/skills/borme-registry-es ~/.claude/skills/
  ```

  La skill necesita que el servidor MCP esté conectado.
- [`vocab/`](vocab/): el vocabulario de tipos de acto, cada valor con su
  epígrafe en español y su etiqueta en inglés.
- [`server.py`](server.py), [`prompts.py`](prompts.py),
  [`tools.json`](tools.json) y el [`Dockerfile`](Dockerfile): el servidor
  stdio local descrito más arriba, con sus prompts, recursos y plantilla de
  recurso;
  [`scripts/update_tools.py`](scripts/update_tools.py) regenera `tools.json`
  a partir del servidor alojado.

## Enlaces relacionados

- Guía MCP: [bormeapi.com/es/mcp](https://bormeapi.com/es/mcp)
- Documentación de la API REST: [bormeapi.com/es/docs](https://bormeapi.com/es/docs)
- Clientes de la API REST para Python y TypeScript: [bormeapi.com/es/sdk](https://bormeapi.com/es/sdk)
- Actor de Apify: [Spain Company Registry - BORME Events](https://apify.com/zon4a/spain-company-registry-borme-events)
- Este repositorio: [github.com/bormeapi/borme-mcp](https://github.com/bormeapi/borme-mcp)

## Licencia

El contenido de este repositorio se distribuye bajo la [licencia MIT](LICENSE).

Basado en datos de la Agencia Estatal Boletín Oficial del Estado
([boe.es](https://www.boe.es)), editora del BORME, reutilizados conforme a la
Ley 37/2007. Este servicio no está afiliado a la Agencia ni cuenta con su
respaldo.

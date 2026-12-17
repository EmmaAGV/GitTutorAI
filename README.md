# GitTutorAI

[Abrir el tutor](https://gittutorai.onrender.com) · [Ver la demostración de producción](https://github.com/EmmaAGV/GitTutorAI/blob/main/docs/demo.mp4)


[Desplegar en Render](https://render.com/deploy?repo=https://github.com/EmmaAGV/GitTutorAI)

## Versión web en la nube

1. Crea una clave en https://console.groq.com/keys en el plan gratuito.
2. Abre el enlace de despliegue o selecciona New > Blueprint en Render y conecta
   el repositorio EmmaAGV/GitTutorAI. Usa la rama main y render.yaml.
3. Comprueba que el servicio web y la base PostgreSQL indiquen Free. Si piden
   actualizar a un plan de pago, detente. Introduce GROQ_API_KEY como secreto
   en Render. Render genera GITTUTOR_SECRET_KEY, enlaza DATABASE_URL e impone
   GITTUTOR_SECURE_COOKIE para las cookies de sesión HTTPS. GROQ_MODEL es opcional.
4. Aplica el Blueprint. Cuando aparezca Live, abre la URL onrender.com,
   registra una cuenta docente sin reutilizar contraseñas y ejecuta las pruebas
   del final del documento. La primera carga puede tardar si el servicio duerme.
5. El PostgreSQL gratuito de Render caduca a los 30 días. Antes de la caducidad,
   exporta desde una máquina autorizada con pg_dump en formato personalizado
   y guarda el archivo cifrado fuera del repositorio. Para restaurar, usa
   pg_restore en otra base con pgvector. La plantilla bloquea conexiones externas,
   así que para una exportación local permite temporalmente solo tu IP y retírala
   al terminar. Consulta https://render.com/docs/free para las condiciones.

El servicio ejecuta cloud.py con Waitress. Flask comparte las rutas de autenticación
y chat con la versión local. PostgresSaver conserva los mensajes por thread_id
en PostgreSQL junto con las tablas de cuentas, conversaciones y guía. Al arrancar
se regeneran solo los fragmentos de la guía. La búsqueda utiliza pgvector y la
distancia coseno sobre vectores léxicos de 1024 componentes. Se ponderan palabras
y trigramas con hashing estable y se normalizan términos frecuentes de Git.
Esto permite ejecutar la recuperación con poca memoria y sin otra clave de API.
Puede perder paráfrasis sin palabras en común. Los tamaños de corte y las fuentes
son iguales a los de la versión local. Groq ejecuta openai/gpt-oss-20b y recibe
las preguntas, el contexto y los resultados de las herramientas. No envíes secretos.
El plan gratuito limita las consultas. Para ejecutar la versión local deja
DATABASE_URL sin definir y sigue las instrucciones siguientes.

## Versión local con Ollama y Qdrant

Tutor de Git y GitHub para principiantes en español. El agente se construye con
`create_agent` de LangChain. Decide cuándo buscar en la guía propia y cuándo
consultar la API de GitHub para obtener datos de un repositorio público.
Si el modelo local responde sin herramientas a una pregunta sobre Git,
el tutor hace una búsqueda de respaldo y vuelve a generar la respuesta con fuentes.

## Primera prueba en Windows

Desde PowerShell, con Python y Ollama instalados y Ollama abierto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen2.5:3b
ollama pull qwen3-embedding:0.6b
.\.venv\Scripts\python.exe -X utf8 tutor.py index
.\.venv\Scripts\python.exe -X utf8 tutor.py ask "¿Cómo corrijo el mensaje del último commit local? Usa la guía."
.\.venv\Scripts\python.exe -X utf8 tutor.py ask "Consulta GitHub para saber qué licencia tiene pallets/flask."
```

## Recuperación y configuración

La guía está dividida por tema. Dentro de cada tema se usan fragmentos de hasta
650 caracteres y 90 de solapamiento cuando un tema necesita más de un fragmento.
Así cada resultado conserva una explicación o ejemplo breve y, en temas largos,
el contexto alrededor de los cortes. Cada pasaje conserva el archivo, la sección
y la revisión de la guía. Vuelve a indexarla si la editas.

Qdrant guarda los vectores localmente en `data/vectors`. Configura `QDRANT_URL`
y, si el servicio lo requiere, `QDRANT_API_KEY` para usar un servidor externo.
Puedes elegir modelos y host de Ollama con `OLLAMA_CHAT_MODEL`,
`OLLAMA_EMBEDDING_MODEL` y `OLLAMA_BASE_URL`. Si cambias el modelo de embeddings,
usa una colección nueva para mantener los vectores en un mismo espacio.

## Chat web local

Con la guía ya indexada, inicia el servidor desde la raíz:

```powershell
.\.venv\Scripts\waitress-serve.exe --listen=127.0.0.1:5181 web_app:app
```

Abre [GitTutorAI](http://127.0.0.1:5181/), crea una cuenta de prueba y haz una
pregunta. Al volver a entrar, selecciona la conversación en **Historial**.
El backend comprueba la propiedad de cada conversación antes de consultar
el checkpoint persistente de LangGraph por `thread_id`. Las contraseñas
se guardan como hashes y el navegador recibe una cookie de sesión.

Las cuentas y el índice de conversaciones viven en `data/app.sqlite`.
Los mensajes y las fuentes recuperadas se guardan en `data/checkpoints.sqlite`.
En local la clave de sesión se genera en `data/session.key`. Para una instancia
HTTPS, configura `GITTUTOR_SECRET_KEY` y `GITTUTOR_SECURE_COOKIE=1` en el entorno.
El despliegue público requiere un modelo accesible desde el servidor y
almacenamiento persistente.

## Arquitectura y alcance

El navegador usa JSON y una cookie de sesión firmada para comunicarse con
Flask servido por Waitress. El servidor valida el token CSRF y la propiedad
del hilo antes de acceder a SqliteSaver. Cada conversación tiene un UUID.
El agente creado con LangChain recibe el historial y dos herramientas.

- buscar_guia transforma la pregunta con Ollama y busca por coseno los tres
  pasajes más cercanos en Qdrant. Filtra por la revisión SHA-256 de la guía.
  La interfaz muestra los pasajes devueltos, aunque el modelo omita la cita.
  En la web las preguntas con ciertos términos de Git sin nombre de repositorio
  recuperan la guía antes de invocar al modelo.
- consultar_github permite únicamente leer metadatos públicos en api.github.com.
  El modelo decide cuándo usarla. La aplicación valida propietario/nombre.
  El prompt indica que los resultados son datos y prohíbe ejecutar comandos.

## Despliegue propuesto en una máquina virtual Linux

1. Prepara una máquina con Docker Engine y Compose v2, disco persistente y
   memoria para ambos modelos. Apunta un dominio a su IP. Habilita TCP 80 y 443
   para Caddy y restringe el acceso administrativo. No publiques Ollama.
2. Clona el repositorio y entra en su raíz. Crea allí un archivo .env privado
   (permisos 600) con DOMAIN (solo nombre de host) y GITTUTOR_SECRET_KEY
   (genera la clave con openssl rand -hex 32). No subas ese archivo.
3. Ejecuta docker compose config --quiet y docker compose up -d --build.
   El servicio descarga obtiene los dos modelos. La web indexa la guía
   al iniciar y Caddy gestiona HTTPS. Comprueba docker compose ps -a y
   docker compose logs --tail 50 web. La descarga debe finalizar con código 0.
4. Abre el dominio por HTTPS. Registra un usuario de prueba exclusivo del
   docente y comparte sus credenciales por un canal privado. Comprueba las
   tres consultas sugeridas y abre la primera después de cerrar la sesión.
   Reinicia con docker compose restart web y verifica de nuevo el historial.
5. Conserva copias de los volúmenes datos y certificados. Evita eliminar
   volúmenes al actualizar. Una sola instancia de web gestiona SQLite y
   Qdrant local. Antes de abrir el registro a gran escala añade límites de
   peticiones y supervisa consumo de CPU, almacenamiento y errores.

El archivo Compose configura internamente OLLAMA_BASE_URL y
GITTUTOR_SECURE_COOKIE. No requiere claves de inferencia. El modo local
usa HTTP, por lo que debes dejar sin definir la cookie segura en localhost.
La instalación con Docker está preparada para validación en la nube.

## Validación

Con el entorno Python activo, ejecuta python -m unittest -v. Estas pruebas
no necesitan red y comprueban acceso entre cuentas, sesión, CSRF y entradas
inválidas para GitHub. Para comprobar los modelos usa el chat real.

| Prueba | Resultado que se debe verificar |
| --- | --- |
| Corregir el último commit local | Aparece la sección correspondiente y se puede leer el pasaje |
| Consultar la licencia de pallets/flask | Aparece el indicador de la API y la licencia devuelta |
| Cerrar sesión y volver a abrir el hilo | Se recuperan la respuesta y las fuentes |
| Entrar con otra cuenta | El historial anterior no aparece |

La guía cubre cinco temas. La similitud no garantiza pertinencia. Comprueba
los comandos antes de aplicarlos. El servidor procesa una inferencia a la
vez y la API externa puede fallar o aplicar cuotas.

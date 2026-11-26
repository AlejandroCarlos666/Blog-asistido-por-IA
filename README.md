# Blog Editorial Local
Sistema local para crear artículos informativos con asistencia de Ollama, revisarlos manualmente y moderar comentarios mediante una política editorial. El diseño prioriza neutralidad, revisión humana y trazabilidad.

![Blog](/images/blog.png)



## Objetivo

El usuario aporta un tema y líneas iniciales. FastAPI solicita a un modelo local un borrador estructurado; el editor corrige el resultado; publica únicamente bajo decisión humana; y los comentarios pasan por clasificación automática y pueden ser revisados por un administrador o editor.

## Decisiones técnicas

- **FastAPI:** backend ligero para API REST, validación con Pydantic y operaciones asíncronas.
- **SQLite:** persistencia local de usuarios, sesiones, artículos, comentarios y registros de moderación. No requiere servidor externo y es apropiada para una aplicación de escritorio o una instalación pequeña.
- **JavaScript Vanilla:** interfaz sin dependencias frontend ni proceso de compilación. Reduce complejidad para el primer MVP.
- **Ollama:** modelo local que evita enviar borradores o comentarios a servicios externos. El modelo instalado y configurado es `qwen2.5-coder:3b`, configurable con `OLLAMA_MODEL`.
- **Revisión humana obligatoria:** Ollama nunca publica artículos ni decide de forma definitiva sobre personas. Las decisiones pueden quedar pendientes y el moderador las modifica desde la cola.
- **Fallback sin IA:** si Ollama no está disponible, los comentarios quedan pendientes y la creación de borradores devuelve un error controlado.
- **Contraseñas locales:** PBKDF2 con HMAC-SHA256 y salt aleatorio. Para producción deben añadirse HTTPS, cookies seguras y una gestión de sesiones más robusta.

## Arquitectura

```text
├── backend/
│   ├── database.py       Esquema SQLite, conexión y usuarios iniciales
│   └── main.py           API, autenticación, Ollama y reglas editoriales
├── frontend/
│   ├── index.html        Vistas pública, editorial y de moderación
│   ├── css/styles.css    Diseño responsivo e no agresivo
│   └── js/app.js         Comunicación con la API y navegación
├── data/blog.db          Base de datos creada automáticamente
├── requirements.txt
└── README.md
```

## Modelo de datos

- `users`: identidad, rol (`admin`, `editor`, `reader`) y estado.
- `sessions`: token Bearer asociado a un usuario activo.
- `articles`: título, tema, contenido Markdown, resumen, etiquetas y estado.
- `comments`: texto, clasificación, gravedad, confianza, decisión y autor visible.
- `moderation_log`: historial de cambios realizados por moderadores humanos.

## Flujo de uso

### 1. Iniciar la aplicación

Instala Ollama y descarga el modelo:

```powershell
ollama pull qwen2.5-coder:3b
ollama serve
```

Instala y arranca la aplicación:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

Abre `http://127.0.0.1:8000`.

### 2. Crear un artículo

1. El editor inicia sesión.
2. Selecciona **Editor**.
3. Introduce tema, líneas iniciales y un título opcional.
4. FastAPI envía un prompt estructurado a Ollama.
5. Ollama devuelve JSON con título, resumen, Markdown y etiquetas.
6. El editor corrige el borrador.
7. Puede guardarlo como borrador o publicarlo.

No se ejecutan publicaciones automáticas.

### 3. Participar desde el blog

1. Un visitante lee un artículo publicado.
2. Escribe un alias público y un comentario.
3. FastAPI consulta a Ollama con una instrucción estricta de clasificación.
4. El resultado incluye categoría, gravedad, decisión, confianza y motivo.

Decisiones iniciales:

- Comentario respetuoso o crítica constructiva: aprobado.
- Insultos o acoso: pendiente o revisión.
- Racismo, homofobia, xenofobia, amenazas o discurso discriminatorio: rechazado o enviado a revisión.
- Gravedad alta o Ollama fuera de servicio: siempre pendiente.

### 4. Moderar comentarios

El administrador o editor abre **Moderación** y puede aprobar, mantener pendiente o rechazar. La acción del moderador se guarda en `moderation_log` junto con el usuario que decidió y el motivo.

## Política editorial

No se confunde la crítica de una idea o institución con el ataque dirigido a una persona por su raza, etnia, sexo u orientación sexual. La política permite opiniones controvertidas sin agresión y distingue hechos de opiniones.

Ollama es una herramienta de apoyo, no una autoridad final: los modelos pueden interpretar mal el contexto. La lista de categorías complementa la revisión humana y no debe usarse como sustituto de ella.

## Usuarios iniciales

- Administrador: `admin` / `admin123`
- Lectora de prueba: `lectora` / `lectora123`

Estas credenciales son únicamente para desarrollo local. Deben cambiarse antes de exponer el sistema en una red.

## Endpoints principales

| Método | Ruta | Función |
|---|---|---|
| POST | `/api/login` | Crear sesión |
| POST | `/api/articles/generate` | Crear borrador con Ollama |
| GET | `/api/articles` | Listar artículos |
| POST/PUT | `/api/articles` y `/api/articles/{id}` | Crear o editar artículo |
| POST | `/api/comments` | Enviar y clasificar comentario |
| GET | `/api/articles/{id}/comments` | Consultar comentarios aprobados |
| GET | `/api/comments` | Cola editorial |
| POST | `/api/comments/{id}/moderate` | Registrar decisión humana |

## Seguridad y siguientes pasos

Antes de publicar fuera del equipo local: cambiar las credenciales iniciales, añadir HTTPS, limitar solicitudes, registrar IP o identificadores de abuso, incorporar recuperación de contraseña y revisar los permisos por rol. SQLite es adecuada para el MVP; para varios procesos concurrentes o acceso desde varios equipos puede migrarse a PostgreSQL sin cambiar la organización general.

## Versiones compatibles

El proyecto acepta FastAPI 0.115–0.119, Uvicorn 0.34–0.38, Pydantic 2.10–2.x y HTTPX 0.28.x. `sqlite3` es el módulo estándar incluido en Python, no un paquete pip. SQLite 3.49 puede utilizarse mediante la API Python correspondiente.

Puedes comprobar el entorno activo con:

```powershell
python -m pip show fastapi uvicorn pydantic httpx
python -c "import sqlite3; print(sqlite3.sqlite_version)"
```

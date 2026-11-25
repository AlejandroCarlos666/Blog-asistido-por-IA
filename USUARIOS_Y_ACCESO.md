# Usuarios, inicio de sesión y permisos

## Estado actual del sistema

La primera versión no incluye un formulario público de registro. Esto permite probar el sistema desde el primer momento sin exigir contraseñas, correos electrónicos ni recuperar cuentas.

Al arrancar, FastAPI inicializa la base de datos SQLite y crea si no existen dos cuentas locales:

| Usuario | Contraseña | Rol | Uso |
|---|---|---|---|
| `admin` | `admin123` | Administrador | Pruebas completas del panel editorial |
| `lectora` | `lectora123` | Lectora | Pruebas como participante de lectura |

Estas credenciales son datos de demostración para el equipo local. Deben cambiarse antes de distribuir la aplicación o exponerla fuera del equipo privado.

## ¿Cómo iniciar sesión si todavía no me registré?

No es necesario registrarse en la versión actual.

1. Abre `http://127.0.0.1:8000`.
2. Pulsa **Iniciar sesión**.
3. Selecciona una cuenta de prueba existente.
4. Para probar todas las funciones administrativas, usa `admin` y `admin123`.
5. Pulsa **Entrar**.

El servidor busca el usuario en SQLite, verifica la contraseña con una derivación PBKDF2 y genera un token aleatorio. El navegador guarda temporalmente ese token en `localStorage` y lo envía a los endpoints protegidos con una cabecera `Authorization: Bearer ...`.

Si pulsas de nuevo el botón de acceso cuando ya existe una sesión, el sistema solicita el cierre de sesión y elimina la sesión activa.

### Restricción importante

El usuario no puede iniciar sesión si:

- El nombre o la contraseña son incorrectos.
- La cuenta fue marcada como `suspended`.
- El token ya no existe en la tabla `sessions` o fue cerrado.

## Participación sin cuenta

La lectura y el envío de comentarios no exigen una cuenta registrada.

Un visitante puede:

- Leer todos los artículos publicados.
- Escribir un nombre público opcional. Si no escribe uno, se utiliza `Anónimo`.
- Enviar un comentario.

El comentario puede quedar aprobado, pendiente o rechazado después del análisis. Los visitantes no pueden editar comentarios, moderarlos ni aprobarlos.

La identidad anónima no tiene persistencia fiable ni cuenta propia. Por eso está pensada únicamente para una primera versión local o como dato de prueba.

## Roles definidos

La base de datos contempla tres roles: `admin`, `editor` y `reader`. Además, existe la categoría de visitante, que no guarda cuenta.

### Visitante

**Puede:**

- Consultar la página pública.
- Leer artículos con estado `published`.
- Ver comentarios ya aprobados.
- Enviar comentarios con alias o como `Anónimo`.

**No puede:**

- Crear artículos.
- Publicar borradores.
- Revisar comentarios pendientes.
- Cambiar usuarios o roles.
- Ver borradores.

### Lectora o lector: `reader`

El rol `reader` representa a una persona con cuenta que participa en el blog.

**Puede:**

- Realizar las acciones de un visitante.
- Identificarse mediante su cuenta.
- Asociar los comentarios enviados a su usuario interno.
- Cerrar sesión.

**No puede:**

- Crear o modificar artículos.
- Usar el panel editorial.
- Moderar comentarios.
- Cambiar el estado de otros usuarios.

La cuenta de prueba `lectora` utiliza este rol.

### Editor: `editor`

El rol está preparado en SQLite y en la autorización del backend, pero no se crea como cuenta predeterminada.

**Puede:**

- Leer artículos públicos y privados desde los endpoints internos.
- Crear borradores mediante el tema y las líneas iniciales.
- Solicitar borradores a Ollama.
- Modificar título, resumen, contenido, etiquetas y estado de un artículo.
- Guardar artículos como borrador.
- Publicar artículos después de la revisión humana.
- Consultar comentarios y su análisis.
- Aprobar, mantener pendientes o rechazar comentarios.
- Registrar decisiones en `moderation_log`.

**No puede:**

- Gestionar cuentas o roles, salvo que se implementen endpoints adicionales.
- Cambiar su propio rol mediante la interfaz actual.

El permiso se controla en el backend mediante `require_editor`, que acepta `admin` y `editor`.

### Administrador: `admin`

**Puede realizar todas las acciones del editor y además:**

- Mantener el control global del sistema.
- Gestionar la cuenta administrativa en SQLite.
- Suspender o activar usuarios cuando se implemente la gestión administrativa.
- Supervisar todas las decisiones editoriales y de moderación.
- Revisar el registro completo de cambios de moderación.

Actualmente el panel tiene las capacidades generales de administración, pero todavía no incluye pantallas completas para crear usuarios, cambiar roles o suspender cuentas. La arquitectura de SQLite y el campo `role` dejan preparada esta ampliación.

## Qué puede hacer cada rol

| Acción | Visitante | Reader | Editor | Admin |
|---|:---:|:---:|:---:|:---:|
| Leer artículos publicados | Sí | Sí | Sí | Sí |
| Leer borradores | No | No | Sí | Sí |
| Comentar con alias o sin registro | Sí | Sí | Sí | Sí |
| Asociar comentario a una cuenta | No | Sí | Sí | Sí |
| Crear borrador con Ollama | No | No | Sí | Sí |
| Editar artículo | No | No | Sí | Sí |
| Publicar artículo | No | No | Sí | Sí |
| Moderar comentarios | No | No | Sí | Sí |
| Cambiar roles o suspender cuentas | No | No | No | Sí* |

`*` El control por rol existe en la base de datos y en la autorización editorial, pero las operaciones de administración todavía no tienen interfaz ni endpoints completos.

## Qué significa cada estado

### Usuarios

- `active`: puede iniciar sesión y participar según su rol.
- `suspended`: la sesión deja de aceptarse y no puede acceder como usuario activo.

### Artículos

- `draft`: borrador interno que no aparece en la página pública.
- `published`: visible para visitantes y lectores.

### Comentarios

- `approved`: visible bajo el artículo.
- `pending`: oculto hasta que un moderador tome una decisión.
- `rejected`: oculto y no publicado.

## Cómo se toma una decisión de moderación

1. Un visitante o usuario envía el comentario.
2. Ollama devuelve una clasificación auxiliar.
3. FastAPI conserva categoría, gravedad, confianza y motivo.
4. Si Ollama falla o la gravedad es alta, el comentario queda pendiente.
5. Un editor o administrador puede aprobar, mantener pendiente o rechazarlo.
6. La decisión humana se guarda en `moderation_log`.

Un usuario no puede publicar un comentario discriminatorio automáticamente solo porque Ollama haya devuelto una decisión favorable.

## Opción futura: registro público

Para una distribución pública conviene añadir un endpoint de registro con:

- Nombre público.
- Usuario único.
- Correo electrónico verificable.
- Contraseña fuerte.
- Confirmación o recuperación por correo.
- Registro automático con rol `reader`.
- Protección contra spam y intentos repetidos.
- Política de privacidad y consentimiento.
- Aviso de cookies cuando corresponda.

Un rol de editor o administrador no debería asignarse automáticamente durante el registro. Esa asignación debe realizarla un administrador existente.

## Cuentas de demostración seguras

Las cuentas actuales sirven para aprender y probar:

```text
Administrador: admin / admin123
Lectora:       lectora / lectora123
```

En una versión pública se deben eliminar las contraseñas visibles de la interfaz, cambiarlas y revisar que no aparezcan en el código o la documentación de instalación. Para desarrollo local, conviene que cada equipo cambie primero la contraseña del administrador desde SQLite o mediante una función de cambio de contraseña.

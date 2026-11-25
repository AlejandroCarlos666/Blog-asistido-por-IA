# Conexión de FastAPI con Ollama

## Arquitectura de la conexión

El backend no carga ni ejecuta directamente el modelo. Ollama funciona como un servidor local y FastAPI se comunica con él mediante HTTP.

```text
Navegador
  -> FastAPI /api/articles/generate o /api/comments
  -> Ollama POST http://127.0.0.1:11434/api/generate
  -> Modelo qwen2.5-coder:3b
  -> JSON devuelto por el modelo
  -> FastAPI valida y guarda el resultado
```

Esta separación permite que FastAPI continúe siendo responsable de autenticación, permisos, SQLite, validación y decisiones de publicación o moderación.

## Modelo instalado

En este equipo se confirmó que Ollama tiene instalado:

```text
qwen2.5-coder:3b
```

El backend utiliza actualmente ese modelo como valor predeterminado:

```python
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:3b")
```

Para revisar los modelos disponibles:

```powershell
ollama list
```

Para cambiar temporalmente el modelo desde PowerShell:

```powershell
$env:OLLAMA_MODEL = "qwen2.5-coder:3b"
uvicorn backend.main:app --reload
```

Para cambiar la URL de Ollama:

```powershell
$env:OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
uvicorn backend.main:app --reload
```

Las variables configuradas dentro de una terminal solo aplican a los procesos iniciados desde esa misma terminal.

## Cómo FastAPI llama al modelo

La función principal usa `httpx` de forma asíncrona:

```python
payload = {
    "model": OLLAMA_MODEL,
    "prompt": prompt,
    "stream": False,
    "format": "json"
}

response = await httpx.AsyncClient(timeout=90).post(
    OLLAMA_URL,
    json=payload,
)
```

Los dos flujos actuales son:

1. **Generación de artículos:** tema y líneas iniciales enviados a Ollama para obtener título, resumen, contenido Markdown y etiquetas.
2. **Moderación de comentarios:** contenido enviado a Ollama para obtener categoría, gravedad, decisión recomendada, confianza y motivo.

Las respuestas deben llegar como JSON. Ollama produce texto; el backend lo convierte con `json.loads` y verifica los campos necesarios.

## Confirmar que Ollama está activo

En PowerShell:

```powershell
Invoke-RestMethod "http://127.0.0.1:11434/api/tags"
```

Una respuesta que muestre el arreglo `models` confirma que Ollama está escuchando.

También puede comprobarse una generación:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:11434/api/generate" -ContentType "application/json" -Body '{"model":"qwen2.5-coder:3b","prompt":"Responde solo con {\"estado\":\"ok\"}","stream":false,"format":"json"}'
```

## Error: el puerto 11434 ya está ocupado

Si aparece:

```text
listen tcp 127.0.0.1:11434: bind: Solo se permite un uso de cada dirección de socket
```

significa que Ollama ya está ejecutándose y ya abrió el puerto. No es necesario iniciar otro proceso `ollama serve`.

En este equipo se confirmó que el puerto ya responde y que Ollama está escuchando en:

```text
127.0.0.1:11434
```

Compruébalo con:

```powershell
Invoke-RestMethod "http://127.0.0.1:11434/api/tags"
Get-NetTCPConnection -LocalPort 11434 -State Listen
```

### Solución normal

Si Ollama responde, no ejecutes `ollama serve` nuevamente. Simplemente inicia FastAPI:

```powershell
uvicorn backend.main:app --reload
```

### Si Ollama no responde pero el puerto está ocupado

Primero identifica el proceso:

```powershell
Get-NetTCPConnection -LocalPort 11434 -State Listen |
  Select-Object OwningProcess,
    @{Name="Proceso";Expression={(Get-Process -Id $_.OwningProcess).ProcessName}}
```

No debes finalizar procesos del sistema sin confirmar su origen. En Windows, Ollama normalmente puede ejecutarse como aplicación de escritorio o servicio local. Si reiniciar Ollama fuera necesario:

```powershell
Stop-Process -Name "ollama" -Force
ollama serve
```

Pero solo utiliza ese cierre si Ollama está roto o no responde. Después ejecuta FastAPI en otra terminal.

## Reiniciar la combinación completa

Terminal 1:

```powershell
ollama serve
```

Si da el error de puerto ocupado y la API responde, termina allí y considera Ollama ya iniciado.

Terminal 2:

```powershell
cd "C:\Users\aleja\Desktop\Carrera\3ro\IA"
uvicorn backend.main:app --reload
```

Navegador:

```text
http://127.0.0.1:8000
```

Verificar backend:

```text
http://127.0.0.1:8000/api/health
```

La respuesta debe incluir el modelo configurado.

## Comprobar Ollama desde el backend

El endpoint de salud actual devuelve:

```json
{
  "status": "ok",
  "ollama_model": "qwen2.5-coder:3b"
}
```

Esto confirma qué modelo está configurado, pero no confirma por sí solo que Ollama esté activo. La herramienta de generación realiza una llamada real.

## Gestión de errores

Si Ollama no está disponible:

- La creación de borradores devuelve HTTP 503.
- El análisis de comentarios devuelve un estado pendiente.
- Ningún comentario queda aprobado ni rechazado automáticamente por ausencia del modelo.

Esto es el comportamiento seguro para evitar publicar o moderar sin evidencia.

## Importante para el editor

Ollama no garantiza hechos, fechas, cifras ni citas. El modelo solo produce apoyos de edición.

La política segura es:

- Ollama genera borradores.
- El editor verifica las afirmaciones y corrige el texto.
- Ollama propone una clasificación.
- El moderador decide finalmente sobre comentarios sensibles.
- La decisión humana queda registrada en SQLite.

## Problemas frecuentes

| Síntoma | Causa probable | Acción |
|---|---|---|
| `connection refused` | Ollama no está iniciado | Ejecutar `ollama serve` |
| Puerto ocupado | Ollama ya está iniciado | No volver a iniciar el servidor |
| Modelo no encontrado | Nombre distinto al instalado | Ejecutar `ollama list` y ajustar `OLLAMA_MODEL` |
| Respuesta incompleta | El modelo no siguió el JSON solicitado | Reintentar con un modelo más adecuado o endurecer el prompt |
| HTTP 503 | Ollama tardó o no respondió | Revisar el proceso y la URL |
| Comentario pendiente | Ollama falló o existe gravedad alta | Moderar manualmente |

## Recomendación

Para este proyecto conviene mantener Ollama como servicio local permanente y arrancar FastAPI únicamente cuando se necesita usar el blog.

No es necesario iniciar Ollama cada vez si ya está ejecutándose. El punto crítico es que el puerto `11434` esté disponible y que el modelo configurado coincida exactamente con `ollama list`.

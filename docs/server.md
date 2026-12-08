# Despliegue en este ordenador

La configuración publica la API en `https://api.lracloudops.com`, termina TLS
con Caddy y mantiene PostgreSQL sin puertos públicos. El ordenador debe quedar
encendido y conectado a Internet.

## Requisitos de red

1. Crea un registro DNS `A` para `api.lracloudops.com` con la IP pública de
   este ordenador. Si publicas un registro `AAAA`, asegúrate también de que
   IPv6 llega a este equipo.
2. En el router, reenvía los puertos TCP `80` y `443` a la IP local fija de este
   ordenador. Permite esos puertos en el firewall del sistema.
3. Comprueba que el proveedor de Internet permite conexiones entrantes; CGNAT
   requiere solicitar una IP pública o usar un túnel de entrada.

## Arranque

```bash
cp .env.example .env
```

Configura `API_KEY`, `POSTGRES_PASSWORD` y, si vas a validar webhooks de Retell,
`RETELL_API_KEY` marcada para webhooks en `.env`. Usa secretos únicos. La configuración genera la URL
de conexión codificando la contraseña, así que admite caracteres especiales.
En esta receta de un solo servidor, `DATABASE_HOST=db` indica al runtime que
construya la URL para el contenedor PostgreSQL usando `POSTGRES_PASSWORD`.
Cuando se usa una base gestionada, configura `DATABASE_URL` directamente,
omite `DATABASE_HOST` y exige `sslmode=verify-full`; la URL directa no se
reescribe. Esta receta Compose sigue incluyendo PostgreSQL local, por lo que un
despliegue gestionado requiere una configuración Compose que no arranque ese
servicio.

Puedes generar valores compatibles con URL y Compose con:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Ejecuta el comando por separado para cada secreto; no reutilices el mismo valor.

Desde la raíz del proyecto:

```bash
docker compose -f docker-compose.server.yml up -d --build
docker compose -f docker-compose.server.yml ps
```

Caddy solicita y renueva el certificado TLS cuando el DNS ya apunta a este
ordenador y los puertos `80` y `443` son accesibles desde Internet. Comprueba
`https://api.lracloudops.com/health`. Para ver los registros:

```bash
docker compose -f docker-compose.server.yml logs -f api caddy
```

Los valores de ejemplo que empiezan por `cambiar_por_` no son credenciales
válidas y la API los rechaza. Antes de exponer el servicio, genera secretos
aleatorios de al menos 32 caracteres y guárdalos fuera del repositorio. En el
modo de producción, la API no inicia si faltan `API_KEY` o
`POSTGRES_PASSWORD`, si tienen menos de 32 caracteres, o si la clave de Retell
está definida con menos de 32 caracteres. Las rutas `/docs`, `/redoc` y
`/openapi.json` quedan desactivadas. La cuenta del proceso API dentro del
contenedor no tiene privilegios de root.

La base de datos queda en el volumen `server_postgres_data`. No uses `down -v`
salvo que quieras borrar los datos.

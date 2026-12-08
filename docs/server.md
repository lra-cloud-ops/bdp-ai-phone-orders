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

Configura `API_KEY`, `POSTGRES_PASSWORD` y, si vas a recibir llamadas de Retell,
`RETELL_API_KEY` en `.env`. Usa secretos únicos. Para la contraseña de PostgreSQL
elige caracteres alfanuméricos, `_` o `-`, ya que también se incorpora a la URL
de conexión de Docker Compose. La configuración de servidor sustituye
`DATABASE_URL` por la dirección interna del contenedor PostgreSQL.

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

La base de datos queda en el volumen `server_postgres_data`. No uses `down -v`
salvo que quieras borrar los datos.

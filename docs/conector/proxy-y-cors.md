# Configuración del proxy inverso y CORS para `/mcp` y OAuth

Para que Claude (`claude.ai`, Desktop, Claude Code), ChatGPT/Codex, Google Antigravity y VS Code/Copilot puedan descubrir el servidor OAuth y hablar con `/mcp` en producción o staging, el proxy público tiene que mandar las rutas de protocolo al **backend FastAPI** (`127.0.0.1:8000`) y dejar la pantalla humana de consentimiento en el **panel Next.js** (`127.0.0.1:3000`).

> **Nota:** este documento solo describe la configuración; no se modificó ningún servidor ni archivo de entorno.

---

## 1. Mapa exacto de rutas públicas

| Ruta pública | Destino interno | Notas críticas |
|---|---|---|
| `POST /mcp`, `GET /mcp`, `DELETE /mcp`, `OPTIONS /mcp` | Backend (`127.0.0.1:8000`) | **Sin barra final** (`/mcp`, nunca redirigir `307` a `/mcp/`) y **sin buffering** de respuestas (Streamable HTTP / SSE). |
| `POST /oauth/register`, `OPTIONS /oauth/register` | Backend (`127.0.0.1:8000`) | Registro dinámico de clientes (RFC 7591), con rate limit por IP real (`X-Forwarded-For`). |
| `POST /oauth/token`, `OPTIONS /oauth/token` | Backend (`127.0.0.1:8000`) | Canje de código + PKCE S256 y rotación de `refresh_token`. |
| `POST /oauth/revoke`, `OPTIONS /oauth/revoke` | Backend (`127.0.0.1:8000`) | Revocación de tokens (RFC 7009). |
| `GET /.well-known/oauth-authorization-server`, `OPTIONS ...` | Backend (`127.0.0.1:8000`) | Metadatos RFC 8414 (`registration_endpoint`, `client_id_metadata_document_supported: true`, scopes). |
| `GET /.well-known/oauth-protected-resource`, `GET /.well-known/oauth-protected-resource/mcp`, `OPTIONS ...` | Backend (`127.0.0.1:8000`) | Metadatos del recurso protegido MCP (RFC 9728). |
| `GET /oauth/authorize` | Frontend (`127.0.0.1:3000`) | **Queda en Next.js**: es la pantalla donde la persona inicia sesión, elige cuenta, lee el aviso de privacidad y autoriza. Internamente consume `/api/v1/oauth/authorize`. |
| `/api/*`, `/auth/*`, `/webhooks/*`, `/cable`, `/public/*` | Backend (`127.0.0.1:8000`) | Como ya está hoy en staging y CTC. |
| Todo lo demás (`/`, `/accounts/*`, `/brand/*`, `/privacidad`, `/terminos`) | Frontend (`127.0.0.1:3000`) | Panel, íconos públicos del conector y páginas legales. |

---

## 2. Variables de entorno del backend a verificar

1. **`FRONTEND_URL`**: debe ser la URL pública HTTPS exacta del panel (sin barra final), por ejemplo `https://app.alostudio.com` (o en CTC `https://alostudio.ctcsalto.edu.uy`). De ahí salen `issuer`, `authorization_endpoint`, `token_endpoint`, `registration_endpoint` y `resource` (`<FRONTEND_URL>/mcp`).
2. **`TRUSTED_PROXIES`** / cabeceras `X-Forwarded-For` y `X-Forwarded-Proto`: el proxy local (`127.0.0.1`) debe pasar la IP real del cliente en `X-Forwarded-For` para que `allow_oauth_register` (`app/core/throttle.py`) limite por IP del visitante y no agrupe todo bajo `127.0.0.1`.
3. **Redis activo**: en producción, Redis aplica el tope de registros OAuth (10/hora por IP) y el tope de `/mcp` (60 lecturas/min y 15 escrituras/min por cuenta y credencial).

---

## 3. CORS (ya resuelto en FastAPI)

El backend ya devuelve encabezados CORS y atiende `OPTIONS` (`204 No Content`) en todas las rutas de protocolo (`/mcp`, `/oauth/register`, `/oauth/token`, `/oauth/revoke`, `/.well-known/oauth-*`):

- `Access-Control-Allow-Origin: *`
- `Access-Control-Allow-Methods: GET, POST, DELETE, OPTIONS` (en `/mcp`) y `GET, POST, OPTIONS` (en OAuth)
- `Access-Control-Allow-Headers: Authorization, Content-Type, Accept, MCP-Protocol-Version, Mcp-Session-Id`
- `Access-Control-Expose-Headers: WWW-Authenticate, Mcp-Session-Id` (en `/mcp`, necesario para que clientes web lean el desafío RFC 9728 en un `401`)

**Importante en el proxy:** no sobreescribir ni duplicar `Access-Control-Allow-Origin` en Nginx/Caddy sobre esas rutas (dos cabeceras `Access-Control-Allow-Origin` hacen que el navegador rechace el pedido).

---

## 4. Ejemplos listos según el proxy

### Opción A — Tailscale Serve / Funnel (como en `PLAN.oauth-apps.md`)
```bash
tailscale serve --bg --set-path /mcp http://127.0.0.1:8000/mcp
tailscale serve --bg --set-path /oauth/register http://127.0.0.1:8000/oauth/register
tailscale serve --bg --set-path /oauth/token http://127.0.0.1:8000/oauth/token
tailscale serve --bg --set-path /oauth/revoke http://127.0.0.1:8000/oauth/revoke
tailscale serve --bg --set-path /.well-known/oauth-authorization-server http://127.0.0.1:8000/.well-known/oauth-authorization-server
tailscale serve --bg --set-path /.well-known/oauth-protected-resource http://127.0.0.1:8000/.well-known/oauth-protected-resource
# /oauth/authorize sigue cayendo en la raíz -> http://127.0.0.1:3000
```

### Opción B — Caddy (`Caddyfile`)
```caddyfile
app.alostudio.com {
    @mcp_and_oauth {
        path /mcp
        path /oauth/register /oauth/token /oauth/revoke
        path /.well-known/oauth-authorization-server
        path /.well-known/oauth-protected-resource /.well-known/oauth-protected-resource/*
        path /api/* /auth/* /webhooks/* /cable /public/*
    }

    handle @mcp_and_oauth {
        reverse_proxy 127.0.0.1:8000 {
            flush_interval -1
        }
    }

    handle {
        reverse_proxy 127.0.0.1:3000
    }
}
```

### Opción C — Nginx
```nginx
# MCP Streamable HTTP: exacto en /mcp, sin buffering y con timeout holgado
location = /mcp {
    proxy_pass http://127.0.0.1:8000/mcp;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header Connection "";
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 300s;
}

# Endpoints OAuth de protocolo (NO incluir /oauth/authorize, que va a Next.js)
location ~ ^/(oauth/(register|token|revoke)|\.well-known/oauth-(authorization-server|protected-resource(/mcp)?))$ {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

---

## 5. Comandos de verificación rápida tras aplicar el proxy

Reemplazar `DOMINIO=https://app.alostudio.com`:

```bash
# 1. Metadatos RFC 8414 (debe dar 200 JSON con registration_endpoint y client_id_metadata_document_supported: true)
curl -fsSL "$DOMINIO/.well-known/oauth-authorization-server" | jq .

# 2. Metadatos RFC 9728 del recurso MCP (debe dar 200 JSON con resource = "$DOMINIO/mcp")
curl -fsSL "$DOMINIO/.well-known/oauth-protected-resource" | jq .

# 3. Desafío OAuth en /mcp sin token (debe dar 401 con header WWW-Authenticate: Bearer resource_metadata=..., nunca 307 ni HTML de Next.js)
curl -i -X POST "$DOMINIO/mcp" -H "Content-Type: application/json" -d '{}'

# 4. Pantalla de consentimiento en Next.js (debe dar 200 HTML del panel)
curl -I "$DOMINIO/oauth/authorize"
```

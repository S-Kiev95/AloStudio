import { LANDING } from "@/lib/i18n/landing";
import { getPublicOrigin } from "@/lib/i18n/server";

/**
 * What AloStudio is and how an AI agent connects to it (llmstxt.org), with the
 * landing's own texts. Prices stay in /precios, which reads them live.
 */
export async function GET(): Promise<Response> {
  const { origin } = await getPublicOrigin();
  const { meta, features, chrome } = LANDING.es;
  // `redes` goes by its title: its summary lists networks that agents can't use.
  const { bandeja, ia, crm, campanas, redes } = features.blocks;
  const text = `# AloStudio

> ${meta.description}

${chrome.about}

- ${bandeja.name}: ${bandeja.summary}
- ${ia.name}: ${ia.summary}
- ${crm.name}: ${crm.summary}
- ${campanas.name}: ${campanas.summary}
- ${redes.name}: ${redes.title}.

Para conectar un agente o una automatización:

- Conexión: servidor MCP en ${origin}/mcp, con OAuth 2.0. La persona inicia sesión y aprueba el acceso; el agente trabaja con su usuario y sus permisos. Para n8n o scripts, un administrador crea un token en Ajustes → API y MCP.
- Avisos en lugar de consultas repetidas: webhooks firmados, desde Ajustes → Webhooks o con la herramienta create_webhook. Avisan de mensajes (y si se entregaron o fallaron), conversaciones, contactos y citas, y cuando termina una publicación o una campaña.
- Reintentos: la misma llamada que crea o envía algo, repetida a los pocos minutos, no se hace dos veces y devuelve la primera respuesta.
- Borradores: lo que un agente le contesta a un cliente queda para que una persona lo revise y lo mande, salvo que la cuenta lo cambie.

## Páginas

- [Inicio](${origin}/): qué hace cada módulo y preguntas frecuentes
- [Precios](${origin}/precios): planes, qué incluye cada uno y qué se paga aparte

## Legal

- [${chrome.privacy}](${origin}/privacidad)
- [${chrome.terms}](${origin}/terminos)
- [${chrome.deletion}](${origin}/eliminacion-de-datos)
`;
  return new Response(text, {
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
}

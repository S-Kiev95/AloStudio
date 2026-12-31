# PLAN: Flujos (F25), automatizaciones que se arman en un lienzo

Pedido del dueño (2026-12-28): mirar
[fewchat](https://github.com/jasonc00person/fewchat), un clon abierto de
ManyChat, compararlo con AloStudio y planear lo que sirva. Le interesaron las
automatizaciones y la pantalla donde se arman.

**Estado (2026-12-30): la etapa 1, el motor, está en staging desde el
2026-12-29.** La primera prueba con WhatsApp de verdad encontró una falla, y con
la corrección la segunda salió bien. Falta probarla en Instagram. Lo que quedó
distinto del plan y lo que corrigió esa prueba está en la sección 8, al final de
la etapa 1. **La pantalla para armarlos, primera parte de la etapa 2, está en
staging desde el 2026-12-30,** y el dueño armó y probó ahí un flujo desde cero.
La etapa 0 y las 3 a 5 no empezaron.

## 1. En pocas palabras

- **Sirve.** AloStudio no tiene automatizaciones de varios pasos: un mensaje
  con botones, cada botón por su camino, con esperas y condiciones, todo
  armado en un lienzo.
- **No conviene copiar el código de fewchat.** Está hecho para una sola cuenta
  de Instagram y para los servidores de Cloudflare. Tomamos la idea, las reglas
  que ya resolvió y sus plantillas.
- **Tiene que nacer con WhatsApp además de Instagram.** En CTC, en 30 días
  escribieron 143 personas por WhatsApp y ninguna por mensaje de Instagram.
- **El lienzo de fewchat no es React Flow,** está hecho a mano. Para nosotros
  React Flow es lo indicado: licencia MIT y compatible con el React del panel.
- **En principio no hay que pedirle permisos nuevos a Meta** para WhatsApp ni
  para las bandejas de Instagram conectadas con Facebook. Queda una duda chica
  (sección 4).
- **Es para vender AloStudio a otros negocios, más que para CTC hoy.** En el
  número de CTC contesta el agente de Meta, y ahí un flujo no puede arrancar
  solo (sección 6).

## 2. Qué tiene fewchat

Código abierto con licencia MIT. Una instalación atiende una cuenta de
Instagram.

- **Arranques:** un comentario (en una publicación, en cualquiera o en la
  próxima), un mensaje con una palabra clave, la respuesta a una historia, una
  mención en una historia y el primer mensaje de alguien.
- **Bloques:** mensaje con hasta 3 botones u opciones, espera, condición
  (etiqueta, etapa, palabra, si te sigue), acción (etiqueta, etapa, pasar a la
  IA, arrancar otro flujo) y reparto al azar para comparar dos versiones.
- **Borrador y publicado:** se edita el borrador sin tocar lo que está en
  marcha.
- **Prueba:** se le manda un código de 3 cifras desde otra cuenta y corre el
  borrador, sin ensuciar las cifras.
- **Cifras por bloque:** a cuántos les llegó, cuántos abrieron, cuántos
  tocaron, y quiénes.
- **Cuidado con los límites de Meta:** cola, reintentos y qué hacer cuando una
  publicación se hace viral.

## 3. Comparación

| Tema | fewchat | AloStudio hoy | Qué hacemos |
|---|---|---|---|
| Contestar comentarios | En público (varios textos al azar) **y** por privado, en cualquier publicación | En público **o** por privado, un texto, y solo en publicaciones hechas desde AloStudio | Un comentario arranca un flujo, también en publicaciones hechas desde el celular |
| Si falla el envío a un comentario | Reintenta | No reintenta: la respuesta se pierde | Arreglarlo también para las reglas de hoy |
| Mensaje con palabra clave | Arranca un flujo | Una regla puede mandar un texto | Arranca un flujo |
| Bienvenida y aviso de «cerrado» | Bienvenida | Los dos en el chat web. En WhatsApp e Instagram, sin la IA, solo un texto de bienvenida con una regla | Dos plantillas |
| Botones que llevan a otro paso | Sí | No: los botones se mandan a mano y el toque entra como un mensaje más | Lo central de este plan |
| Esperas y condiciones | Sí | Solo mensajes programados por una persona | Bloques |
| Acciones | Etiqueta, etapa, IA | Más completas: asignar, equipo, prioridad, estado, nota, etiqueta | Usamos las nuestras |
| Historias (respuesta, mención) | Arrancan un flujo | Se ven en la conversación, no arrancan nada | Etapa 4 |
| Menú fijo y preguntas de inicio | Arrancan un flujo | Ya se configuran; el toque llega como mensaje | Etapa 4 |
| Probar antes de publicar | Código de 3 cifras | No hay | Etapa 3 |
| Cifras por paso | Sí | Solo en campañas y encuestas | Etapa 3 |
| Canales | Instagram | WhatsApp, Instagram, Messenger, Telegram, correo, chat web | WhatsApp e Instagram primero |
| Muchas cuentas, equipo, idiomas | No | Sí | Se mantiene |
| IA que contesta | En prueba | Chat, voz y base de conocimientos | No tomamos la de ellos |

Los comentarios de CTC, contados el 2026-12-28: 29 en 52 días, 6 de ellos en
publicaciones que AloStudio no podría contestar porque no se hicieron desde acá,
y nunca más de 6 en una hora.

## 4. Qué permite Meta (leído el 2026-12-28)

**Instagram**

- A cada comentario se le puede mandar
  [**un solo** privado](https://developers.facebook.com/docs/instagram-platform/private-replies),
  hasta 7 días después. Lo siguiente sale solo si la persona contesta, y dentro
  de las 24 horas. Si no te sigue, le cae en «Solicitudes».
- Hasta
  [750 privados a comentarios por hora](https://developers.facebook.com/documentation/business-messaging/messenger-platform/overview/rate-limiting)
  en cada cuenta.
- [Saber si alguien te sigue](https://developers.facebook.com/docs/messenger-platform/instagram/features/user-profile)
  pide que antes te haya escrito o tocado el menú: con el comentario solo no
  alcanza. fewchat manda primero un mensaje con un botón y pregunta después del
  toque.
- La documentación de ese primer privado solo habla de texto. fewchat lo manda
  con botones y, si Meta lo rechaza, manda el texto con el link.
- Meta pide
  [avisar que contesta algo automático](https://developers.facebook.com/documentation/business-messaging/messenger-platform/policy)
  donde la ley lo exige (nombra California y Alemania) y lo recomienda en el
  resto. Va como una opción del flujo, también en WhatsApp.

Lo de los botones y lo de los seguidores no está confirmado por Meta: **hay que
probarlo** (etapa 0).

**WhatsApp**

- Un mensaje lleva
  [hasta 3 botones de 20 letras](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/interactive-reply-buttons-messages),
  o una lista de hasta 10 opciones, o
  [un botón con link](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/interactive-cta-url-messages).
- **Cada mensaje cuenta.** Desde el 2026-10-01 Meta cobra también las
  respuestas:
  [las primeras 1.000 del mes por número son gratis](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing#free-tier-of-monthly-service-messages)
  y después se paga cada una. Cinco mensajes cortos se cobran como cinco; uno
  bien escrito, como uno.
- Pasadas las 24 horas del último mensaje del cliente, solo salen plantillas.

**Permisos.** La app AloStudio ya tiene aprobados comentarios, mensajes y
perfil de Instagram, y los de WhatsApp. Queda una duda: una de las dos páginas
de Meta sobre el privado a un comentario pide además «Human Agent», que está en
revisión; la otra no lo nombra. Se resuelve con la prueba de la etapa 0.

## 5. Cómo quedaría

**Menú → Flujos.** Una lista con nombre, canal, estado (borrador, activo,
pausado), cuántas personas entraron y cuántas tocaron un botón.

**El lienzo.** Bloques unidos por líneas. Al tocar un bloque se abre su
formulario al costado, con la vista previa del celular. Se guarda solo como
borrador; «Publicar» lo pone en marcha. Lo que Meta rechazaría se marca en el
bloque antes de publicar. En el celular se ve como lista, sin editar.

Un ejemplo que sirve para cualquier rubro:

```
Escribe «hola» por primera vez
  └─ «¡Hola! ¿En qué te ayudo?»  [Precios] [Horarios] [Hablar con alguien]
       ├─ Precios ............ manda el link → espera 2 h → «¿Pudiste verlo?»
       ├─ Horarios ........... ¿está abierto? → sí: «Te esperamos» / no: «Abrimos mañana a las 9»
       └─ Hablar con alguien . etiqueta «consulta» → asigna al equipo Ventas
```

**Bloques de la primera versión**

| Bloque | Qué hace |
|---|---|
| Arranque | Palabra clave, primer mensaje de alguien, cualquier mensaje, o comentario en Instagram (una publicación, cualquiera o la próxima) |
| Mensaje | Texto o imagen, con botones que siguen el flujo o abren un link, u opciones |
| Condición | Etiqueta, etapa, palabra en su último mensaje, horario de atención, y si te sigue (Instagram). Salida sí y salida no |
| Espera | De un minuto a 23 horas. Si al terminar ya pasaron las 24 horas del último mensaje del cliente, no manda nada y lo anota |
| Acción | Etiqueta, etapa, asignar a una persona o equipo, nota privada, crear oportunidad, pasar a la IA |

**Plantillas para empezar:** bienvenida con opciones, fuera de horario, palabra
clave con seguimiento, comentario que recibe un link, y link solo para
seguidores. En los 7 idiomas.

## 6. Quién contesta cuando hay más de uno

1. **La persona del equipo gana siempre.** Si escribe, el flujo se corta. Y un
   flujo no arranca solo en una conversación donde una persona escribió en las
   últimas 24 horas. Con un comentario se sabe de quién es recién cuando salió el
   privado: ese primer mensaje sale igual, y ahí el flujo se corta.
2. **Mientras el flujo espera un toque, la IA no contesta.** Si el cliente toca
   un botón, sigue el flujo. Si escribe otra cosa, esa pregunta queda cerrada y
   el mensaje lo contesta la IA, o el equipo si no hay IA. El flujo termina ahí,
   salvo que tenga una espera corriendo.
3. **Un flujo a la vez por conversación.** Dentro de él, cada botón que toquen
   tiene su respuesta, en orden, aunque los toquen seguidos. Una espera sigue
   corriendo aunque toquen otro botón, salvo que diga que se corta si el cliente
   escribe: tocar también cuenta. Un botón tocado dos veces seguidas cuenta una;
   pasado un minuto vuelve a servir, así el menú se puede usar otra vez.
4. **Una palabra clave arranca un solo flujo por bandeja.** Al publicar se
   avisa si otro ya la usa.
5. **Las reglas de hoy siguen igual.** Si un flujo toma un comentario, la regla
   de esa publicación no contesta también.
6. **«BAJA» y los contactos bloqueados** se respetan como ahora. Un contacto
   bloqueado tampoco arranca un flujo cuando comenta.
7. **Donde contesta el agente de Meta, el flujo no arranca** hasta que la
   conversación pase a AloStudio, porque Meta contesta primero. Es el caso del
   único número de CTC: para usar flujos ahí habría que sacarle ese agente.

En la bandeja, cada mensaje dice de qué flujo salió y no cuenta como respuesta
de una persona.

## 7. Cómo se arma por dentro

Código nuevo en `app/domains/flows/`:

- `graph.py`: las reglas puras (qué bloques valen, qué sigue, límites de cada
  red). Se prueba sin base de datos.
- `engine.py`: corre un bloque y decide el siguiente. Tope de 50 pasos por vez,
  contra los círculos.
- `messages.py`: pasa el bloque Mensaje a lo que entiende cada red. Usa lo que
  ya existe: `content_attributes.instagram_buttons` y `quick_replies` en
  Instagram, e `interactive` en WhatsApp, como las encuestas.
- `comments.py`: el flujo que nace de un comentario.
- `service.py` y `router.py`: crear, publicar, pausar y borrar. Las cifras por
  bloque (`stats.py`) son de la etapa 3.
- Las tareas, en `app/workers/flows.py`. La cola de respuestas a comentarios, que
  también usan las reglas de hoy, en `app/domains/instagram/comment_queue.py`.

Tablas, todas con `account_id`:

| Tabla | Qué guarda |
|---|---|
| `flows` | Nombre, bandeja, estado y el borrador (JSON) |
| `flow_versions` | Cada versión publicada, que no se toca más: quien va por la mitad termina con la suya |
| `flow_runs` | Una persona en un flujo: qué le queda por hacer (`pending`), qué espera y hasta cuándo |
| `flow_steps` | Cada bloque que corrió: mensaje, botón tocado, clic. De acá salen las cifras |
| `instagram_comment_sends` | La cola: cada respuesta a un comentario, cuántas veces se intentó y cuándo le toca |

Dónde se engancha, con cambios chicos:

| Archivo | Cambio | De quién es |
|---|---|---|
| `conversations/listeners.py` | Al lado de «BAJA»: si el flujo contestó, la IA no corre | compartido |
| `whatsapp/incoming_cloud.py` | Leer el toque de un botón de flujo, junto al de las encuestas | A |
| `core/after_commit.py` | Si se corta quien esperaba un envío, el envío termina igual | compartido |
| `contacts/service.py` | Al unir dos contactos, sus flujos van con el que queda | compartido |
| `instagram/incoming.py` | Reconocer esos botones como nuestros | B |
| `instagram/webhook_changes.py` | Antes de la regla de la publicación | B |
| `workers/scheduler.py` | Las tareas, y las esperas vencidas una vez por minuto | compartido |
| `data_export/contents.py` | Las tablas nuevas | A |
| `uploads/router.py` | Mostrar una imagen subida fuera de un mensaje | compartido |

En el panel: `frontend/components/flows/` y la ruta `/flows`. React Flow
([`@xyflow/react`](https://www.npmjs.com/package/@xyflow/react) 13.1.0) son
unos 90 KB comprimidos, más algunas dependencias chicas, y se bajan solo al
abrir el lienzo.

## 8. Etapas

Chica: una rama corta. Mediana: una rama con varias piezas. Grande: varias
ramas, cada una a staging.

**Etapa 0. Prueba con Meta (chica).** Un guion suelto, con dos cuentas de
Instagram del dueño y una tercera que no tenga un rol en nuestra app de Meta,
para contestar tres preguntas antes de programar la parte de Instagram:

1. ¿El primer privado a un comentario acepta botones?
2. ¿Alcanza con que toquen el botón para saber si te siguen?
3. ¿Le llega a la cuenta sin rol?

Si la primera da que no, el primer privado pide responder con una palabra. La
parte de WhatsApp no espera esta prueba: las encuestas ya mandan botones y leen
qué se tocó.

**Etapa 1. El motor (grande).** Los bloques de la sección 5 y las reglas de la
sección 6, para WhatsApp e Instagram, sin pantalla. Incluye la cola de
comentarios, que también usan las reglas de hoy:

- Hasta 700 privados por hora por cuenta; el resto espera su turno.
- El privado se reintenta con esperas cada vez más largas, hasta 7 días. No hay
  riesgo de mandarlo dos veces: Meta acepta uno solo por comentario.
- La respuesta pública se reintenta solo si Meta la rechazó por límite, nunca
  tras un corte, porque esa sí podría salir repetida.

*Lista cuando* un flujo cargado a mano corre entero en staging, en TestWhatsapp
y en una cuenta de Instagram de prueba.

**Lo que se decidió al programarla (2026-12-29):**

- **Un arranque más: cualquier mensaje.** Sin él no se puede armar la plantilla
  de «fuera de horario», que tiene que contestar aunque no sea el primero.
- **Cuántas veces por día arranca el mismo flujo para la misma persona:** uno
  que contesta cualquier mensaje o cualquier comentario, una; los demás, cinco.
  Alcanza para alguien que vuelve a pedir el menú y corta a dos robots.
- **La respuesta pública sale después del privado,** así «te escribimos por
  privado» nunca es mentira. Se elige en ese momento entre las que tenga
  cargadas.
- **Un comentario en un anuncio hecho con una publicación** cuenta como de esa
  publicación.
- **Si el privado no tenía botones,** lo que la persona conteste sigue el flujo.
  Si al flujo solo le queda esperar, además le contesta la IA.
- **El idioma va en cada flujo,** el de quien lo crea. En ese idioma salen el
  aviso de «respuesta automática» y el «para seguir, escribí…» que va cuando
  Instagram no toma los botones.
- **Qué se revisa al publicar,** además de lo que Meta rechazaría: que existan la
  etapa, la persona, el equipo y la imagen; que haya IA u horario si el flujo los
  usa; y que otro flujo del canal no arranque igual.
- **Pausar corta a los que iban por la mitad.** Al retomarlo, los botones que ya
  tienen vuelven a servir.
- **«La próxima publicación» se averigua con el primer comentario,** porque
  Instagram no avisa cuando se publica. Es la primera que salió después de
  publicar el flujo, aunque haya otras más nuevas.

**Lo que corrigió la primera prueba en staging (2026-12-30):**

- **Ningún toque sin respuesta.** El recorrido tenía un solo lugar para «lo que
  sigue», y cada toque borraba el anterior: de tres botones tocados en cinco
  segundos, uno quedó sin contestar. Tampoco sobrevivía una espera si tocaban
  otro botón, y en el ejemplo de arriba el «¿Pudiste verlo?» no salía si después
  de «Precios» tocaban «Horarios». Ahora lleva una lista y la cumple en orden.
- **Lo que el cliente escribe responde al último mensaje.** Si entre la pregunta
  y su respuesta salió otro mensaje del flujo, escribir el nombre de una opción
  ya no la elige: lo contesta la IA. Tocar el botón sí sirve.
- **Un camino que termina sin decir nada lo contesta la IA,** aunque en el medio
  haya salido la respuesta de otro botón.
- **Actualizar el servidor a mitad de un flujo** no pierde el mensaje que estaba
  saliendo, y lo que sigue sale apenas vuelve. Antes esperaba hasta 5 minutos.

**Etapa 2. El lienzo (grande).** En dos partes:

- **Primera, armarlos (hecha el 2026-12-30).** Lista, lienzo, formularios,
  guardar solo, avisos, publicar, pausar, duplicar y borrar, en los 7 idiomas.
  **Con esto ya se puede usar.**
- **Segunda, que sea fácil empezar.** La vista previa del celular, las cinco
  plantillas, cuántos mensajes manda cada camino, y la ayuda.

*Lista cuando* el dueño arma y publica uno sin ayuda.

**Lo que se decidió al hacer la primera parte (2026-12-30):**

- **Los arman los administradores.** A un operador no le aparecen en el menú.
- **Se guarda solo, sin pisar a otra persona.** Si dos cambian el mismo flujo a
  la vez, el segundo ve un aviso y puede abrir la versión del otro. Tampoco se
  publica un borrador que cambió otra persona sin haberlo visto.
- **Qué falta corregir y cuánto entra en cada red lo dice el servidor;** la
  pantalla solo lo muestra. Si Meta cambia un límite, se cambia en un lugar.
- **Para agregar, el «+» de una salida;** en una línea ya hecha, el «+» mete un
  bloque en el medio. También se puede arrastrar desde una salida hasta otro
  bloque, o soltar en un lugar vacío. Borrar un bloque une lo que venía antes con
  lo que seguía.
- **Lo que falta crear se crea en otra pestaña** (una etiqueta, un equipo, el
  horario del canal). Al volver, el flujo ya lo tiene.
- **Deshacer y rehacer,** también con Ctrl+Z. Con el teclado se elige, se mueve,
  se agrega, se une y se borra.
- **En el celular se lee de corrido,** con cada camino debajo de su botón, y se
  puede publicar o pausar. Para cambiarlo hace falta una pantalla de 768 px de
  ancho.
- **Cada bloque se guarda con su lugar en el lienzo.** «Ordenar» los acomoda en
  columnas.

**Etapa 3. Probar y medir (mediana).** Código de prueba, cifras por bloque con
la lista de personas, clics en los links (sin contar la vista previa que abre
Meta) y reparto al azar para comparar dos versiones.

**Acá conviene parar y mirar si se usa** antes de seguir.

**Etapa 4. Más arranques y canales (mediana cada uno).** Respuesta y mención en
historias, menú fijo y preguntas de inicio, el botón de una plantilla de
campaña, y mandar un formulario o una encuesta como bloque. Después Messenger,
Telegram y chat web, que hoy no saben qué botón se tocó.

**Etapa 5. Con IA (mediana).** Describir el flujo con palabras y que el Agente
arme el borrador, que publica una persona. Entender una respuesta escrita como
si fuera un botón, que ya estaba previsto en F10.

## 9. Qué no tomamos

- **Su IA, sus avisos y su página de inicio:** ya tenemos los nuestros.
- **Los envíos a una lista:** ya están las campañas. Más adelante, el botón de
  una plantilla arranca un flujo (etapa 4).
- **El plan para publicaciones virales,** más allá de la cola: es una
  observación de ellos que Meta no documenta, y CTC no pasa de 6 comentarios por
  hora.
- **Lo atado a Skool, ManyChat y Cloudflare.**

## 10. Riesgos

- **Que nadie lo use.** En CTC no hay ninguna regla, macro ni respuesta a
  comentarios prendida. Por eso las plantillas van desde la primera versión y se
  mira el uso después de la etapa 3.
- **Que gaste en WhatsApp.** El lienzo muestra cuántos mensajes manda cada
  camino, y los envíos entran en Gastos como los demás. A Meta le paga cada
  negocio, con la tarjeta que carga en su cuenta de WhatsApp: no sale de la
  suscripción a AloStudio.
- **Dos robots contestándose.** Tope de 50 pasos, y un máximo de veces por día
  que el mismo flujo arranca para la misma persona (sección 8).
- **Más pantallas para entender.** Quedan las reglas («cuando pasa esto, hacé
  aquello») y los flujos (una conversación de varios pasos). Si los flujos se
  usan, las respuestas a comentarios de cada publicación pueden pasar a ser un
  flujo.

## 11. Decisiones del dueño

1. **¿Arrancamos?** Sí, con la etapa 1 (2026-12-28). La etapa 0 necesita su OK
   aparte: comenta en una publicación suya y manda mensajes entre cuentas de
   prueba.
2. **¿En qué planes entra?** Propongo en todos y sin tope, porque no gasta
   créditos de IA. Se puede decidir al terminar la etapa 2.
3. **¿Lo querés para CTC?** Implica sacarle el agente de Meta a su número. No
   hace falta decidirlo ahora.

## 12. Licencias

- **fewchat (MIT):** `graph.py` sigue la forma de su `graph.ts` y lleva su aviso:
  «Copyright (c) 2026 Jason Cooperson».
- **React Flow (MIT):** muestra un link chico con su nombre en una esquina del
  lienzo. Sus autores
  [piden dejarlo o pagar su plan](https://reactflow.dev/attribution). Lo dejamos.
- **[`NOTICE`](NOTICE)** (creado en la etapa 1) lleva los avisos de Chatwoot,
  Krayin, fewchat, Lobe Icons y React Bits. Sus licencias piden conservarlos
  donde se entrega una copia, como en el servidor de un cliente.

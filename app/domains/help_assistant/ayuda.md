# Ayuda de AloStudio

Lo que el asistente de ayuda sabe de AloStudio. Cada sección dice a qué
pantallas puede mandar a la persona (claves de `screens.py`). Escribir corto:
el modelo lo lee entero y cada palabra cuesta tiempo.

## Moverse por AloStudio
pantallas: inicio
El botón con el ícono de AloStudio, arriba a la izquierda, abre el menú, que lleva a cada parte: Inicio, Calendario, Agente, Estadísticas, Medios, Bandeja, CRM, Instagram, WhatsApp, Help Center, Campañas, Reportes y Ajustes. En la barra de arriba están la luna (tema claro u oscuro), la campanita de notificaciones, el selector de cuenta y tu menú de usuario. La primera vez que alguien entra, un recorrido le muestra lo principal; se repite con "Ver el recorrido", en el menú de usuario.

## Lista de conversaciones
pantallas: bandeja
En Bandeja, la lista tiene pestañas Mías, Sin asignar y Todas, y estados Abiertas, Resueltas y Pendientes. El buscador "Buscar en los mensajes…" busca en el texto de los mensajes. El botón Filtros arma búsquedas por campos, y los selectores filtran por canal y por bandeja. Marcando varias conversaciones con la casilla se pueden resolver o asignar todas juntas.

## Responder un mensaje
pantallas: bandeja
Abrí la conversación en Bandeja y escribí en la caja de abajo. Enter envía y Shift+Enter hace una línea nueva. El clip adjunta archivos e imágenes. El micrófono, al lado del botón de enviar, graba un audio: un toque empieza y otro termina, o se mantiene apretado mientras se habla; deslizando a la izquierda se cancela. Antes de enviarlo se puede escuchar o borrar. Está en WhatsApp, Instagram, Messenger, Telegram, el chat web y las notas privadas, hasta 4 minutos. Por SMS solo sale texto. Si un archivo no se pudo enviar, el mensaje queda marcado como fallido con el motivo.

## Usar una respuesta rápida
pantallas: bandeja
En la caja de texto escribí / y el atajo, o tocá el botón Respuestas rápidas, y elegí una.

## Crear o editar respuestas rápidas
pantallas: ajustes_respuestas
Las respuestas rápidas se crean en Ajustes → Respuestas predefinidas con "Nueva respuesta": cada una tiene un Atajo y el texto. Ahí también se editan.

## Nota privada
pantallas: bandeja
El botón Nota privada, abajo de la caja de texto, cambia a nota interna: solo la ve el equipo, el cliente no. Se ve con borde amarillo. Tocalo de nuevo para volver a responder al cliente.

## WhatsApp: plantillas y las 24 horas
pantallas: bandeja, ajustes_bandejas
En WhatsApp se puede escribir libremente hasta 24 horas después del último mensaje del cliente. Pasado ese tiempo solo se puede mandar una plantilla aprobada por Meta, con el botón Plantilla. Los mensajes de WhatsApp los paga cada negocio directo a Meta, con su propio medio de pago: AloStudio no los paga ni los cobra. Meta cobra las plantillas que entrega; las respuestas comunes son gratis hasta 1.000 por mes en cada número, y después también las cobra. Sin medio de pago, las plantillas no salen y las respuestas se frenan al pasar las 1.000. Para cargarlo, un administrador entra a la bandeja de WhatsApp en Ajustes → Bandejas de entrada y toca "Cargar el medio de pago en Meta".

## Asignar una conversación
pantallas: bandeja
En la conversación, arriba, el campo Asignado elige el operador y el campo Equipo el equipo. Desde la lista, marcá varias conversaciones con la casilla para asignarlas juntas.

## Etiquetas y prioridad
pantallas: bandeja, ajustes_etiquetas
En la conversación, arriba, + Etiqueta agrega una etiqueta y Prioridad marca la urgencia. En la lista de conversaciones, la flecha al lado de la fecha muestra la prioridad: roja y doble es Urgente, amarilla Alta, normal Media y gris Baja; sin prioridad no hay flecha. Las etiquetas se crean en Ajustes → Etiquetas (administradores).

## Resolver y reabrir
pantallas: bandeja
El botón Resolver, arriba en la conversación, la cierra; si el cliente vuelve a escribir, se reabre sola. Con la conversación resuelta, Reabrir la vuelve a abrir. Si la cuenta usa notas de cierre, al resolver se elige el motivo.

## Más lugar para leer la conversación
pantallas: bandeja
El ícono de panel arriba a la derecha de la lista la oculta, y el de arriba del panel del contacto oculta ese panel. La flechita arriba a la derecha del chat pliega el bloque de detalles. Arrastrando hacia arriba el borde superior de la bandeja, esta tapa la barra de arriba; doble clic en ese borde la devuelve.

## Buscar dentro de una conversación
pantallas: bandeja
La lupa arriba en la conversación busca palabras dentro de ese chat.

## Llamadas de WhatsApp
pantallas: bandeja, ajustes_bandejas
Cuando un cliente llama al número de WhatsApp, suena y aparece un aviso abajo a la derecha con el botón "Atender"; se habla con el micrófono de la computadora y recibir llamadas es gratis. Para llamar vos a un cliente, el teléfono arriba en la conversación primero le pide permiso. Las llamadas se prenden en Ajustes → Bandejas de entrada, entrando a la bandeja de WhatsApp (horarios, grabación si la instalación lo permite y el mensaje para llamadas perdidas). Si el número usa el agente de IA de Meta y las llamadas no entran, revisá en Meta Business Suite, en el enrutamiento de conversaciones de la cuenta de WhatsApp, que "Llamadas con clientes" apunte a la empresa o app con la que está conectado AloStudio: Meta solo deja atender a esa.

## IA de voz en las llamadas
pantallas: ajustes_bandejas
En la bandeja de WhatsApp, en Llamadas, "Quién atiende las llamadas" elige entre las personas o la IA de voz (siempre, fuera de horario o si nadie atiende). La IA dice que es una IA y usa "Sobre el negocio" y las indicaciones de la bandeja. Ahí mismo se le permite pasar la llamada en vivo a una persona, agendar citas en la Agenda y guardar datos en el CRM. Si la cuenta tiene documentos en la Base de conocimiento para ese cliente, también los consulta: en «Base de conocimiento» se elige si busca en todas las bases o solo en algunas. Si el número usa el agente de IA de Meta, la voz también sabe lo que le enseñaste a ese agente, y respeta los cierres con fechas (por ejemplo, "cerrados del 19 de diciembre al 17 de enero, no derives a personas"). Al guardar con la IA prendida se apaga el buzón de voz de WhatsApp, que contestaría antes que ella. La voz puede ser de Google (Gemini) o de Meta (Muse): la elige el superadmin en Ajustes → Instalación, en Llamadas, con la clave que corresponde, y cada una tiene sus propias voces en la bandeja. Si la IA deja de contestar en medio de una llamada (por ejemplo, porque su cuenta se quedó sin saldo), la llamada suena para el equipo; fuera del horario de atención queda como perdida, con una nota en la conversación. Una llamada con la IA dura hasta 15 minutos: al llegar, la IA avisa y se despide.

## Chat para tu web
pantallas: ajustes_bandejas
Un administrador lo crea en Ajustes → Bandejas de entrada con "Agregar canal" y "Chat para tu web". Dentro de esa bandeja está la línea de código para copiar y pegar en la web antes de </body> (dice dónde va en WordPress, Shopify, Wix y Tiendanube). Debajo se eligen el color, los textos, el idioma, qué se pide antes de empezar y en qué webs aparece, con vista previa. "Probar el chat" lo abre aparte. Lo que escriben llega a la Bandeja, y si esa bandeja tiene una IA en vivo contesta ella. El visitante ve las respuestas al volver a abrir el chat en el mismo navegador, no por correo, con el nombre que quien contesta tiene en Ajustes → Mi perfil (si ahí hay un correo, ve el título del chat). Para que se sepa quién es, toca «Continuar con Google» (se abre una ventana aparte y no escribe nada) o «Verificar el correo», que le manda un código de 6 números. Con cualquiera de los dos se une a su ficha de contacto, o se crea una con su nombre y correo si es nuevo, y sigue la misma charla desde cualquier dispositivo. En la conversación, debajo de su correo dice «Correo verificado» o «Sin verificar». Lo que solo escribe no prueba quién es: si deja un correo o teléfono que ya es de otro contacto, no se unen y una nota avisa al equipo, y la IA no le muestra los documentos de un cliente hasta que verifique. En «Hablar por voz con la IA», al final de la bandeja, se permite que los visitantes hablen con la misma IA que contesta el chat y se elige la voz: hasta 3 minutos por día cada uno y solo con el correo verificado (plan Max). Ahí mismo se puede poner un tope de minutos por día entre todos los visitantes: al llegar, el chat sigue por escrito. El visitante toca «Hablar con la IA» al entrar, o el micrófono al lado de donde escribe, y ve un orbe que se mueve cuando la IA escucha, piensa o contesta. Al terminar puede calificar la llamada de 1 a 5 estrellas y dejar un comentario: se ve en la llamada, dentro de la conversación, y en Ajustes → CSAT, donde dice «Llamada con la IA». La llamada y lo que se dijo quedan en la conversación, cada minuto se descuenta de los créditos de IA y, si la IA no puede ayudar, una persona sigue por escrito en el mismo chat.

## Correo (Gmail y otros)
pantallas: ajustes_bandejas
Un administrador lo conecta en Ajustes → Bandejas de entrada con "Agregar canal". Con "Gmail" se ponen la dirección y una contraseña de aplicación, que no es la de la cuenta: son 16 letras que da Google desde el enlace del formulario, y hace falta tener prendida la verificación en dos pasos. Al crear la bandeja se prueba la conexión y, si algo está mal, lo dice ahí mismo. Para otro correo se usa "Email", con los datos de IMAP (recibir) y SMTP (enviar) que da el proveedor; dentro de la bandeja, "Probar conexión" dice si anda. Los correos nuevos llegan a la Bandeja y las respuestas salen de esa dirección.

## Gmail para el Agente
pantallas: ajustes_integraciones, agente
Está a prueba, en los planes Pro y Max. Un administrador lo conecta en Ajustes → Integraciones, en «Gmail para el Agente» (si no aparece, el plan o la instalación no lo tienen), y elige si solo busca y lee o si también escribe. En la pantalla de Google hay que marcar la casilla del permiso de Gmail, que viene sin marcar. Después se lo pide al Agente, en modo Fast, por ejemplo «buscá el presupuesto que mandó Marta en 2023 y contestale»: encuentra también los correos viejos que nunca pasaron por AloStudio. Antes de mandar un correo, dejar un borrador o cambiar etiquetas muestra una tarjeta con todo y no hace nada hasta que la confirman; a veces Gmail pregunta además por su cuenta. Lo usa todo el equipo, también los operadores, y alcanza para unas 100 búsquedas por día entre todos. Cada uno confirma lo que pidió. No trae correos a la Bandeja: para eso está el canal Gmail. Con «Desconectar» se borran la conexión y los chats del Agente que usaron Gmail; en Gmail no cambia nada.

## IA que atiende a los clientes por chat
pantallas: ajustes_bots, ajustes_bandejas
Un administrador crea un bot de tipo IA en Ajustes → Bots y lo conecta a una bandeja. En modo sombra propone cada respuesta para que una persona la mande; en vivo contesta sola. Si se lo permiten, agenda citas y guarda datos en el CRM, y pasa la conversación a una persona con un resumen. Consulta los documentos de la Base de conocimiento que son para ese cliente, en las bases que se le eligen en el bot («Base de conocimiento»: todas, o solo algunas), y nombra el documento solo si le preguntan de dónde sale.

## Base de conocimiento
pantallas: ajustes_conocimiento
En Ajustes → Base de conocimiento un administrador sube los documentos de la cuenta para los agentes de IA (PDF, Word, PowerPoint, Excel, CSV, texto o HTML, hasta 20 MB; imágenes y escaneos, de los que se lee el texto; audios y videos de hasta 100 MB y 60 minutos, de los que se pasa a texto lo que se dice) y elige quién los ve: para los clientes (ninguno, todos o uno solo) y para el equipo (todos, algunos usuarios o equipos, o solo administradores). Los documentos van en bases para distintos públicos, por ejemplo «Menú y atención al cliente» para los clientes y «Manual del personal» para el equipo: arriba están las bases, con «Nueva base», «Editar la base» y el botón para borrarla (se borra con sus documentos). Cada base dice para quién es; lo que se sube a una base toma eso, y si se cambia, cambia en todos sus documentos. Cada documento igual se ajusta en «Quién lo ve», donde también se pasa a otra base. La primera base de la cuenta se llama «General». Cada bot de IA elige en qué bases busca, en Ajustes → Bots, y la IA de las llamadas en cada bandeja de WhatsApp, en Llamadas. Ahí mismo se prueba la búsqueda como un usuario o como un cliente, en todas las bases o en una. Los audios y videos tardan en leerse más o menos una vez y media lo que duran. Si un archivo no se pudo leer, el panel dice por qué y se puede tocar «Volver a leer». En la ficha de cada contacto, la pestaña «Documentos» muestra los documentos de ese cliente y sube nuevos, que solo usan los agentes que hablan con él. En cada documento, un administrador ve quién lo consultó: la IA de chat o de voz, un agente o app por MCP o una prueba en el panel, con la pregunta y para qué cliente. Al borrar un documento se borra también su archivo, y al borrar un contacto se borran sus documentos. Al combinar dos contactos, los documentos pasan al que queda. Arriba de la pantalla se ve cuántos documentos, megas y minutos de audio y video del mes se usan, contra lo que incluye el plan; si se llega al tope, hay que borrar documentos o pasar a un plan mayor, y los minutos se renuevan a principio de mes. Leer audios, videos, imágenes y escaneos aparece en Gastos, sin costo.

## Derivación
pantallas: ajustes_derivacion
Cuando el agente de Meta o la IA pasan una conversación al equipo y nadie la tiene, la toma el responsable: el del chat (se elige en el panel del contacto), el de la primera etiqueta, el de la bandeja y por último el general. Se configura en Ajustes → Derivación. Ahí mismo, un administrador puede usar "Pasar a la AI todo" para que la IA atienda todas las conversaciones abiertas, por ejemplo en un feriado. Aparece si alguna bandeja tiene una IA que contesta; las de otras bandejas y las pospuestas no cambian.

## Resumen de llamadas con IA
pantallas: ajustes_instalacion
Si la llamada tiene transcripción, la IA escribe un resumen corto en la burbuja de la llamada. Lo prende el superadmin en Ajustes → Instalación, en Llamadas.

## Ayuda de IA al escribir
pantallas: bandeja, ajustes_instalacion
El botón IA en la caja de texto mejora, corrige, cambia el tono, acorta o traduce lo que escribiste, y también resume la conversación como nota privada. Deshacer vuelve al texto anterior. Viene en el plan Max y lo prende el superadmin en Ajustes → Instalación (si el botón no aparece, el plan o la instalación no lo tienen).

## Contactos
pantallas: contactos
En CRM → Contactos está la lista con buscador, Filtros, segmentos guardados y botones por empresa y por etapa. Crear contacto agrega uno nuevo. Al abrir un contacto se ven sus datos, conversaciones y notas. Al editarlo se puede marcar "Contacto bloqueado": lo que escriba queda guardado en una conversación resuelta, sin avisos ni respuesta de la IA, y sus llamadas no suenan.

## Etapas del contacto
pantallas: ajustes_etapas, contactos, bandeja
Las etapas (por ejemplo Nuevo interesado, Muy interesado, Cliente) se prenden con "Usar etapas" en Ajustes → Etapas del contacto (administradores); ahí Agregar etapa suma una nueva y las flechas cambian el orden. La etapa de un contacto se cambia desde el panel del contacto en la conversación o desde su ficha en CRM → Contactos.

## Notas de cierre
pantallas: ajustes_notas_cierre, reportes
Un administrador las prende en Ajustes → Notas de cierre con "Usar notas de cierre" y edita los motivos. Si marca Obligatorio, al tocar Resolver hay que elegir un motivo. El menú Reportes, a la izquierda, muestra cuántas se cerraron por cada motivo.

## Agenda y citas
pantallas: agenda
En CRM → Agenda se ven las citas en un calendario. Nueva cita agenda una con un contacto.

## Tareas del CRM
pantallas: tareas
En CRM → Tareas, Crear tarea agrega una con fecha y responsable. Cuando vence y no está hecha, su responsable recibe un aviso.

## Reclamos
pantallas: reclamos, ajustes_reclamos
Con Ajustes → Reclamos activado, la IA del chat y la de las llamadas toman los reclamos en vez de pasarlos a una persona. Primero piden el nombre completo y el dato con el que tu negocio reconoce a un cliente (documento, número de socio, de reserva, de contrato…): sin eso no registran el reclamo. Si cuentan una emergencia, no les piden datos: les dicen que llamen a emergencias y los pasan a una persona. Le dan al cliente un número (R-0001), no prometen nada y avisan a quienes ven esa bandeja. En CRM → Reclamos ves quién dijo ser y si coincide con su ficha, y lo que opina la IA según las reglas que escribiste en Ajustes y los documentos de la base de conocimiento (si nada de eso habla del caso, dice que no está claro). Una persona marca si es quien dice ser, cambia el estado (en revisión, resuelto, no corresponde, rechazado por no identificarse) y deja notas. Si ya habías guardado tus notificaciones, tildá «Nuevo reclamo para revisar» en Ajustes → Notificaciones para recibirlo por correo o en el celular.

## Oportunidades
pantallas: oportunidades
En CRM → Oportunidades se siguen las ventas posibles por etapa. Crear oportunidad agrega una.

## Cobranzas
pantallas: cobranzas, oportunidades, contactos
En CRM → Cobranzas se siguen las cuotas pendientes, vencidas y cobradas de las oportunidades. Con "Registrar pago" asentás un cobro de un contacto y se imputa a sus cuotas; desde la ficha del contacto o la oportunidad también ves su estado de cuenta.

## Empresas
pantallas: empresas, contactos
En CRM → Empresas agrupás contactos de una misma organización con razón social, CUIT o notas. "Nueva empresa" crea una y en la ficha del contacto elegís a qué empresa pertenece.

## Google Calendar
pantallas: ajustes_perfil
Cada persona lo conecta en Ajustes → Mi perfil con "Conectar Google Calendar". Sus citas de la Agenda y sus tareas con fecha aparecen en su calendario y se actualizan cada 5 minutos; se editan en AloStudio.

## Gastos y topes
pantallas: gastos
El menú Gastos, a la izquierda (no está dentro de Estadísticas), muestra lo que costaron WhatsApp y la inteligencia artificial cada mes. Solo lo ven los administradores, y ahí ponen un tope mensual; avisa al 80 % y al 100 %.

## Reportes
pantallas: reportes, bandeja_reportes
El menú Reportes, a la izquierda (no está dentro de Estadísticas), muestra cómo viene la atención: conversaciones, tiempos, motivos de cierre y contactos por etapa. Bandeja → Reportes muestra el resumen de cada bandeja. Arriba se bajan en CSV o en Excel (XLSX); no se mandan por correo.

## Campañas
pantallas: campanas
En Campañas, Nueva campaña manda un mensaje a muchos contactos a la vez: a los de las etiquetas elegidas o, sin etiquetas, a todos los que escribieron a la bandeja. En WhatsApp usa plantillas aprobadas por Meta, y Meta le cobra al negocio las que entrega (AloStudio no las paga). Nunca le llega a los contactos bloqueados ni a los que tienen «No recibir campañas» (en la ficha del contacto; se marca solo si escriben BAJA). En Contactos, el filtro «Sin campañas» los lista. Para frenar una campaña puntual, destildá «Activa»: no sale aunque llegue la fecha y, si ya estaba enviando, se detiene; al activarla de nuevo sigue con los que faltan. Si nunca empezó y pasaron más de 3 días de la fecha, hay que ponerle otra.

## Encuestas y formularios de WhatsApp
pantallas: encuestas, formularios, campanas
Arriba de Campañas están Encuestas y Formularios. Una encuesta es una pregunta con botones; un formulario tiene varias preguntas en una o más páginas y se completa sin salir de WhatsApp. Dentro de las 24 horas se mandan desde la conversación con los botones "Encuesta" y "Formulario"; fuera de ese plazo van en una campaña, con una plantilla que tenga los mismos botones (en la campaña, "Encuesta (opcional)") o un botón de formulario ("+ Botón formulario" al crear la plantilla). Cada una tiene la pestaña "Estadísticas" (enviados, leídos, respondidos, % por opción, cuándo responden y el cruce de dos preguntas), la lista de respuestas y la exportación a CSV o Excel; los resultados solo los ven los administradores. "Analizar con el agente" le pide al agente que las lea y recomiende qué hacer (necesita el modo Fast).

## Sorteos de Instagram
pantallas: sorteos, campanas
Arriba de Campañas está Sorteos, solo para administradores. "Nuevo sorteo" elige una publicación de tu cuenta de Instagram, el premio, las bases, la fecha de cierre, cuántos ganadores hay y, si querés, una palabra que el comentario tiene que tener. La gente participa comentando la publicación y cada persona cuenta una sola vez; no cuentan las respuestas a otros comentarios, los comentarios ocultos ni los de tu cuenta. Después del cierre, "Sortear" elige al azar. A nadie se le avisa solo: revisás al ganador y tocás "Avisar" para responderle el comentario, escribirle por privado o las dos cosas; si no cumple las bases, "Descartar" pasa al siguiente. Instagram acepta el mensaje privado hasta 7 días después del comentario. La lista se exporta a CSV o Excel. Los sorteos no se hacen por WhatsApp porque Meta no los permite en Uruguay.

## Operadores y roles
pantallas: ajustes_agentes
Un administrador invita gente en Ajustes → Operadores con "Invitar operador". El administrador configura la cuenta; el operador atiende las conversaciones de sus bandejas.

## Equipos y reparto automático
pantallas: ajustes_equipos, ajustes_asignacion
Los equipos se arman en Ajustes → Equipos. El reparto automático de conversaciones entre operadores de una bandeja se configura en Ajustes → Políticas de asignación.

## Horarios laborales
pantallas: ajustes_horarios
En Ajustes → Horarios laborales un administrador elige la bandeja, prende «Usar este horario en la bandeja», elige la zona horaria y define los días y horas de atención. Sin el horario prendido, la IA no ofrece citas. Fuera de ese horario, el chat de tu web avisa que no hay nadie.

## Mi perfil, idioma y contraseña
pantallas: ajustes_perfil, ajustes_seguridad
En Ajustes → Mi perfil cambiás tu nombre, tu foto y el idioma de la interfaz. La contraseña se cambia en Ajustes → Seguridad con "Actualizar contraseña".

## Notificaciones
pantallas: ajustes_notificaciones, notificaciones
La campanita de arriba muestra todas las notificaciones. En Ajustes → Notificaciones elegís cuáles te llegan por correo o en la app. Si ahí ves Telegram, tocá "Conectar Telegram" y elegís también cuáles te llegan a tu Telegram.

## Publicaciones en redes
pantallas: calendario, agente, medios, estadisticas
Calendario programa publicaciones en las redes conectadas. Agente es un chat con IA que ayuda a escribirlas y programarlas. Medios guarda imágenes y videos, y Estadísticas muestra cómo les fue. Los totales y las previsiones de Estadísticas no incluyen YouTube, porque sus reglas no lo permiten: sus cifras están en esa misma pantalla, en su canal.

## Conversions API de Meta
pantallas: ajustes_conversions
En Ajustes → Conversions API un administrador elige qué avisarle a Meta cuando una conversación que vino de un anuncio termina en interesado o venta. Necesita que Meta apruebe el permiso de la app.

## Conectar asistentes externos (MCP y Apps OAuth)
pantallas: ajustes_oauth, ajustes_mcp
En Ajustes → Apps OAuth conectás Claude, ChatGPT, Codex, Gemini (con Antigravity), Grok o Copilot con tu usuario y revocás permisos en "Apps aprobadas". Los tokens de servidor o automatización (n8n, scripts) los crea un administrador en Ajustes → API y MCP con "Nuevo token". En YouTube no publican ni ven datos del canal: lo que preparan queda como borrador en Calendario hasta que un administrador lo programa.

## Avisar a otro sistema (webhooks)
pantallas: ajustes_webhooks
En Ajustes → Webhooks un administrador carga la dirección de otro sistema (n8n, un agente propio) y elige qué eventos le manda AloStudio apenas pasan: mensajes (con sus archivos y lo que dicen los audios), conversaciones, contactos, citas, publicaciones y campañas terminadas. Si ese sistema no los recibe, avisa a los administradores.

## Facturación y planes
pantallas: ajustes_facturacion
En Ajustes → Facturación un administrador revisa el plan activo (Basic, Pro o Max), cambia de plan, carga créditos de IA o actualiza el medio de pago. La IA se cuenta en créditos: cada plan trae una cantidad por mes (4.000 en Basic, 12.000 en Pro y 30.000 en Max; 2.000 durante la prueba gratis) y se pueden cargar más desde USD 5 (cada USD son 1.000 créditos, no vencen). Una respuesta de la IA en el chat suele gastar menos de 1 crédito y un minuto de llamada con la IA, unos 100. Si se terminan durante una llamada, la IA se despide y corta.
Los tres planes incluyen 5 usuarios, contando administradores, operadores e invitaciones sin aceptar. Cada usuario extra suma USD 10 por mes: el panel lo pregunta antes de mandar la invitación y se cobra con la próxima factura. Al quitar a alguien, deja de cobrarse desde la factura siguiente.

## Cambiar de cuenta y de tema
pantallas: inicio
El selector arriba a la derecha cambia entre las cuentas que tenés. La luna en la barra de arriba cambia entre tema claro y oscuro.

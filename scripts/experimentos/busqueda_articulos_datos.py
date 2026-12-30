"""Datos para medir la búsqueda del Centro de ayuda (``busqueda_articulos_medir.py``).

Ocho negocios inventados, de rubros distintos y en los siete idiomas del
panel. Cada uno es un portal con ocho artículos cortos y uno largo.

* ``articulos``: (id, título, contenido).
* ``consultas``: (lo que escribe un visitante, id del artículo que lo
  responde), una por artículo corto.
* ``hondas``: preguntas que responde una sola sección del artículo largo.
* ``otro_idioma``: igual, pero preguntando en un idioma que no es el del
  artículo.

Las preguntas se escribieron antes de medir, tratando de no repetir las
palabras del artículo.
"""

PORTALES = [
    # ------------------------------------------------------------------ 1
    {
        "id": "restaurante",
        "idioma": "es",
        "articulos": [
            (
                "reservas",
                "Cómo reservar una mesa",
                "Las mesas se reservan desde la web o por teléfono, con hasta 30 días de "
                "anticipación. Elegí el día, el turno y la cantidad de personas, y te llega "
                "un mensaje de confirmación. Los viernes y sábados de noche solo trabajamos "
                "con reserva; el resto de los días dejamos la mitad del salón para quien "
                "llega sin avisar.",
            ),
            (
                "cambiar-reserva",
                "Cambiar o cancelar una reserva",
                "Abrí el mensaje de confirmación y tocá «Modificar». Podés mover el horario, "
                "corregir la cantidad de comensales o cancelar sin costo hasta tres horas "
                "antes. Si faltan menos de tres horas, llamanos: hacemos lo posible por "
                "acomodarte. La mesa se guarda 15 minutos después de la hora acordada.",
            ),
            (
                "envios",
                "Zonas y horarios de entrega a domicilio",
                "Entregamos en un radio de cinco kilómetros desde el local, todos los días de "
                "12 a 15 y de 20 a 23:30. Al escribir tu dirección en la web se ve si "
                "llegamos y cuánto cuesta. Con lluvia fuerte la demora puede pasar de 45 a "
                "80 minutos.",
            ),
            (
                "alergenos",
                "Alérgenos e intolerancias",
                "La carta marca con un ícono los platos sin gluten, sin lactosa, con frutos "
                "secos y con mariscos. La pasta sin gluten se cocina en una olla aparte, pero "
                "la cocina no es un ambiente libre de harina. Avisale a quien te atienda si "
                "tu alergia es grave, así la cocina cambia tablas y utensilios.",
            ),
            (
                "grupos",
                "Grupos y festejos",
                "Para más de diez personas armamos un menú fijo con entrada, principal y "
                "postre. El salón del fondo se puede cerrar para hasta 40 invitados. Podés "
                "traer tu propia torta sin cargo; decoración y música, a coordinar una "
                "semana antes. Se pide una seña del 20 %.",
            ),
            (
                "mediodia",
                "Menú del mediodía",
                "De lunes a viernes, de 12 a 15, hay un menú con plato del día, bebida y café "
                "a precio fijo. El plato cambia cada día y se publica a las 10 en las "
                "historias. No corre en feriados ni para llevar.",
            ),
            (
                "pagos",
                "Formas de pago y factura",
                "Aceptamos efectivo, tarjetas de débito y crédito y transferencia. Para "
                "dividir la cuenta, avisá antes de que la cerremos. Si necesitás la factura "
                "con los datos de tu empresa, pedila antes de pagar: después no se puede "
                "cambiar.",
            ),
            (
                "regalo",
                "Tarjetas de regalo",
                "Las tarjetas de regalo se compran en la web por el monto que quieras y "
                "llegan por correo, listas para imprimir o reenviar. Valen seis meses y se "
                "usan en una o varias visitas. No se cambian por dinero.",
            ),
            (
                "pedidos",
                "Guía completa de pedidos por la web",
                "Esta guía recorre un pedido de punta a punta, desde que elegís los platos "
                "hasta que llega a tu puerta.\n\n"
                "## Crear tu cuenta\n\n"
                "No hace falta una cuenta para pedir, pero con ella quedan guardadas tus "
                "direcciones y tus platos favoritos. Se crea con tu correo o con tu número "
                "de celular. Si ya pediste antes como invitado con el mismo correo, tus "
                "pedidos anteriores aparecen solos en el historial. Para borrar la cuenta, "
                "entrá a tu perfil y elegí «Eliminar cuenta»; los comprobantes se conservan "
                "por obligación contable.\n\n"
                "## Elegir y personalizar los platos\n\n"
                "Cada plato muestra sus ingredientes y un botón para quitar o agregar. Los "
                "agregados con costo se suman al total antes de confirmar. En «Notas para la "
                "cocina» podés pedir el punto de la carne o que la salsa venga aparte. Si un "
                "plato aparece en gris, se terminó por hoy. Las ensaladas llevan el aderezo "
                "separado para que no se marchiten en el camino. Las hamburguesas se "
                "preparan a punto salvo que indiques otra cosa.\n\n"
                "## Elegir la hora\n\n"
                "Al confirmar, la web ofrece «Lo antes posible» o «Programar». Con "
                "«Programar» elegís una franja de media hora de hoy o de los próximos tres "
                "días, y la cocina empieza a preparar el pedido con el tiempo justo. Un "
                "pedido programado se puede mover o anular hasta una hora antes de la "
                "franja.\n\n"
                "## Cupones y promociones\n\n"
                "En el último paso, arriba del total, hay un campo que dice «Tengo un "
                "cupón». Escribí el código tal como lo recibiste y tocá «Aplicar»: el "
                "descuento se ve al momento. Se usa uno por pedido y no se suma a las "
                "promociones del día. Si dice que venció o que no corresponde, revisá la "
                "fecha y el monto mínimo en el mensaje donde te llegó.\n\n"
                "## Propina para quien reparte\n\n"
                "Se puede dejar una propina antes de pagar o después de recibir, desde el "
                "seguimiento. El total va para la persona que hizo la entrega; el local no "
                "se queda con nada.\n\n"
                "## Seguir el pedido\n\n"
                "Con el pedido confirmado se abre una pantalla con cuatro pasos: recibido, "
                "en la cocina, en camino y entregado. Cuando sale, se ve en el mapa por "
                "dónde viene. Si nadie abre la puerta, quien reparte espera diez minutos y "
                "llama dos veces antes de volver.\n\n"
                "## Si algo vino mal\n\n"
                "Si faltó un plato, vino uno distinto o llegó frío, entrá al pedido y tocá "
                "«Tuve un problema» dentro de las 24 horas. Marcá qué pasó y, si podés, sumá "
                "una foto. Elegís entre que te lo mandemos de nuevo o que te devolvamos la "
                "plata de ese plato. La devolución vuelve por el mismo medio con el que "
                "pagaste y tarda entre tres y diez días, según el banco.\n\n"
                "## Retirar en el local\n\n"
                "Si preferís pasar a buscarlo, elegí «Retiro». No tiene costo de envío. Te "
                "avisamos cuando está listo y lo guardamos caliente hasta 30 minutos. Hay "
                "dos lugares para estacionar enfrente, reservados para retiros.",
            ),
        ],
        "consultas": [
            ("hace falta reservar o voy directo", "reservas"),
            ("se nos sumaron dos personas mas a la mesa", "cambiar-reserva"),
            ("llegan a mi barrio?", "envios"),
            ("soy celiaco que puedo comer", "alergenos"),
            ("puedo llevar una torta de cumpleaños", "grupos"),
            ("cuanto sale almorzar un martes", "mediodia"),
            ("hacen factura a nombre de empresa", "pagos"),
            ("quiero regalarle una cena a mi vieja", "regalo"),
        ],
        "hondas": [
            ("me trajeron otra cosa de la que pedi", "pedidos"),
            ("donde pongo el codigo de descuento", "pedidos"),
            ("puedo pedir ahora para que llegue mañana", "pedidos"),
            ("dejarle algo de plata al repartidor", "pedidos"),
            ("como borro mi usuario", "pedidos"),
            ("la carne la quiero bien cocida", "pedidos"),
            ("por donde viene mi comida", "pedidos"),
            ("puedo pasar a buscarlo yo", "pedidos"),
        ],
        "otro_idioma": [
            ("is there anything without nuts on the menu", "alergenos"),
            ("vocês entregam em casa?", "envios"),
        ],
    },
    # ------------------------------------------------------------------ 2
    {
        "id": "dentista",
        "idioma": "en",
        "articulos": [
            (
                "first-visit",
                "What to expect at your first visit",
                "Please arrive ten minutes early to fill in your medical history. The dentist "
                "examines your teeth and gums, takes X-rays if they are needed and talks you "
                "through a treatment plan with prices. Allow about an hour. Cleaning is "
                "usually booked separately.",
            ),
            (
                "insurance",
                "Insurance and payment plans",
                "We work with most dental insurers and send the claim for you. You only pay "
                "the part your policy does not cover. For treatments over 300 you can split "
                "the cost into three, six or twelve monthly payments without interest, after "
                "a quick credit check.",
            ),
            (
                "emergencies",
                "Dental emergencies outside opening hours",
                "Call the main number and press 2 to reach the dentist on duty, day or night. "
                "Severe swelling, bleeding that does not stop or a broken or lost tooth are "
                "seen the same day. If an adult tooth comes out, hold it by the crown, keep "
                "it in milk and come within the hour.",
            ),
            (
                "children",
                "Dentistry for children",
                "We recommend a first check-up around the first birthday. Children's visits "
                "are short and playful, and a parent can stay in the room. We offer fluoride "
                "varnish and sealants from age six. Under-16s are seen free of charge on the "
                "first Wednesday of the month.",
            ),
            (
                "whitening",
                "Teeth whitening options",
                "You can whiten in the chair in one 90-minute session or at home with custom "
                "trays over two weeks. Most people go four to eight shades lighter. Crowns "
                "and veneers do not change colour. The effect lasts one to three years, less "
                "if you drink a lot of coffee or red wine.",
            ),
            (
                "reschedule",
                "Rescheduling or missing an appointment",
                "Use the link in your reminder to pick another day. We ask for 24 hours' "
                "notice. The first missed appointment is free; after that there is a small "
                "fee, because someone on the waiting list could have used the slot.",
            ),
            (
                "records",
                "Requesting your records and X-rays",
                "You are entitled to a copy of your file. Send the form on this page with a "
                "photo of your ID and we email the documents within five working days, or "
                "forward them directly to another practice. There is no charge for digital "
                "copies.",
            ),
            (
                "anxiety",
                "Nervous patients and sedation",
                "Tell us when you book and we will plan extra time. You can agree on a hand "
                "signal to stop, listen to music or bring someone along. For longer "
                "treatments we offer laughing gas or conscious sedation; with sedation "
                "you need an adult to take you home.",
            ),
            (
                "aftercare",
                "Aftercare guide for every treatment",
                "Keep this page handy after your visit. It covers what is normal, what is "
                "not, and when to call us.\n\n"
                "## After any local anaesthetic\n\n"
                "Your lip and tongue stay numb for two to four hours. Do not eat until the "
                "feeling returns, or you may bite yourself without noticing. Hot drinks are "
                "risky for the same reason. Children often chew their lip, so keep an eye on "
                "them.\n\n"
                "## After a cleaning\n\n"
                "Gums can be tender for a day. Brush gently with a soft brush. If you were "
                "told you have gum disease, a little bleeding when flossing is expected for "
                "the first week and should fade as the gums heal. Avoid strongly coloured "
                "food for 24 hours if your teeth were polished.\n\n"
                "## After a filling\n\n"
                "A filled tooth may react to cold, sweet things or pressure for two to four "
                "weeks. That is the nerve settling down. White fillings are hard as soon as "
                "you leave; silver ones need 24 hours before you chew on that side. If the "
                "bite feels too high, call us: it takes five minutes to adjust and it will "
                "not wear down by itself.\n\n"
                "## After an extraction\n\n"
                "Bite on the gauze for 30 minutes. A blood clot has to stay in the socket, so "
                "for three days do not rinse hard, use a straw or smoke; losing the clot "
                "causes a dry socket, which is very painful. From the second day, rinse "
                "gently with warm salty water after meals. Eat soft, cool food at first. "
                "Swelling peaks on day two and then goes down. Stitches dissolve in one to "
                "two weeks.\n\n"
                "## After a root canal\n\n"
                "The tooth can ache when you chew for a few days; ordinary painkillers are "
                "enough. Until the final crown is fitted the tooth is fragile, so avoid nuts "
                "and hard bread on that side.\n\n"
                "## Crowns and bridges\n\n"
                "A temporary crown is held with weak cement on purpose. If it comes off, keep "
                "it, clean it and put it back with a dab of denture paste from the pharmacy "
                "until we can see you in the next day or two. Do not use household glue. "
                "Slide the floss out sideways instead of pulling it up.\n\n"
                "## Braces and aligners\n\n"
                "Pressure for three or four days after each adjustment is normal. If a "
                "bracket detaches or the end of the wire scratches your cheek, cover it with "
                "a small ball of orthodontic wax and book a short repair visit. Wear "
                "aligners 22 hours a day; if you lose one, go back to the previous set and "
                "call us.\n\n"
                "## Implants\n\n"
                "Follow the extraction advice for the first week. The implant takes three to "
                "six months to join the bone. Come in every six months so we can check the "
                "gum around it.",
            ),
        ],
        "consultas": [
            ("how long does the first appointment take", "first-visit"),
            ("can i pay in installments", "insurance"),
            ("i knocked out a tooth on saturday night", "emergencies"),
            ("do you see toddlers", "children"),
            ("how white can my teeth get", "whitening"),
            ("need to move my cleaning to next week", "reschedule"),
            ("moving abroad and want my file sent to a new dentist", "records"),
            ("im terrified of the dentist", "anxiety"),
        ],
        "hondas": [
            ("when can i smoke after having a tooth pulled", "aftercare"),
            ("my temporary crown fell off", "aftercare"),
            ("wire is poking the inside of my cheek", "aftercare"),
            ("is it normal that my new filling hurts with cold water", "aftercare"),
            ("my lip is still numb, can i eat", "aftercare"),
            ("gums bleed when i floss", "aftercare"),
            ("i lost my aligner", "aftercare"),
            ("how long until the implant heals", "aftercare"),
        ],
        "otro_idioma": [
            ("me da mucho miedo ir al dentista", "anxiety"),
            ("peut-on payer en plusieurs fois", "insurance"),
        ],
    },
    # ------------------------------------------------------------------ 3
    {
        "id": "pousada",
        "idioma": "pt",
        "articulos": [
            (
                "checkin",
                "Horários de check-in e check-out",
                "O check-in começa às 14h e o check-out vai até as 11h. Se você chegar antes ou "
                "for embora mais tarde, guardamos a bagagem na recepção sem custo. A saída "
                "tardia, até as 16h, depende da ocupação e custa metade da diária.",
            ),
            (
                "cancelamento",
                "Política de cancelamento",
                "Cancelando até sete dias antes da chegada, devolvemos o valor inteiro. Entre "
                "seis e dois dias, fica retida uma diária. Com menos de 48 horas ou em caso "
                "de não comparecimento, não há reembolso, mas você pode mudar as datas uma "
                "vez dentro do mesmo ano.",
            ),
            (
                "cafe",
                "Café da manhã",
                "O café da manhã está incluído e é servido das 7h às 10h30 na varanda. Há pães "
                "caseiros, frutas, ovos na hora e sucos. Avise na véspera se precisar de algo "
                "sem glúten, sem lactose ou só com ingredientes vegetais. Para quem sai cedo, "
                "preparamos um lanche para levar.",
            ),
            (
                "pets",
                "Animais de estimação",
                "Recebemos cães e gatos de até 15 quilos nos chalés com jardim, por uma taxa "
                "única de limpeza. Eles não podem ficar sozinhos no quarto nem entrar na área "
                "da piscina. Traga a carteira de vacinação em dia.",
            ),
            (
                "chegar",
                "Como chegar e traslado",
                "Estamos a 40 minutos do aeroporto e a dez minutos da rodoviária. Oferecemos "
                "traslado em carro para até quatro pessoas: mande o número do voo com dois "
                "dias de antecedência e o motorista espera você no desembarque. Quem vem "
                "dirigindo tem estacionamento gratuito.",
            ),
            (
                "criancas",
                "Crianças e camas extras",
                "Crianças de até cinco anos não pagam se dormirem na cama dos pais. Temos "
                "berços e cadeiras de alimentação sem custo; é só pedir na reserva. A cama "
                "extra para maiores de seis anos custa 30 % da diária.",
            ),
            (
                "pagamento",
                "Formas de pagamento",
                "Para garantir a reserva pedimos 30 % adiantado, por transferência ou cartão. "
                "O restante é pago na chegada e pode ser dividido em até três vezes sem "
                "juros. Emitimos nota em nome de pessoa física ou de empresa.",
            ),
            (
                "passeios",
                "Passeios e bicicletas",
                "Alugamos bicicletas por hora ou por dia, com capacete e cadeado. A recepção "
                "marca trilhas com guia, passeio de barco e aulas de surfe. Em dias de chuva "
                "os passeios de barco são remarcados sem custo.",
            ),
            (
                "manual",
                "Manual do hóspede",
                "Tudo o que você precisa saber durante a estadia, organizado por assunto.\n\n"
                "## Chave e portão\n\n"
                "Cada quarto tem um cartão que abre a porta e também o portão da rua depois "
                "das 22h. Pedimos que ele seja devolvido na saída. A luz do quarto só "
                "funciona com o cartão no suporte ao lado da porta. Se quiser um segundo "
                "cartão, peça na recepção; não há custo.\n\n"
                "## Ar-condicionado e água quente\n\n"
                "O controle fica na parede, perto da cama. O aparelho desliga sozinho quando a "
                "varanda está aberta. A água é aquecida pelo sol e, em dias nublados, por um "
                "sistema elétrico: espere cerca de um minuto até ela esquentar. Se não "
                "esquentar, ligue para o ramal 9 e alguém vai verificar na hora.\n\n"
                "## Limpeza e toalhas\n\n"
                "Os quartos são arrumados entre 9h e 13h. Trocamos as toalhas quando você as "
                "deixa no chão do banheiro e os lençóis a cada três noites. Para não ser "
                "incomodado, pendure o aviso na maçaneta. Toalhas de praia são emprestadas "
                "na recepção.\n\n"
                "## Internet\n\n"
                "A rede se chama Hospedes e cobre os quartos, a varanda e a piscina. A senha "
                "está impressa no verso do cartão da porta e muda toda segunda-feira. Para "
                "chamadas de vídeo, o sinal é melhor na sala de leitura.\n\n"
                "## Cofre\n\n"
                "Há um cofre dentro do armário. Para fechar, digite quatro números e aperte a "
                "tecla vermelha; para abrir, digite os mesmos números. Se esquecer a "
                "combinação, a gerência abre na sua presença, com um documento. Não nos "
                "responsabilizamos por objetos deixados fora dele.\n\n"
                "## Piscina\n\n"
                "Funciona das 8h às 20h e não tem salva-vidas. Menores de 12 anos precisam "
                "estar com um adulto. Não use copos de vidro na borda: o bar serve em copos "
                "de plástico duro. Tome uma ducha antes de entrar.\n\n"
                "## Silêncio e visitas\n\n"
                "Entre 22h e 8h pedimos silêncio nas áreas comuns. Quem não está hospedado "
                "pode visitar até as 21h, depois de se identificar na recepção. Festas nos "
                "quartos não são permitidas.\n\n"
                "## Lavanderia\n\n"
                "Deixe a roupa no saco azul antes das 9h e ela volta no dia seguinte, "
                "passada. O preço por peça está na lista dentro do armário. Há também uma "
                "máquina que funciona com fichas, atrás da recepção.\n\n"
                "## Objetos esquecidos\n\n"
                "O que encontramos depois da saída fica guardado por 90 dias. Escreva para nós "
                "com a data da estadia e a descrição; enviamos pelo correio e você paga só o "
                "frete.\n\n"
                "## Acessibilidade\n\n"
                "Dois quartos do térreo têm portas largas, barras no banheiro e chuveiro sem "
                "degrau. A rampa para a varanda fica à esquerda da entrada.",
            ),
        ],
        "consultas": [
            ("posso deixar as malas depois de sair do quarto", "checkin"),
            ("desisti da viagem, recebo meu dinheiro de volta?", "cancelamento"),
            ("tem opção vegana de manhã", "cafe"),
            ("posso levar meu cachorro", "pets"),
            ("vcs buscam a gente no aeroporto", "chegar"),
            ("viajo com um bebê, onde ele dorme", "criancas"),
            ("dá pra parcelar no cartão", "pagamento"),
            ("quero alugar uma bike", "passeios"),
        ],
        "hondas": [
            ("esqueci meu carregador no quarto depois que fui embora", "manual"),
            ("qual é a senha do wifi", "manual"),
            ("não lembro o código que coloquei no cofre", "manual"),
            ("até que horas posso nadar", "manual"),
            ("do chuveiro só sai água fria", "manual"),
            ("quero lavar umas roupas", "manual"),
            ("minha mãe usa cadeira de rodas", "manual"),
            ("um amigo pode vir me ver", "manual"),
        ],
        "otro_idioma": [
            ("can i bring my dog", "pets"),
            ("a que hora puedo entrar a la habitacion", "checkin"),
        ],
    },
    # ------------------------------------------------------------------ 4
    {
        "id": "salle",
        "idioma": "fr",
        "articulos": [
            (
                "inscription",
                "S'inscrire et choisir une formule",
                "L'inscription se fait en ligne ou à l'accueil avec une pièce d'identité. Trois "
                "formules : heures creuses, illimitée et illimitée avec cours. Le tarif "
                "mensuel est affiché sur la page des formules, sans frais de dossier. La "
                "première semaine est offerte.",
            ),
            (
                "resiliation",
                "Résilier son contrat",
                "Vous pouvez mettre fin au contrat à tout moment depuis votre espace membre, "
                "avec un mois de préavis. Un courriel confirme la date de fin. En cas de "
                "déménagement ou de raison médicale, le préavis ne s'applique pas si vous "
                "joignez un justificatif.",
            ),
            (
                "pause",
                "Mettre son contrat en pause",
                "Une fois par an, vous pouvez geler votre contrat de un à trois mois : voyage, "
                "blessure ou simple manque de temps. Rien n'est prélevé pendant cette période "
                "et la date de fin est repoussée d'autant. Faites la demande au moins cinq "
                "jours avant le prochain prélèvement.",
            ),
            (
                "cours",
                "Réserver un cours collectif",
                "Les places s'ouvrent sept jours à l'avance dans l'application. Si le cours est "
                "complet, inscrivez-vous sur la liste d'attente. Libérez votre place au moins "
                "deux heures avant : après trois absences sans prévenir, les réservations sont "
                "bloquées une semaine.",
            ),
            (
                "coach",
                "Séances avec un coach",
                "Un bilan gratuit de 30 minutes permet de fixer vos objectifs. Le coach vous "
                "prépare ensuite un plan d'entraînement et l'ajuste chaque mois. Les séances "
                "individuelles se vendent à l'unité ou par lot de dix.",
            ),
            (
                "invites",
                "Venir avec un invité",
                "Chaque membre peut faire découvrir la salle à une personne deux fois par mois. "
                "Elle se présente à l'accueil avec vous, signe une décharge et profite de "
                "tous les espaces, sauf les cours collectifs.",
            ),
            (
                "vestiaires",
                "Casiers, vestiaires et serviettes",
                "Les casiers s'utilisent à la journée avec votre propre cadenas ; ils sont vidés "
                "chaque soir. Une serviette est obligatoire sur les appareils. Si vous avez "
                "oublié la vôtre, l'accueil en loue. Les douches ferment 15 minutes avant la "
                "salle.",
            ),
            (
                "appli",
                "Entrer avec l'application",
                "Ouvrez l'application et présentez le code affiché devant le lecteur de la "
                "porte. Le code change toutes les 30 secondes : une capture d'écran ne marche "
                "pas. Si la porte reste fermée, activez le Bluetooth, montez la luminosité et "
                "vérifiez que votre dernier paiement est passé.",
            ),
            (
                "reglement",
                "Règlement intérieur et questions fréquentes",
                "Ce document réunit les règles de la salle et les réponses aux questions que "
                "l'équipe reçoit le plus souvent.\n\n"
                "## Tenue et chaussures\n\n"
                "Des chaussures propres, réservées à l'intérieur, sont obligatoires. Pas de jean "
                "ni de sandales sur les machines. Les chaussettes suffisent dans la salle de "
                "yoga et de stretching. Le port du haut est obligatoire partout, y compris en "
                "été. Les bijoux qui dépassent doivent être retirés avant de soulever des "
                "charges.\n\n"
                "## Utiliser le matériel\n\n"
                "Rangez les poids après chaque série et essuyez l'appareil avec le produit mis à "
                "disposition. Aux heures de pointe, on limite le tapis de course à 30 minutes. "
                "Si une machine est en panne, scannez l'étiquette collée dessus : l'équipe "
                "technique reçoit l'alerte aussitôt et indique le délai de réparation. Pour "
                "les charges lourdes, demandez une parade.\n\n"
                "## Respect des autres\n\n"
                "Le téléphone se met en silencieux et les appels se passent dehors. Filmer est "
                "permis si personne d'autre n'apparaît à l'image. La musique s'écoute avec des "
                "écouteurs. Tout comportement déplacé entraîne l'exclusion.\n\n"
                "## Âge minimum\n\n"
                "Les jeunes peuvent s'entraîner à partir de 14 ans avec l'autorisation écrite "
                "d'un parent, et seulement entre 14 h et 18 h en semaine. Jusqu'à 16 ans, la "
                "zone des charges libres se fait avec un coach. Il n'y a pas de garderie.\n\n"
                "## Santé\n\n"
                "Un questionnaire remplace le certificat médical, sauf si vous répondez oui à "
                "l'une des questions. En cas de malaise, appuyez sur un bouton rouge : il y en "
                "a dans chaque pièce, à côté du défibrillateur.\n\n"
                "## Horaires et jours fériés\n\n"
                "La salle ouvre de 6 h à 23 h en semaine et de 8 h à 20 h le week-end. Les "
                "jours fériés, l'horaire du dimanche s'applique. Nous fermons deux jours par "
                "an : Noël et le premier de l'an.\n\n"
                "## Problèmes de paiement\n\n"
                "Si la banque refuse le prélèvement, nous le représentons cinq jours plus tard "
                "sans frais. Au deuxième refus, l'accès est suspendu jusqu'au règlement par "
                "carte dans l'espace membre. Pour changer de compte bancaire, saisissez le "
                "nouvel IBAN avant le 25 du mois.\n\n"
                "## Venir en voiture ou à vélo\n\n"
                "Le parking souterrain offre deux heures aux membres : validez le ticket à "
                "l'accueil avant de partir. Un local fermé accueille les vélos, au même "
                "niveau.\n\n"
                "## Objets trouvés\n\n"
                "Ils restent un mois à l'accueil, puis sont donnés à une association.",
            ),
        ],
        "consultas": [
            ("c'est combien par mois", "inscription"),
            ("comment arreter mon abo", "resiliation"),
            ("je pars 2 mois a l'etranger je veux pas payer pour rien", "pause"),
            ("annuler ma place au yoga de ce soir", "cours"),
            ("quelqu'un pour me faire un programme", "coach"),
            ("est ce que mon copain peut venir essayer", "invites"),
            ("faut il apporter un cadenas", "vestiaires"),
            ("le lecteur ne reconnait pas mon telephone a l'entree", "appli"),
        ],
        "hondas": [
            ("mon fils de 15 ans peut s'entrainer chez vous", "reglement"),
            ("ma banque a rejeté le paiement", "reglement"),
            ("vous etes ouverts le 25 decembre", "reglement"),
            ("ou est ce que je peux me garer", "reglement"),
            ("je peux filmer mes exercices", "reglement"),
            ("une machine ne marche plus", "reglement"),
            ("il faut un mot du medecin", "reglement"),
            ("j'ai perdu ma montre chez vous", "reglement"),
        ],
        "otro_idioma": [
            ("how do i cancel my membership", "resiliation"),
            ("puedo ir con un amigo", "invites"),
        ],
    },
    # ------------------------------------------------------------------ 5
    {
        "id": "fahrrad",
        "idioma": "de",
        "articulos": [
            (
                "versand",
                "Versand und Lieferzeiten",
                "Zubehör verschicken wir innerhalb von zwei Werktagen. Fahrräder kommen zu 95 % "
                "montiert mit der Spedition, die vorher einen Termin mit Ihnen abstimmt; das "
                "dauert fünf bis zehn Werktage. Den Link zur Sendungsverfolgung erhalten Sie "
                "per E-Mail.",
            ),
            (
                "rueckgabe",
                "Rückgabe und Umtausch",
                "Sie können Ihre Bestellung innerhalb von 30 Tagen zurückgeben. Fahrräder "
                "dürfen höchstens zehn Kilometer gefahren sein. Drucken Sie das Etikett aus "
                "dem Kundenkonto aus; bei Fahrrädern holt die Spedition den Karton ab. Den "
                "Betrag erstatten wir innerhalb einer Woche.",
            ),
            (
                "garantie",
                "Garantie und Reklamation",
                "Auf Rahmen geben wir zehn Jahre Garantie, auf alle anderen Teile zwei Jahre. "
                "Verschleißteile wie Reifen, Ketten und Beläge sind ausgenommen. Schicken Sie "
                "uns Fotos vom Schaden und die Rechnung, dann melden wir uns innerhalb von "
                "drei Tagen.",
            ),
            (
                "werkstatt",
                "Werkstatttermin buchen",
                "Wählen Sie online Tag und Art der Arbeit: kleine Inspektion, große Inspektion "
                "oder Reparatur. Bringen Sie das Rad bis 10 Uhr, meist ist es am nächsten Tag "
                "fertig. Übersteigen die Kosten den Voranschlag, rufen wir vorher an.",
            ),
            (
                "leasing",
                "Dienstrad-Leasing",
                "Ihre Firma least das Rad und zieht die Rate vom Bruttogehalt ab. Sie suchen es "
                "bei uns aus, wir schicken das Angebot an das Leasingportal und nach der "
                "Freigabe holen Sie es ab. Nach 36 Monaten können Sie es übernehmen.",
            ),
            (
                "groesse",
                "Die richtige Rahmengröße finden",
                "Messen Sie Ihre Schrittlänge ohne Schuhe und tragen Sie sie im Rechner ein. "
                "Für Stadträder gilt Schrittlänge mal 0,66, für Rennräder mal 0,67. Liegen Sie "
                "zwischen zwei Werten, nehmen Sie den kleineren, wenn Sie sportlich sitzen "
                "möchten.",
            ),
            (
                "probefahrt",
                "Probefahrt vereinbaren",
                "In unseren Läden können Sie jedes ausgestellte Modell eine halbe Stunde testen. "
                "Bringen Sie einen Ausweis und möglichst einen Helm mit. Samstags empfehlen "
                "wir eine Anmeldung.",
            ),
            (
                "zahlung",
                "Zahlungsarten und Ratenkauf",
                "Sie zahlen per Karte, Überweisung, Rechnung oder in 6 bis 24 Monatsraten. Für "
                "die Finanzierung brauchen Sie einen Ausweis und eine Bankverbindung; die "
                "Zusage kommt meist sofort. Bei Vorkasse gibt es 2 % Nachlass.",
            ),
            (
                "ebike",
                "E-Bike-Handbuch: Akku, Motor, Display und Pflege",
                "Dieses Handbuch gilt für alle Elektroräder aus unserem Sortiment. Heben Sie es "
                "auf, auch wenn Sie das Rad weiterverkaufen.\n\n"
                "## Vor der ersten Fahrt\n\n"
                "Laden Sie den Akku einmal vollständig, bevor Sie losfahren. Prüfen Sie "
                "Reifendruck, Bremsen und Licht. Stellen Sie den Sattel so ein, dass das Bein "
                "am tiefsten Punkt fast gestreckt ist. Üben Sie das Anfahren in der kleinsten "
                "Unterstützungsstufe auf einem leeren Platz: Der Motor schiebt früher an, als "
                "viele erwarten. Nach 200 Kilometern gehört das Rad zur ersten Inspektion, "
                "weil sich Speichen und Schrauben setzen.\n\n"
                "## Unterstützungsstufen\n\n"
                "Mit den Tasten am Lenker wechseln Sie zwischen Eco, Tour und Turbo. Eco reicht "
                "auf ebener Strecke, Turbo ist für steile Anstiege gedacht. Die Schiebehilfe "
                "hält das Rad bei Schrittgeschwindigkeit, solange Sie die Taste drücken. Ab "
                "25 Kilometern pro Stunde schaltet der Motor ab.\n\n"
                "## Akku laden\n\n"
                "Verwenden Sie nur das mitgelieferte Ladegerät. Eine volle Ladung dauert vier bis "
                "sechs Stunden. Für den Alltag ist es schonender, zwischen 20 und 80 Prozent zu "
                "bleiben. Laden Sie nie unbeaufsichtigt neben brennbaren Gegenständen.\n\n"
                "## Reichweite bei Kälte\n\n"
                "Unter zehn Grad liefert der Akku bis zu einem Drittel weniger Energie. Bewahren "
                "Sie ihn in der Wohnung auf und setzen Sie ihn erst kurz vor der Fahrt ein. Eine "
                "Hülle aus Neopren hilft auf langen Strecken. Sobald es wärmer wird, ist die "
                "volle Reichweite wieder da.\n\n"
                "## Schloss und Schlüssel\n\n"
                "Zum Akkuschloss gehören zwei Schlüssel mit einer Nummer auf dem Anhänger. "
                "Notieren Sie diese Nummer: Damit bestellen wir Ersatz in drei Tagen. Ohne "
                "Nummer muss der Zylinder in der Werkstatt getauscht werden.\n\n"
                "## Meldungen auf dem Display\n\n"
                "500: Neustart, zehn Sekunden warten. 503: Der Geschwindigkeitssensor bekommt "
                "kein Signal, meist ist der Magnet an der Speiche verrutscht. 540: Der Motor "
                "ist zu heiß, lassen Sie ihn abkühlen. 602: Akku abnehmen und Kontakte trocken "
                "abwischen. Bleibt eine Meldung nach dem Neustart, buchen Sie einen Termin.\n\n"
                "## Reinigung\n\n"
                "Nehmen Sie Akku und Display ab. Kein Hochdruckreiniger, das Wasser dringt in "
                "die Lager. Ein feuchtes Tuch und milde Seife genügen. Danach die Kette ölen "
                "und überschüssiges Öl abwischen.\n\n"
                "## Mitnahme\n\n"
                "Auf dem Autoträger den Akku abnehmen und auf die Stützlast achten. Im "
                "Fernverkehr der Bahn brauchen Sie einen Stellplatz mit Reservierung. "
                "Fluggesellschaften lehnen Akkus über 160 Wattstunden ab, also praktisch alle "
                "unsere Räder; mieten Sie am Reiseziel eines.\n\n"
                "## Überwintern\n\n"
                "Lagern Sie den Akku bei 10 bis 20 Grad und halb geladen. Alle zwei Monate kurz "
                "nachladen. Das Rad trocken abstellen und die Reifen entlasten.",
            ),
        ],
        "consultas": [
            ("wann kommt mein paket", "versand"),
            ("rad gefällt mir nicht, kann ich es zurückschicken", "rueckgabe"),
            ("rahmen nach einem jahr gebrochen", "garantie"),
            ("bremse quietscht, wer kann das richten", "werkstatt"),
            ("fahrrad über den arbeitgeber bekommen", "leasing"),
            ("ich bin 1,62 m, was passt mir", "groesse"),
            ("kann ich das rad vorher ausprobieren", "probefahrt"),
            ("kann ich monatlich abbezahlen", "zahlung"),
        ],
        "hondas": [
            ("im winter ist die batterie so schnell leer", "ebike"),
            ("darf das elektrorad mit ins flugzeug", "ebike"),
            ("anzeige zeigt fehler 503", "ebike"),
            ("akkuschlüssel verloren", "ebike"),
            ("wie viele stunden muss ich laden", "ebike"),
            ("darf ich mit dem hochdruckreiniger ran", "ebike"),
            ("motor hört bei 25 km/h auf", "ebike"),
            ("rad im zug mitnehmen", "ebike"),
        ],
        "otro_idioma": [
            ("how do i return my order", "rueckgabe"),
            ("quiero probar la bicicleta antes de comprarla", "probefahrt"),
        ],
    },
    # ------------------------------------------------------------------ 6
    {
        "id": "hocho",
        "idioma": "ja",
        "articulos": [
            (
                "haiso",
                "送料と配送日数",
                "全国一律で送料がかかり、一定額以上のご購入で無料になります。平日の正午までのご注文は当日に"
                "発送し、通常一日から三日で到着します。日付と時間帯の指定もできます。発送後に追跡番号を"
                "メールでお知らせします。",
            ),
            (
                "henpin",
                "返品と交換",
                "未使用の商品に限り、到着から十四日以内であれば返品や交換を承ります。注文履歴の「返品する」"
                "からお手続きください。お客様のご都合による場合、返送料はご負担いただきます。刻印を入れた"
                "商品はお受けできません。",
            ),
            (
                "naire",
                "名入れについて",
                "刃の根元に漢字、ひらがな、アルファベットで十文字まで刻印できます。商品ページで「名入れを希望」"
                "を選び、文字を入力してください。職人が一本ずつ手作業で入れるため、発送まで五日ほど長く"
                "かかります。",
            ),
            (
                "togi",
                "研ぎ直しサービス",
                "当店で購入した包丁は、初回無料で研ぎ直します。申し込み後に届く専用の箱に入れてお送りください。"
                "お預かりしてから十日ほどで、新品のような切れ味に戻してお返しします。二回目からは一本ごとに"
                "料金をいただきます。",
            ),
            (
                "gift",
                "ギフト包装",
                "桐箱と和紙を使った包装を選べます。のし紙とメッセージカードは無料です。お届け先がご注文者様と"
                "異なる場合、金額の分かる書類は同封しません。",
            ),
            (
                "shiharai",
                "お支払い方法",
                "クレジットカード、銀行振込、コンビニ決済、代金引換、スマートフォン決済をご利用いただけます。"
                "振込とコンビニの場合は、ご入金を確認してから発送します。領収書は注文履歴から発行できます。",
            ),
            (
                "point",
                "ポイントと会員ランク",
                "ご購入額の一パーセントがポイントとして貯まり、次回から一ポイント一円で使えます。最後のお買い物"
                "から一年で失効します。年間のご購入額に応じてランクが上がり、還元率も高くなります。",
            ),
            (
                "kaigai",
                "海外への発送",
                "刃物の輸入を認めている四十か国にお届けします。国際送料は重さと地域で決まり、カートに表示されます。"
                "関税や現地の税金は受け取る方のご負担です。お届けまで一週間から三週間かかります。",
            ),
            (
                "teire",
                "包丁のお手入れガイド",
                "包丁を長く使っていただくための基本を、項目ごとにまとめました。\n\n"
                "## 使い始める前に\n\n"
                "刃には錆止めの油が薄く塗ってあります。ぬるま湯と中性洗剤で洗い流し、乾いた布で拭いてからお使い"
                "ください。最初の数日は、柔らかい野菜から慣らすと刃が安定します。柄が木の場合は、月に一度、"
                "食用の油を薄くなじませるとひび割れを防げます。\n\n"
                "## 毎日の洗い方\n\n"
                "使い終わったらすぐに手で洗い、水気を拭き取ってください。食器洗い機は使えません。高温と強い洗剤で"
                "柄が割れ、ほかの食器に当たって刃が傷みます。漂白剤につけ置きすることも避けてください。"
                "酸の強いものを切った後は、特に早めに洗うことが大切です。\n\n"
                "## まな板の選び方\n\n"
                "木製か柔らかい樹脂製をおすすめします。ガラスや石、陶器の上で切ると、一度で刃先がつぶれます。"
                "まな板が濡れていると滑りやすいので、下に布巾を敷いてください。\n\n"
                "## 切ってはいけないもの\n\n"
                "凍った食品、骨、かぼちゃの硬いへたは切らないでください。刃が薄いため、欠ける原因になります。"
                "冷凍したものは、半分ほど解凍してから切ると安全です。こじったり、ひねったりする動きも刃を傷めます。"
                "缶や袋を開ける道具として使わないでください。\n\n"
                "## 変色と錆\n\n"
                "鋼の包丁は、使ううちに青や灰色に変わります。これは自然な膜で、錆を防ぐ働きがあります。赤茶色の"
                "点が出た場合は錆ですので、クレンザーをつけたコルクで軽くこすって落としてください。落とした後は"
                "よく洗い、油を薄く塗ります。放っておくと深い穴になります。\n\n"
                "## 家庭での研ぎ方\n\n"
                "月に一度、千番の砥石で研いでください。砥石を十分ほど水につけ、刃を十五度に寝かせて、手前から奥へ"
                "一定の力で動かします。裏側も同じ回数だけ研ぎます。最後に新聞紙で刃先を軽くなでると、細かい"
                "返りが取れます。\n\n"
                "## しまい方\n\n"
                "引き出しにそのまま入れると、刃が当たって傷みます。鞘に入れるか、磁石の板に付けてください。湿気の"
                "多い流し台の下は避けます。長く使わないときは、油を塗って新聞紙で包んでください。\n\n"
                "## 処分するとき\n\n"
                "厚紙で刃を包み、テープで留めて「刃物」と書いてから、お住まいの地域の決まりに従って出してください。"
                "新しい包丁をご購入の方には、古いものを無料で引き取り、供養してから再利用に回します。",
            ),
        ],
        "consultas": [
            ("いつ届きますか", "haiso"),
            ("思っていたのと違ったので返したい", "henpin"),
            ("名前を彫ってもらえますか", "naire"),
            ("切れなくなったので直してほしい", "togi"),
            ("結婚祝いに贈りたい", "gift"),
            ("コンビニで払えますか", "shiharai"),
            ("貯まったポイントはいつまで使えますか", "point"),
            ("アメリカに送れますか", "kaigai"),
        ],
        "hondas": [
            ("食洗機に入れても大丈夫ですか", "teire"),
            ("茶色い点々が出てきました", "teire"),
            ("古い包丁の捨て方を教えて", "teire"),
            ("冷凍のお肉を切ってもいいですか", "teire"),
            ("自分で研ぐにはどうすればいいですか", "teire"),
            ("どんなまな板がいいですか", "teire"),
            ("引き出しに入れておいてもいいですか", "teire"),
            ("新品は洗ってから使うべきですか", "teire"),
        ],
        "otro_idioma": [
            ("do you ship to spain", "kaigai"),
            ("can you engrave my initials", "naire"),
        ],
    },
    # ------------------------------------------------------------------ 7
    {
        "id": "gangui",
        "idioma": "ko",
        "articulos": [
            (
                "sincheong",
                "수강 신청 방법",
                "원하는 강의 페이지에서 「수강하기」를 누르고 결제하면 바로 시작할 수 있습니다. 결제한 강의는 "
                "「내 강의실」에 나타나며 1년 동안 몇 번이든 볼 수 있습니다. 첫 두 강은 회원 가입만 하면 "
                "무료로 볼 수 있습니다.",
            ),
            (
                "hwanbul",
                "환불 규정",
                "결제 후 7일 이내이고 두 강 이하로 시청했다면 전액을 돌려드립니다. 그 이후에는 남은 기간에 따라 "
                "일부를 돌려드립니다. 「결제 내역」에서 신청하면 영업일 기준 3일에서 5일 안에 처리됩니다.",
            ),
            (
                "suryo",
                "수료증 발급",
                "강의를 90 % 이상 듣고 마지막 과제를 제출하면 수료증을 받을 수 있습니다. 「내 강의실」에서 PDF로 "
                "내려받으세요. 영문으로도 발급되며, 일련번호로 진위를 확인할 수 있습니다.",
            ),
            (
                "gigi",
                "기기 등록과 동시 접속",
                "한 계정에 기기를 세 대까지 등록할 수 있습니다. 다만 동시에 재생할 수 있는 것은 한 대입니다. "
                "새 휴대폰으로 바꿨다면 「계정 설정」에서 예전 기기를 지우세요. 기기 변경은 한 달에 두 번까지 "
                "가능합니다.",
            ),
            (
                "kupon",
                "쿠폰과 할인",
                "결제 화면의 「쿠폰 입력」 칸에 번호를 넣고 「적용」을 누르세요. 한 번에 하나만 쓸 수 있고, 이미 "
                "할인 중인 강의에는 적용되지 않습니다. 학생은 재학 증명서를 올리면 20 % 할인을 받습니다.",
            ),
            (
                "danche",
                "기업과 단체 수강",
                "다섯 명 이상이면 단체 가격으로 신청할 수 있습니다. 담당자는 관리 화면에서 직원별 진도를 보고 "
                "보고서를 내려받을 수 있습니다. 세금 계산서를 발행하며, 견적은 하루 안에 보내 드립니다.",
            ),
            (
                "login",
                "비밀번호 재설정",
                "로그인 화면에서 「비밀번호 찾기」를 누르고 가입한 이메일을 입력하세요. 5분 안에 링크가 도착합니다. "
                "오지 않으면 스팸함을 확인하세요. 다섯 번 틀리면 계정이 30분 동안 잠깁니다. 소셜 계정으로 "
                "가입했다면 비밀번호가 따로 없습니다.",
            ),
            (
                "jilmun",
                "강사에게 질문하기",
                "강의 화면 오른쪽의 「질문」 탭에 글을 남기면 강사나 조교가 이틀 안에 답합니다. 영상의 시간이 함께 "
                "기록되어 어느 부분인지 바로 알 수 있습니다. 다른 수강생의 질문도 검색해 보세요.",
            ),
            (
                "jaesaeng",
                "동영상 시청 안내와 문제 해결",
                "강의를 편하게 듣는 방법과, 잘 나오지 않을 때 확인할 점을 모았습니다.\n\n"
                "## 권장 환경\n\n"
                "크롬, 엣지, 사파리의 최신 버전을 권장합니다. 인터넷 속도는 초당 5메가비트 이상이면 충분합니다. "
                "회사나 학교의 네트워크는 동영상을 막아 두는 경우가 있으니, 같은 증상이 휴대폰 데이터에서도 "
                "나타나는지 비교해 보세요. 오래된 태블릿은 앱이 설치되지 않을 수 있습니다. 앱은 최근 5년 안에 "
                "나온 운영 체제를 지원합니다.\n\n"
                "## 이어 보기와 진도\n\n"
                "마지막으로 본 위치가 저장되어 다른 기기에서도 이어서 볼 수 있습니다. 진도는 실제로 재생한 "
                "시간으로 계산하므로, 막대를 끌어서 넘긴 부분은 포함되지 않습니다. 진도가 늦게 바뀌면 화면을 "
                "새로 고치세요. 한 강을 끝까지 보면 자동으로 다음 강이 시작되며, 이 기능은 설정에서 끌 수 "
                "있습니다.\n\n"
                "## 필기와 자료\n\n"
                "영상 아래 「노트」에 적은 내용은 시간과 함께 저장됩니다. 강의 자료는 「자료실」에서 받을 수 있고, "
                "수강 기간이 끝나도 계속 볼 수 있습니다. 자료를 다른 사람에게 나누어 주는 것은 허용되지 "
                "않습니다.\n\n"
                "## 재생 속도\n\n"
                "톱니바퀴를 누르면 0.5배에서 2배까지 바꿀 수 있습니다. 선택한 값은 다음 강의에도 그대로 "
                "유지됩니다. 키보드에서는 꺾쇠 키로 조절합니다.\n\n"
                "## 자막\n\n"
                "자막 단추를 누르면 한국어와 영어를 고를 수 있습니다. 글자 크기, 색, 배경은 「자막 설정」에서 "
                "바꿉니다. 자동으로 만든 자막에는 틀린 부분이 있을 수 있으니, 발견하면 신고해 주세요.\n\n"
                "## 오프라인 저장\n\n"
                "휴대폰 앱에서 강의 옆의 화살표를 누르면 저장되어 인터넷 없이도 볼 수 있습니다. 저장한 영상은 "
                "30일 뒤에 지워지며, 컴퓨터에서는 저장할 수 없습니다. 용량이 부족하면 화질을 낮추세요.\n\n"
                "## 화면이 검게 나올 때\n\n"
                "소리는 나는데 영상이 보이지 않으면 대부분 그래픽 문제입니다. 브라우저 설정에서 하드웨어 가속을 끄고 "
                "다시 시작하세요. 화면 녹화 프로그램이나 외부 모니터가 연결되어 있어도 보안 때문에 검게 나옵니다. "
                "그 프로그램을 닫고 다시 재생하세요.\n\n"
                "## 자꾸 멈출 때\n\n"
                "화질을 한 단계 낮추고 다른 탭을 닫으세요. 무선이라면 공유기 가까이로 옮기세요. 그래도 멈추면 오류 "
                "번호와 사용 중인 기기를 적어 고객 센터로 보내 주세요.",
            ),
        ],
        "consultas": [
            ("강의는 어떻게 사요", "sincheong"),
            ("돈 돌려받을 수 있나요", "hwanbul"),
            ("다 들었다는 증명서가 필요해요", "suryo"),
            ("핸드폰이랑 태블릿 둘 다에서 볼 수 있나요", "gigi"),
            ("할인 코드는 어디에 넣어요", "kupon"),
            ("우리 회사 직원들이 같이 듣고 싶어요", "danche"),
            ("로그인이 안 돼요", "login"),
            ("모르는 게 있는데 선생님께 물어볼 수 있나요", "jilmun"),
        ],
        "hondas": [
            ("소리만 들리고 화면이 안 보여요", "jaesaeng"),
            ("자막 글씨가 너무 작아요", "jaesaeng"),
            ("비행기에서 보려고 미리 받아 두고 싶어요", "jaesaeng"),
            ("더 빠르게 재생하고 싶어요", "jaesaeng"),
            ("영상이 계속 끊겨요", "jaesaeng"),
            ("어디까지 들었는지 기억이 안 나요", "jaesaeng"),
            ("강의 자료는 어디서 받아요", "jaesaeng"),
            ("회사 인터넷에서는 영상이 안 나와요", "jaesaeng"),
        ],
        "otro_idioma": [
            ("i want a refund", "hwanbul"),
            ("olvidé mi contraseña", "login"),
        ],
    },
    # ------------------------------------------------------------------ 8
    {
        "id": "alquileres",
        "idioma": "es",
        "articulos": [
            (
                "pagar",
                "Pagar el alquiler",
                "El alquiler vence el día 10 de cada mes. Se paga por transferencia, débito "
                "automático o en redes de cobranza con el código de tu contrato. Desde el día "
                "11 se suma un recargo diario. Si sabés que vas a demorarte, escribinos antes "
                "y armamos un plan.",
            ),
            (
                "reparaciones",
                "Pedir una reparación",
                "Cargá el problema en tu cuenta con una foto. Lo que se gasta por el uso, como "
                "lamparitas o cueritos, corre por cuenta de quien alquila; las instalaciones "
                "de agua, gas y electricidad, por cuenta de la propiedad. Las urgencias, como "
                "un caño roto, se atienden el mismo día.",
            ),
            (
                "rescindir",
                "Terminar el contrato antes de tiempo",
                "Podés dejar la vivienda después de los primeros seis meses, avisando por "
                "escrito con 60 días. Se paga una multa de un mes, que baja a medio mes "
                "pasado el año. Coordinamos una visita para revisar el estado y cerrar las "
                "cuentas.",
            ),
            (
                "deposito",
                "Devolución del depósito",
                "Al entregar las llaves se compara la vivienda con el inventario del comienzo. "
                "Si no hay daños ni deudas, el depósito se devuelve en 30 días, actualizado. "
                "Si se descuenta algo, te mandamos el detalle con los comprobantes.",
            ),
            (
                "visitas",
                "Visitar una propiedad",
                "Elegí el inmueble y reservá un horario en la agenda, de lunes a sábado. Las "
                "visitas duran 20 minutos y va una persona del equipo. También ofrecemos un "
                "recorrido por videollamada para quien está en otra ciudad.",
            ),
            (
                "gastos",
                "Gastos comunes",
                "Los gastos comunes cubren la limpieza, el ascensor, la portería y el seguro del "
                "edificio. Se liquidan junto con el alquiler y el detalle se ve en tu cuenta. "
                "Los arreglos grandes del edificio los paga la propiedad.",
            ),
            (
                "mascotas",
                "Mascotas en la vivienda",
                "Depende del reglamento de cada edificio; en la ficha del inmueble figura si se "
                "admiten. Cuando se permite, se firma un anexo y se pide un depósito "
                "adicional por posibles daños.",
            ),
            (
                "renovar",
                "Renovar el contrato",
                "Tres meses antes del vencimiento te escribimos con las condiciones nuevas. Si "
                "aceptás, firmás en línea y no hace falta presentar otra vez los papeles de la "
                "garantía. Si no contestás, se entiende que vas a desocupar en la fecha "
                "acordada.",
            ),
            (
                "guia",
                "Guía para vivir en tu alquiler",
                "Un repaso de lo que conviene saber desde el día de la mudanza hasta el de la "
                "salida.\n\n"
                "## El día de la mudanza\n\n"
                "Avisá a la administración del edificio con 48 horas para reservar el ascensor "
                "de carga. Las mudanzas se hacen de lunes a sábado entre las 8 y las 18. "
                "Revisá con nosotros el inventario: anotá cada marca en las paredes, cada "
                "mancha y cada canilla que gotee, y sacá fotos. Lo que no quede escrito se "
                "supone que estaba en buen estado, así que tomate el tiempo que haga falta. "
                "Tenés siete días para agregar observaciones.\n\n"
                "## Servicios a tu nombre\n\n"
                "La electricidad, el agua y el gas se pasan a tu nombre durante el primer mes. "
                "Necesitás el contrato firmado, un documento y la última factura, que te damos "
                "al entrar. Internet lo contratás con la empresa que quieras; preguntá en "
                "portería qué compañías ya tienen cableado. Guardá los números de cliente: te "
                "los vamos a pedir el día de la salida.\n\n"
                "## Llaves y accesos\n\n"
                "Recibís dos juegos. Si los extraviás, avisanos enseguida: un cerrajero de "
                "confianza va dentro de las tres horas y el cambio de cerradura corre por tu "
                "cuenta. Por seguridad, no hagas copias sin registrarlas en portería. Los "
                "controles del garaje se reponen aparte.\n\n"
                "## Cambios en la vivienda\n\n"
                "Podés colgar cuadros y estantes livianos. Para pintar de otro color, agujerear "
                "azulejos o cambiar artefactos necesitás una autorización por escrito; se pide "
                "desde tu cuenta y contestamos en cinco días. Al irte, las paredes tienen que "
                "quedar en el tono original, salvo que hayamos acordado otra cosa.\n\n"
                "## Humedad y ventilación\n\n"
                "Abrí las ventanas diez minutos por día, también en invierno, y no seques ropa "
                "en los dormitorios. Si aparece una mancha negra, limpiala con vinagre. Si "
                "vuelve a los pocos días o la pared está mojada, puede ser una filtración y "
                "tenemos que verla.\n\n"
                "## Convivencia\n\n"
                "Entre las 22 y las 8 se respeta el descanso. Si otro departamento molesta con "
                "música o gritos, hablá primero con quien vive ahí; si sigue, dejá constancia "
                "en portería y la administración envía un aviso. A la tercera vez puede haber "
                "multa.\n\n"
                "## Prestar o subalquilar\n\n"
                "La vivienda es para quienes figuran en el contrato. No está permitido "
                "subalquilar habitaciones ni publicarla en sitios de estadías cortas para "
                "turistas. Si alguien más se va a vivir con vos, pedinos que lo sumemos.\n\n"
                "## Seguro\n\n"
                "Recomendamos un seguro de contenido, que cubre tus muebles si hay robo, "
                "incendio o inundación. El del edificio no los incluye.",
            ),
        ],
        "consultas": [
            ("que pasa si me atraso con el pago", "pagar"),
            ("se rompio el calefon quien lo arregla", "reparaciones"),
            ("me quiero ir antes de que termine el contrato", "rescindir"),
            ("cuando me devuelven la garantia", "deposito"),
            ("quiero ver el apartamento el sabado", "visitas"),
            ("que incluyen las expensas", "gastos"),
            ("puedo tener un gato", "mascotas"),
            ("se vence mi contrato y quiero quedarme", "renovar"),
        ],
        "hondas": [
            ("puedo pintar las paredes de otro color", "guia"),
            ("perdi las llaves de casa", "guia"),
            ("el vecino hace ruido de madrugada", "guia"),
            ("puedo poner una pieza en airbnb", "guia"),
            ("a que hora puedo llevar los muebles", "guia"),
            ("poner la luz a mi nombre", "guia"),
            ("salio una mancha negra en el techo", "guia"),
            ("me robaron, quien me cubre las cosas", "guia"),
        ],
        "otro_idioma": [
            ("are pets allowed", "mascotas"),
            ("quando recebo o depósito de volta", "deposito"),
        ],
    },
]

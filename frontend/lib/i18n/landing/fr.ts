import type { LandingText } from "./es";

export const fr: LandingText = {
  meta: {
    title:
      "AloStudio · Service client, réseaux sociaux, CRM et IA dans un seul espace",
    description:
      "Réunissez WhatsApp, Instagram, Messenger, e-mail et chat web dans une seule boîte de réception, programmez vos publications, gérez votre CRM et ajoutez une IA nourrie par votre base de connaissances.",
    ogTitle: "AloStudio · Service client, réseaux sociaux, CRM et IA",
    ogDescription:
      "Boîte de réception unifiée avec WhatsApp Cloud API en coexistence, IA de chat et vocale, CRM avec agenda et recouvrements, publication sur les réseaux, sondages, formulaires et connecteur MCP.",
    twitterDescription:
      "Un seul espace pour servir vos clients, publier sur vos réseaux et faire travailler l'IA sur les informations de votre entreprise.",
  },
  chrome: {
    nav: {
      features: "Fonctions",
      how: "Comment ça marche",
      pricing: "Tarifs",
      about: "À propos",
      faq: "Questions",
    },
    navLabel: "Navigation principale",
    openMenu: "Ouvrir le menu",
    closeMenu: "Fermer le menu",
    home: "AloStudio — Accueil",
    login: "Se connecter",
    signup: "Créer un compte",
    about:
      "Service client, réseaux sociaux, CRM et intelligence artificielle dans un seul espace pour les équipes et les entreprises. Chaque entreprise connecte uniquement ses propres comptes.",
    operator: "Responsable :",
    product: "Produit",
    plansAndPricing: "Offres et tarifs",
    legal: "Mentions légales et données",
    legalLabel: "Liens légaux",
    privacy: "Politique de confidentialité",
    terms: "Conditions d'utilisation",
    deletion: "Suppression des données",
    legalNote: "Les pages légales sont en espagnol.",
  },
  hero: {
    text: "AloStudio réunit WhatsApp, Instagram, Messenger, e-mail et chat web dans la même boîte de réception, programme vos publications et ajoute une IA qui répond aux chats et aux appels avec les vrais documents de votre entreprise.",
    pricing: "Voir les tarifs",
    note: "30 jours d'essai gratuit sur Basic et Pro · 5 utilisateurs inclus dans toutes les offres",
    devices:
      "AloStudio sur un ordinateur portable et un téléphone : la boîte de réception, l'accueil et le CRM",
  },
  highlights: [
    { label: "5 utilisateurs inclus", detail: "Avec Basic, Pro et Max" },
    { label: "WhatsApp Cloud API", detail: "Coexistence par QR et appels" },
    { label: "Base de connaissances", detail: "Docs, OCR, audio et vidéo" },
    { label: "Connecteur MCP et OAuth", detail: "Claude, ChatGPT, Codex et plus" },
  ],
  features: {
    title: "De vrais outils pour travailler au quotidien",
    text: "Chaque module partage les contacts, l'historique et les autorisations, pour que votre équipe arrête de jongler entre cinq onglets.",
    modules: "Modules",
    blocks: {
      bandeja: {
        name: "Boîte de réception unifiée",
        short: "Boîte de réception",
        title: "Tous vos messages au même endroit, sans perdre le rythme",
        summary:
          "WhatsApp Cloud API (y compris en coexistence par QR pour continuer à utiliser l'app WhatsApp Business sur le téléphone), Instagram, Facebook Messenger, e-mail, chat web, Telegram, SMS et API arrivent dans une seule boîte de réception pour toute l'équipe.",
        bullets: [
          "Équipes, répartition automatique, étiquettes, priorités, notes privées, réponses rapides et notes de clôture.",
          "Messages programmés dans chaque chat et modèles WhatsApp avec image, vidéo ou document.",
          "Messages spéciaux d'Instagram : réponses rapides, boutons, cartes, réactions et réponses aux stories.",
          "Recherche dans l'historique par mots et par sens, y compris les notes vocales transcrites et le texte des images (OCR).",
        ],
      },
      ia: {
        name: "Intelligence artificielle et Base de connaissances",
        short: "IA et connaissances",
        title:
          "Une IA qui répond aux chats et aux appels avec la documentation de votre entreprise",
        summary:
          "Activez des bots d'IA en mode observation (ils proposent la réponse et votre équipe l'approuve) ou en direct pour répondre, prendre des rendez-vous, remplir le CRM et passer la main à une personne avec un résumé.",
        bullets: [
          "Appels WhatsApp depuis le navigateur (recevoir, et appeler avec autorisation), enregistrement en option, résumé et agent vocal IA.",
          "Base de connaissances par compte : importez PDF, Word, PowerPoint, Excel, CSV, HTML, images (OCR), audios et vidéos, avec des autorisations par client et par équipe et un journal de chaque consultation.",
          "Bouton d'aide IA à la rédaction (corrige, change le ton, raccourcit, traduit ou résume la conversation) et Agent IA dans le panneau pour rédiger et programmer des publications.",
          "Un vrai contrôle des dépenses : chaque offre inclut un plafond mensuel d'IA et vous pouvez ajouter des crédits prépayés qui n'expirent pas.",
        ],
      },
      crm: {
        name: "CRM, agenda et recouvrements",
        short: "CRM et recouvrements",
        title: "Suivez chaque client, de la première question au paiement",
        summary:
          "Votre équipe travaille sur la même fiche contact sans changer d'outil : historique des chats, étapes, opportunités, devis, rendez-vous et échéances en attente.",
        bullets: [
          "Contacts avec étapes configurables, segments enregistrés, entreprises (raison sociale et numéro fiscal) et catalogue de produits synchronisable avec Meta.",
          "Agenda de rendez-vous avec synchronisation Google Calendar par utilisateur, plus des tâches avec échéance et rappels.",
          "Opportunités par étape, devis à imprimer ou à envoyer en PDF dans le chat et suivi des recouvrements avec relevé de compte.",
          "Conversions API de Meta pour signaler quelles conversations issues de publicités ont abouti à un prospect ou à une vente.",
        ],
      },
      redes: {
        name: "Publication et statistiques des réseaux",
        short: "Réseaux sociaux",
        title: "Programmez du contenu et mesurez les résultats sur tous vos comptes",
        summary:
          "Connectez uniquement les comptes de votre propre entreprise sur Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn, X, Telegram, Discord et Slack.",
        bullets: [
          "Calendrier de publication unifié avec une médiathèque partagée par tout le compte.",
          "Modération et réponse aux commentaires, plus des réponses automatiques configurables sur les publications Instagram.",
          "Statistiques de portée et d'interaction et prédictions par machine learning (offres Pro et Max) sur la demande et le meilleur horaire.",
        ],
      },
      campanas: {
        name: "Campagnes, sondages et formulaires WhatsApp",
        short: "Campagnes et sondages",
        title: "Communiquez à grande échelle et mesurez chaque réponse sans quitter WhatsApp",
        summary:
          "Envoyez des campagnes par étiquette ou par boîte de réception avec des modèles approuvés par Meta, en respectant la qualité du numéro, le rythme quotidien et les désinscriptions automatiques quand un contact écrit BAJA.",
        bullets: [
          "Sondages avec boutons ou listes interactives (de 2 à 10 options) depuis le chat ou dans les campagnes.",
          "Formulaires natifs de WhatsApp (Flows) d'une ou plusieurs pages, avec 8 types de questions et un aperçu.",
          "Onglet Statistiques avec entonnoir par contact, temps de réponse, croisement de deux questions, export CSV/Excel et analyse avec l'agent.",
        ],
      },
      conector: {
        name: "Rapports, dépenses et « Amenez votre agent »",
        short: "Connecteur et rapports",
        title:
          "Connectez votre propre assistant par MCP et emportez vos données quand vous voulez",
        summary:
          "Utilisez AloStudio depuis le panneau ou connectez Claude, ChatGPT, Gemini (avec Antigravity), Grok, Codex ou Copilot avec votre utilisateur et vos autorisations via MCP et OAuth 2.0, ainsi que des jetons pour les automatisations.",
        bullets: [
          "Rapports de service, de délais, de motifs de clôture et d'étapes, téléchargeables en CSV et Excel (XLSX).",
          "Écran Dépenses pour WhatsApp et l'IA, avec plafonds mensuels configurables et alertes à 80 % et 100 %.",
          "Export complet de votre compte dans un ZIP avec tableurs et pièces jointes, disponible même si vous mettez votre offre en pause.",
        ],
      },
    },
  },
  relay: {
    managers: "Comment piloter AloStudio",
    web: "Web",
    caption:
      "Utilisez-le depuis le web ou amenez votre agent, qui travaille avec votre utilisateur et vos autorisations.",
  },
  carousel: {
    label: "Réseaux pris en charge par AloStudio",
    role: "carrousel",
    cardRole: "carte",
    position: "{title}, {n} sur {count}",
    email: "E-mail",
    uses: {
      whatsapp: "Chats, appels, modèles et campagnes",
      instagram: "Messages, commentaires et publications",
      messenger: "Les messages de votre page dans la boîte",
      facebook: "Publications et statistiques de votre page",
      gmail: "E-mails dans la boîte, avec modèles",
      telegram: "Chats avec votre bot et posts sur vos canaux",
      threads: "Publications programmées et statistiques",
      tiktok: "Vidéos programmées",
      x: "Posts programmés",
      youtube: "Vidéos programmées",
      linkedin: "Publications programmées",
      discord: "Messages programmés dans vos salons",
      slack: "Messages programmés dans vos canaux",
    },
  },
  voice: {
    eyebrow: "Agent vocal IA",
    title: "Un assistant qui répond aux appels de votre entreprise",
    text: "Quand un client vous appelle sur WhatsApp, l'agent vocal décroche, parle avec naturel et répond avec les vraies informations de votre entreprise. Dès le bonjour, il se présente comme une IA.",
    items: [
      {
        title: "Répond à vos appels WhatsApp",
        text: "Toujours, seulement hors horaires ou quand personne de l'équipe ne décroche en 20 secondes. Vous le choisissez pour chaque boîte.",
      },
      {
        title: "Connaît votre entreprise",
        text: "Il répond avec ce que vous avez saisi dans « À propos de l'entreprise », le Centre d'aide, vos produits et les documents de votre base de connaissances.",
      },
      {
        title: "Agit pendant qu'il parle",
        text: "Il prend des rendez-vous sur des créneaux vraiment libres, enregistre nom et e-mail, crée des opportunités et fait avancer les étapes du CRM. Chaque action est notée dans la conversation.",
      },
      {
        title: "Passe l'appel à votre équipe",
        text: "Si le client demande à parler à une personne, il le prévient et laisse la conversation signalée avec une note pour que quelqu'un le recontacte.",
      },
    ],
    live: "Appel WhatsApp · l'IA est en ligne",
    tryIt: "Essayer notre assistant",
    tryItHint: "Posez-lui vos questions sur AloStudio. Il répond à l'écrit et, une fois votre e-mail vérifié, aussi de vive voix.",
  },
  how: {
    title: "Lancez votre activité en quatre étapes",
    steps: [
      {
        title: "Créez votre compte",
        text: "Inscrivez-vous en une minute, confirmez votre e-mail et ajoutez jusqu'à 5 personnes de votre équipe sans frais supplémentaires, quelle que soit l'offre.",
      },
      {
        title: "Connectez vos canaux",
        text: "Reliez WhatsApp Cloud API (avec un nouveau numéro ou en scannant le QR de coexistence), Instagram, Facebook, l'e-mail et vos réseaux.",
      },
      {
        title: "Ajoutez vos informations",
        text: "Importez vos documents, tarifs, audios ou manuels dans la Base de connaissances et décidez si l'IA suggère des réponses ou répond en direct.",
      },
      {
        title: "Répondez, vendez, mesurez",
        text: "Suivez opportunités, rendez-vous, paiements, campagnes et rapports depuis le panneau ou en connectant votre assistant externe par MCP.",
      },
    ],
  },
  pricing: {
    title: "Des tarifs clairs, avec 5 utilisateurs inclus",
    text: "Commencez par 30 jours d'essai sur Basic ou Pro, ou choisissez Max si vous avez besoin des appels WhatsApp et de l'IA vocale.",
    compare: "Comparer les offres en détail",
    fallbackTitle: "Consultez toutes les offres et leurs limites",
    fallbackText:
      "Découvrez ce qu'incluent Basic, Pro et Max, les utilisateurs supplémentaires et les crédits d'IA prépayés.",
    fallbackLink: "Aller aux tarifs",
  },
  data: {
    label: "YouTube, Google et vos données",
    youtube:
      "Avec l'autorisation du propriétaire de la chaîne, AloStudio met en ligne les vidéos que l'entreprise programme dans son calendrier, lit les commentaires de ces vidéos, y répond et affiche les statistiques de la chaîne. Il n'agit jamais sans une action explicite de l'entreprise.",
    youtubeAssistants:
      "Les assistants externes (Claude, ChatGPT et autres) ne publient pas sur YouTube et ne reçoivent aucune donnée de la chaîne : ce qu'ils préparent reste un brouillon, et une personne approuve chaque vidéo dans AloStudio.",
    calendar:
      "Avec Google Calendar, chaque utilisateur peut synchroniser ses rendez-vous de l'Agenda et ses tâches datées depuis Paramètres → Mon profil.",
    title: "Vos données et le contrôle d'accès",
    use: "AloStudio utilise les données des comptes connectés (Meta, Google, YouTube et autres canaux) uniquement pour fournir le service à l'entreprise qui les a connectés : il ne les vend pas, ne les utilise pas pour la publicité et n'entraîne pas de modèles avec.",
    control:
      "Vous pouvez révoquer des intégrations, demander la suppression ou exporter tout votre compte en ZIP à tout moment. Consultez le détail dans la {privacy}, les {terms} et le guide de {deletion}.",
    privacy: "politique de confidentialité",
    terms: "conditions d'utilisation",
    deletion: "suppression des données",
    items: [
      {
        title: "Sondages et Flows WhatsApp",
        text: "Entonnoir, temps de réponse et croisement de questions exportables.",
      },
      {
        title: "Rapports et contrôle des dépenses",
        text: "Indicateurs par boîte et plafonds mensuels pour l'IA et WhatsApp.",
      },
      {
        title: "Vos données vous appartiennent",
        text: "Export ZIP avec tableurs et pièces jointes.",
      },
    ],
  },
  about: {
    title: "À propos de nous",
    text: "Les personnes derrière AloStudio. Attrapez une carte, lancez-la ou touchez-la pour la retourner.",
    card: "Carte de l'équipe {n}",
  },
  faq: {
    title: "Questions fréquentes avant de commencer",
    items: [
      {
        q: "Puis-je connecter mon WhatsApp Business actuel sans perdre l'app du téléphone ?",
        a: "Oui. AloStudio prend en charge WhatsApp Cloud API avec coexistence par QR : vous connectez votre numéro via l'inscription guidée de Meta, vos contacts et jusqu'à 6 mois d'historique sont importés, et vous pouvez répondre depuis AloStudio comme depuis le téléphone (selon les règles de Meta : sans groupes ni messages éphémères, et en ouvrant l'app mobile au moins tous les 14 jours).",
      },
      {
        q: "Comment fonctionnent les 30 jours d'essai et que se passe-t-il si j'annule ?",
        a: "Les offres Basic et Pro incluent 30 jours d'essai gratuit (un essai par compte) ; Max commence sans essai. Si vous annulez ou si un paiement de renouvellement échoue (avec 7 jours de grâce), vos conversations, contacts et fichiers ne sont pas supprimés et vous pouvez toujours télécharger un ZIP complet depuis Paramètres → Exporter les données.",
      },
      {
        q: "Combien d'utilisateurs chaque offre inclut-elle ?",
        a: "Basic, Pro et Max incluent chacune 5 utilisateurs (administrateurs et agents, invitations en attente comprises). Les bots, l'IA et les jetons d'API ou MCP n'occupent pas de place. Si votre équipe dépasse 5 utilisateurs, vous pouvez en ajouter au mois.",
      },
      {
        q: "Comment sont facturés l'IA et les messages WhatsApp ?",
        a: "Chaque offre comprend des crédits d'IA chaque mois (4 000 pour Basic, 12 000 pour Pro et 30 000 pour Max ; 2 000 pendant l'essai gratuit). S'il vous en faut plus, vous ajoutez des crédits d'IA à partir de USD 5, sans expiration. Vous payez les messages WhatsApp directement à Meta, avec votre propre moyen de paiement : AloStudio ne les paie jamais, ne vous les facture jamais et affiche la dépense estimée dans l'écran Dépenses. Meta facture les modèles distribués ; les réponses ordinaires sont gratuites jusqu'à 1 000 par mois et par numéro, puis elles sont facturées aussi.",
      },
      {
        q: "Puis-je connecter Claude, ChatGPT ou un autre assistant à mon compte ?",
        a: "Oui. Avec le connecteur « Amenez votre agent » (serveur MCP et OAuth 2.0), vous approuvez l'accès avec votre utilisateur depuis Paramètres → Apps OAuth, ou vous générez des jetons de serveur dans Paramètres → API et MCP pour l'intégrer à des outils comme n8n.",
      },
      {
        q: "Que fait AloStudio des données de mes comptes et de mes clients ?",
        a: "Les données servent uniquement à faire fonctionner le panneau du compte qui les a connectées. AloStudio ne vend pas de données, ne les utilise pas pour la publicité et n'entraîne pas de modèles d'intelligence artificielle avec vos informations ni avec celles de vos clients.",
      },
    ],
  },
  closing: {
    title: "Réunissez votre service client et vos réseaux dans un seul espace",
    text: "Créez votre compte, invitez votre équipe et connectez vos canaux en quelques minutes.",
    plans: "Voir les offres et tarifs",
  },
  plans: {
    metaChannels:
      "Meta (WhatsApp, Instagram, Facebook et Threads) + e-mail, chat web et API",
    allChannels:
      "Tous les canaux et réseaux (Meta, e-mail, chat web, API, Telegram, SMS, YouTube, TikTok, LinkedIn, X, Discord et Slack)",
    users: "{count} utilisateurs inclus (administrateurs et agents)",
    aiCap: "{count} crédits d'IA par mois + recharge sans expiration",
    knowledge:
      "Base de connaissances : {documents} documents · {storage} · {minutes} min/mois d'audio et de vidéo",
    forecasts:
      "Prédictions par ML (demande, dépenses et performance des publications)",
    calls:
      "Appels WhatsApp depuis le navigateur, enregistrement, résumé et IA vocale",
    writingAssist: "Aide de l'IA à la rédaction (corriger, traduire et résumer)",
    callsAndForecasts: "Appels WhatsApp et IA vocale + prédictions par ML",
    hasForecasts: "Inclut les prédictions par ML",
    extraUser: "{amount}/mois par utilisateur supplémentaire",
    popular: "Le plus choisi",
    perMonth: "/ mois",
    trial: "{days} jours d'essai gratuit avec {count} crédits d'IA",
    noTrial: "Sans essai gratuit",
    choose: "Choisir {plan}",
  },
  pricingPage: {
    meta: {
      title: "Tarifs et offres · AloStudio",
      description:
        "Offres Basic, Pro et Max d'AloStudio avec 5 utilisateurs inclus, plafond mensuel d'IA, crédits prépayés sans expiration et limites claires de la Base de connaissances.",
      ogDescription:
        "Choisissez entre Basic (USD 30/mois), Pro (USD 60/mois) et Max (USD 120/mois), avec 5 utilisateurs inclus dans chaque offre.",
    },
    title: "Choisissez l'offre qui accompagne votre équipe",
    text: "Commencez par 30 jours d'essai gratuit sur Basic ou Pro, ou passez directement à Max si vous avez besoin des appels WhatsApp et de l'IA vocale. Changez d'offre ou annulez quand vous voulez depuis le portail de paiement.",
    note: "Offres mensuelles en USD · 5 utilisateurs inclus dans toutes",
    unavailableTitle:
      "Impossible de charger le détail des offres pour le moment",
    unavailableText:
      "Réessayez dans quelques secondes ou écrivez-nous à {email}.",
    backHome: "Retour à l'accueil",
    extra: {
      title: "Utilisateurs supplémentaires à l'unité",
      priceLabel: "Prix par utilisateur supplémentaire",
      unit: "/ utilisateur / mois",
      contact:
        "Besoin d'une installation dédiée ou de plus d'utilisateurs dès le premier jour ? Écrivez-nous à {email}.",
    },
    credits: {
      title: "Crédits d'IA prépayés",
      text: "Si vous dépassez un mois le plafond d'IA de votre offre, vous pouvez recharger le montant de votre choix à partir de {amount} depuis Paramètres → Facturation. Le solde n'expire pas et n'est utilisé qu'une fois les crédits de l'offre épuisés.",
      textExpires:
        "Si vous dépassez un mois le plafond d'IA de votre offre, vous pouvez recharger le montant de votre choix à partir de {amount} depuis Paramètres → Facturation. Le solde a une date d'expiration et n'est utilisé qu'une fois les crédits de l'offre épuisés.",
      load: "Recharge (USD, hors taxes)",
      credited: "Vous recevez",
      count: "{count} crédits",
      note: "À titre indicatif, une réponse de l'IA dans le chat consomme en général moins de 1 crédit et une minute d'appel avec l'IA, environ 100.",
    },
    table: {
      title: "Ce qu'inclut chaque offre, sans petits caractères",
      text: "Toutes les limites correspondent à la configuration réelle de chaque offre dans AloStudio.",
      concept: "Élément",
      price: "Prix mensuel",
      trial: "Essai gratuit",
      trialDays: "{days} jours, avec {count} crédits d'IA",
      noTrial: "Sans essai",
      users: "Utilisateurs inclus",
      usersCount: "{count} utilisateurs",
      extraUser: "Utilisateur supplémentaire (à l'unité)",
      inbox: "Canaux de la Boîte de réception unifiée",
      networks: "Publication sur les réseaux",
      calls: "Appels WhatsApp et IA vocale",
      forecasts: "Prédictions par ML (demande, dépenses et réseaux)",
      aiCap: "Plafond mensuel d'IA inclus",
      documents: "Base de connaissances · Documents",
      documentsCount: "Jusqu'à {count}",
      storage: "Base de connaissances · Stockage",
      media: "Base de connaissances · Audio et vidéo / mois",
      mediaCount: "{count} min / mois",
      rest: "CRM, campagnes, sondages, formulaires, MCP et export ZIP",
      included: "Inclus",
      notIncluded: "Non inclus",
    },
    commonTitle: "Inclus dans Basic, Pro et Max",
    faqTitle: "Questions sur les paiements et les offres",
    faqs: [
      {
        q: "Comment sont gérées les taxes et les factures ?",
        a: "Les paiements sont traités par Polar en tant que Merchant of Record. Les prix affichés sont en USD hors taxes ; au moment du paiement, Polar applique les taxes de votre pays et émet les justificatifs depuis le portail de facturation.",
      },
      {
        q: "Combien d'essais gratuits puis-je utiliser ?",
        a: "Les offres Basic et Pro proposent 30 jours d'essai gratuit (un essai par compte ; Max n'inclut pas d'essai). Vous pouvez annuler à tout moment depuis Paramètres → Facturation avant la fin de la période.",
      },
      {
        q: "Que se passe-t-il si un paiement de renouvellement échoue ?",
        a: "Si un renouvellement échoue, le compte garde son accès pendant 7 jours de grâce, le temps que Polar retente le paiement et que nous vous prévenions de mettre à jour votre carte. Passé ce délai, le compte est mis en pause, sans supprimer aucune donnée, jusqu'à régularisation.",
      },
      {
        q: "Le coût des messages WhatsApp est-il inclus ?",
        a: "Non. Vous payez les messages WhatsApp directement à Meta, avec votre propre moyen de paiement : AloStudio ne les paie jamais et ne vous les facture jamais. Meta facture les modèles distribués ; les réponses ordinaires sont gratuites jusqu'à 1 000 par mois et par numéro, puis elles sont facturées aussi. Le prix dépend du pays du destinataire et du type de message : consultez les {rates}. Le plafond de l'offre et les crédits prépayés servent uniquement à l'intelligence artificielle dans AloStudio.",
      },
    ],
    whatsappRates: "tarifs de Meta",
    ctaTitle: "Prêt à essayer AloStudio avec votre équipe ?",
    ctaText: "Créez votre compte et choisissez votre offre en entrant dans le panneau.",
  },
  catalog: [
    "E-mail",
    "Chat web",
    "Pour organiser vos canaux Meta, l'e-mail et le chat web",
    "Tous les réseaux, plus d'IA, des prédictions et plus de capacité",
    "L'offre complète, avec appels WhatsApp et IA vocale",
    "Chaque offre inclut 5 utilisateurs (administrateurs et agents ; les bots, l'IA et les jetons MCP n'occupent pas de place). Si votre équipe s'agrandit, vous pouvez ajouter des utilisateurs au mois.",
    "5 utilisateurs inclus (administrateurs et agents)",
    "Boîte de réception unifiée avec équipes, étiquettes, réponses rapides et notes privées",
    "WhatsApp Cloud API avec coexistence par QR, modèles, campagnes, sondages et formulaires",
    "CRM complet : contacts, entreprises, agenda avec Google Calendar, tâches, opportunités, devis et recouvrements",
    "IA pour le service par chat et un agent IA dans le panneau",
    "Base de connaissances (PDF, Office, images avec OCR, audio et vidéo) avec autorisations par client et équipe",
    "Connecteur « Amenez votre agent » par MCP et OAuth (Claude, ChatGPT, Codex, Copilot) et export des données en ZIP",
    "Rapports téléchargeables en CSV/Excel et contrôle des dépenses avec plafonds mensuels",
  ],
};

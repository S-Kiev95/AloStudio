import type { LandingText } from "./es";

export const de: LandingText = {
  meta: {
    title:
      "AloStudio · Kundenservice, Social Media, CRM und KI in einer Oberfläche",
    description:
      "Bündle WhatsApp, Instagram, Messenger, E-Mail und Webchat in einem Posteingang, plane Beiträge für deine Netzwerke, führe dein CRM und nutze KI, die deine Wissensdatenbank kennt.",
    ogTitle: "AloStudio · Kundenservice, Social Media, CRM und KI",
    ogDescription:
      "Gemeinsamer Posteingang mit WhatsApp Cloud API in Koexistenz, Chat- und Sprach-KI, CRM mit Terminen und Forderungen, Social-Media-Planung, Umfragen, Formularen und MCP-Konnektor.",
    twitterDescription:
      "Eine Oberfläche, um Kunden zu betreuen, in deinen Netzwerken zu posten und KI mit den Informationen deines Unternehmens arbeiten zu lassen.",
  },
  chrome: {
    nav: {
      features: "Funktionen",
      how: "So geht’s",
      pricing: "Preise",
      about: "Über uns",
      faq: "Fragen",
    },
    navLabel: "Hauptnavigation",
    openMenu: "Menü öffnen",
    closeMenu: "Menü schließen",
    home: "AloStudio — Startseite",
    login: "Anmelden",
    signup: "Konto erstellen",
    about:
      "Kundenservice, Social Media, CRM und künstliche Intelligenz in einer Oberfläche für Teams und Unternehmen. Jedes Unternehmen verbindet nur seine eigenen Konten.",
    operator: "Verantwortlich:",
    product: "Produkt",
    plansAndPricing: "Tarife und Preise",
    legal: "Rechtliches und Daten",
    legalLabel: "Rechtliche Links",
    privacy: "Datenschutzerklärung",
    terms: "Nutzungsbedingungen",
    deletion: "Datenlöschung",
    legalNote: "Die rechtlichen Seiten sind auf Spanisch.",
  },
  hero: {
    text: "AloStudio bündelt WhatsApp, Instagram, Messenger, E-Mail und Webchat in einem Posteingang, plant deine Beiträge und bringt eine KI mit, die Chats und Anrufe mit den echten Dokumenten deines Unternehmens beantwortet.",
    pricing: "Preise ansehen",
    note: "30 Tage kostenlos testen mit Basic und Pro · 5 Benutzer in allen Tarifen inklusive",
    devices:
      "AloStudio auf einem Laptop und einem Smartphone: der Posteingang, die Startseite und das CRM",
  },
  highlights: [
    { label: "5 Benutzer inklusive", detail: "In Basic, Pro und Max" },
    { label: "WhatsApp Cloud API", detail: "QR-Koexistenz und Anrufe" },
    { label: "Wissensdatenbank", detail: "Doks, OCR, Audio und Video" },
    { label: "MCP- und OAuth-Konnektor", detail: "Claude, ChatGPT, Codex u. a." },
  ],
  features: {
    title: "Echte Werkzeuge für den Arbeitsalltag",
    text: "Alle Module teilen sich Kontakte, Verlauf und Berechtigungen, damit dein Team nicht mehr zwischen fünf Tabs hin und her springt.",
    modules: "Module",
    blocks: {
      bandeja: {
        name: "Gemeinsamer Posteingang",
        short: "Posteingang",
        title: "Alle Nachrichten an einem Ort, ohne aus dem Takt zu kommen",
        summary:
          "WhatsApp Cloud API (auch mit QR-Koexistenz, damit du die WhatsApp-Business-App auf dem Handy weiter nutzen kannst), Instagram, Facebook Messenger, E-Mail, Webchat, Telegram, SMS und API landen in einem einzigen Posteingang für das ganze Team.",
        bullets: [
          "Teams, automatische Zuweisung, Labels, Prioritäten, private Notizen, Schnellantworten und Abschlussnotizen.",
          "Geplante Nachrichten in jedem Chat und WhatsApp-Vorlagen mit Bild, Video oder Dokument.",
          "Besondere Instagram-Nachrichten: Schnellantworten, Buttons, Karten, Reaktionen und Antworten auf Storys.",
          "Suche im Verlauf nach Wörtern und Bedeutung, einschließlich transkribierter Sprachnachrichten und Text in Bildern (OCR).",
        ],
      },
      ia: {
        name: "Künstliche Intelligenz und Wissensdatenbank",
        short: "KI und Wissen",
        title:
          "KI, die Chats und Anrufe mit den Unterlagen deines Unternehmens beantwortet",
        summary:
          "Aktiviere KI-Bots im Schattenmodus (sie schlagen die Antwort vor und dein Team gibt sie frei) oder live, um zu antworten, Termine zu buchen, Daten ins CRM einzutragen und mit einer Zusammenfassung an eine Person zu übergeben.",
        bullets: [
          "WhatsApp-Anrufe im Browser (annehmen und mit Erlaubnis anrufen), optionale Aufzeichnung, Zusammenfassung und KI-Sprachagent.",
          "Wissensdatenbank pro Konto: Lade PDF, Word, PowerPoint, Excel, CSV, HTML, Bilder (OCR), Audio und Video hoch, mit Berechtigungen pro Kunde und Team und einem Protokoll jeder Abfrage.",
          "KI-Hilfe beim Schreiben (korrigiert, ändert den Ton, kürzt, übersetzt oder fasst das Gespräch zusammen) und ein KI-Agent in der Oberfläche, der Beiträge verfasst und plant.",
          "Echte Kostenkontrolle: Jeder Tarif enthält ein monatliches KI-Limit, und du kannst Prepaid-Guthaben aufladen, das nicht verfällt.",
        ],
      },
      crm: {
        name: "CRM, Termine und Forderungen",
        short: "CRM und Forderungen",
        title: "Begleite jeden Kunden von der ersten Anfrage bis zur Zahlung",
        summary:
          "Dein Team arbeitet mit derselben Kontaktkarte, ohne das Werkzeug zu wechseln: Chatverlauf, Phasen, Verkaufschancen, Angebote, Termine und offene Raten.",
        bullets: [
          "Kontakte mit anpassbaren Phasen, gespeicherten Segmenten, Firmen (Firmenname und Steuernummer) und Produktkatalog, der sich mit Meta synchronisieren lässt.",
          "Terminkalender mit Google-Calendar-Synchronisierung pro Benutzer sowie Aufgaben mit Fälligkeit und Erinnerungen.",
          "Verkaufschancen nach Phase, Angebote zum Drucken oder als PDF im Chat und Verfolgung offener Forderungen mit Kontoauszug.",
          "Conversions API von Meta, um zu melden, welche Gespräche aus Anzeigen zu Interessenten oder Verkäufen geführt haben.",
        ],
      },
      redes: {
        name: "Veröffentlichung und Statistiken für soziale Netzwerke",
        short: "Soziale Netzwerke",
        title: "Plane Inhalte und miss die Ergebnisse auf allen deinen Konten",
        summary:
          "Verbinde nur die eigenen Konten deines Unternehmens auf Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn, X, Telegram, Discord und Slack.",
        bullets: [
          "Gemeinsamer Beitragskalender mit einer Mediathek für das ganze Konto.",
          "Kommentare moderieren und beantworten, dazu einstellbare automatische Antworten auf Instagram-Beiträge.",
          "Statistiken zu Reichweite und Interaktion sowie Machine-Learning-Prognosen (Tarife Pro und Max) zu Nachfrage und bester Uhrzeit.",
        ],
      },
      campanas: {
        name: "WhatsApp-Kampagnen, Umfragen und Formulare",
        short: "Kampagnen und Umfragen",
        title: "Erreiche viele Menschen und miss jede Antwort, ohne WhatsApp zu verlassen",
        summary:
          "Sende Massenkampagnen nach Label oder Posteingang mit von Meta genehmigten Vorlagen und berücksichtige dabei die Qualität der Nummer, das Tagestempo und automatische Abmeldungen, wenn ein Kontakt BAJA schreibt.",
        bullets: [
          "Umfragen mit interaktiven Buttons oder Listen (2 bis 10 Optionen) im Chat oder in Kampagnen.",
          "Native WhatsApp-Formulare (Flows) mit einer oder mehreren Seiten, 8 Fragetypen und Vorschau.",
          "Statistik-Tab mit Trichter pro Kontakt, Antwortzeiten, Kreuzauswertung zweier Fragen, CSV-/Excel-Export und Analyse mit dem Agenten.",
        ],
      },
      conector: {
        name: "Berichte, Kosten und „Bring deinen Agenten mit“",
        short: "Konnektor und Berichte",
        title:
          "Verbinde deinen eigenen Assistenten per MCP und nimm deine Daten jederzeit mit",
        summary:
          "Nutze AloStudio in der Oberfläche oder verbinde Claude, ChatGPT, Gemini (mit Antigravity), Grok, Codex oder Copilot mit deinem Benutzer und deinen Berechtigungen über MCP und OAuth 2.0, dazu Tokens für Automatisierungen.",
        bullets: [
          "Berichte zu Service, Zeiten, Abschlussgründen und Phasen zum Herunterladen als CSV und Excel (XLSX).",
          "Kostenübersicht für WhatsApp und KI mit einstellbaren Monatslimits und Warnungen bei 80 % und 100 %.",
          "Vollständiger Export deines Kontos als ZIP mit Tabellen und Anhängen, auch wenn du deinen Tarif pausierst.",
        ],
      },
    },
  },
  relay: {
    managers: "Womit du AloStudio steuerst",
    web: "Web",
    caption:
      "Nutze es im Web oder bring deinen Agenten mit, der mit deinem Benutzer und deinen Berechtigungen arbeitet.",
  },
  carousel: {
    label: "Netzwerke, mit denen AloStudio arbeitet",
    role: "Karussell",
    cardRole: "Karte",
    position: "{title}, {n} von {count}",
    email: "E-Mail",
    uses: {
      whatsapp: "Chats, Anrufe, Vorlagen und Kampagnen",
      instagram: "Nachrichten, Kommentare und Beiträge",
      messenger: "Nachrichten deiner Seite im Posteingang",
      facebook: "Beiträge und Statistiken deiner Seite",
      gmail: "E-Mails im Posteingang, mit Vorlagen",
      telegram: "Chats mit deinem Bot und Posts in Kanälen",
      threads: "Geplante Beiträge und Statistiken",
      tiktok: "Geplante Videos",
      x: "Geplante Posts",
      youtube: "Geplante Videos",
      linkedin: "Geplante Beiträge",
      discord: "Geplante Nachrichten in deinen Kanälen",
      slack: "Geplante Nachrichten in deinen Kanälen",
    },
  },
  voice: {
    eyebrow: "KI-Sprachagent",
    title: "Ein Assistent, der die Anrufe deines Unternehmens annimmt",
    text: "Wenn dich ein Kunde über WhatsApp anruft, nimmt der Sprachagent ab, spricht natürlich und hilft mit den echten Informationen deines Unternehmens. Schon bei der Begrüßung stellt er sich als KI vor.",
    items: [
      {
        title: "Nimmt deine WhatsApp-Anrufe an",
        text: "Immer, nur außerhalb der Geschäftszeiten oder wenn niemand im Team innerhalb von 20 Sekunden abnimmt. Das legst du für jeden Posteingang fest.",
      },
      {
        title: "Kennt dein Unternehmen",
        text: "Er antwortet mit dem, was du unter „Über das Unternehmen“ eingetragen hast, mit dem Hilfecenter, deinen Produkten und den Dokumenten deiner Wissensdatenbank.",
      },
      {
        title: "Erledigt Dinge im Gespräch",
        text: "Er bucht Termine zu wirklich freien Zeiten, speichert Name und E-Mail, legt Verkaufschancen an und ändert Phasen im CRM. Jede Aktion wird im Gespräch vermerkt.",
      },
      {
        title: "Übergibt an dein Team",
        text: "Möchte der Kunde mit einer Person sprechen, sagt er Bescheid und markiert das Gespräch mit einer Notiz, damit sich jemand meldet.",
      },
    ],
    live: "WhatsApp-Anruf · die KI ist dran",
    tryIt: "Unseren Assistenten testen",
    tryItHint: "Frag ihn alles über AloStudio. Er antwortet schriftlich und mit bestätigter E-Mail-Adresse auch per Sprache.",
  },
  how: {
    title: "In vier Schritten startklar",
    steps: [
      {
        title: "Konto erstellen",
        text: "Registriere dich in einer Minute, bestätige deine E-Mail und hole bis zu 5 Personen aus deinem Team dazu, ohne Aufpreis in jedem Tarif.",
      },
      {
        title: "Kanäle verbinden",
        text: "Verknüpfe WhatsApp Cloud API (mit neuer Nummer oder per Koexistenz-QR), Instagram, Facebook, E-Mail und deine Netzwerke.",
      },
      {
        title: "Informationen hochladen",
        text: "Lade Dokumente, Preise, Audios oder Handbücher in die Wissensdatenbank und lege fest, ob die KI Antworten vorschlägt oder live antwortet.",
      },
      {
        title: "Betreuen, verkaufen, messen",
        text: "Behalte Verkaufschancen, Termine, Zahlungen, Kampagnen und Berichte in der Oberfläche im Blick oder verbinde deinen externen Assistenten per MCP.",
      },
    ],
  },
  pricing: {
    title: "Klare Preise, 5 Benutzer inklusive",
    text: "Starte mit 30 Testtagen in Basic oder Pro, oder wähle Max, wenn du WhatsApp-Anrufe und Sprach-KI brauchst.",
    compare: "Tarife im Detail vergleichen",
    fallbackTitle: "Alle Tarife und Limits ansehen",
    fallbackText:
      "Sieh dir an, was Basic, Pro und Max enthalten, dazu zusätzliche Benutzer und Prepaid-KI-Guthaben.",
    fallbackLink: "Zu den Preisen",
  },
  data: {
    label: "YouTube, Google und deine Daten",
    youtube:
      "Mit Erlaubnis des Kanalinhabers lädt AloStudio die Videos hoch, die das Unternehmen in seinem Kalender plant, liest und beantwortet die Kommentare zu diesen Videos und zeigt die Statistiken des Kanals. Es handelt nie ohne eine ausdrückliche Aktion des Unternehmens.",
    youtubeAssistants:
      "Externe Assistenten (Claude, ChatGPT und andere) veröffentlichen nicht auf YouTube und erhalten keine Daten des Kanals: Was sie vorbereiten, bleibt ein Entwurf, und eine Person gibt jedes Video in AloStudio frei.",
    calendar:
      "Mit Google Calendar kann jeder Benutzer seine Termine und datierten Aufgaben unter Einstellungen → Mein Profil synchronisieren.",
    title: "Deine Daten und Zugriffskontrolle",
    use: "AloStudio nutzt die Daten der verbundenen Konten (Meta, Google, YouTube und andere Kanäle) nur, um den Dienst für das Unternehmen zu erbringen, das sie verbunden hat: Es verkauft sie nicht, nutzt sie nicht für Werbung und trainiert keine Modelle damit.",
    control:
      "Du kannst jederzeit Integrationen widerrufen, die Löschung beantragen oder dein gesamtes Konto als ZIP exportieren. Einzelheiten findest du hier: {privacy}, {terms} und Anleitung zur {deletion}.",
    privacy: "Datenschutzerklärung",
    terms: "Nutzungsbedingungen",
    deletion: "Datenlöschung",
    items: [
      {
        title: "WhatsApp-Umfragen und Flows",
        text: "Trichter, Antwortzeiten und Kreuzauswertungen, alles exportierbar.",
      },
      {
        title: "Berichte und Kostenkontrolle",
        text: "Kennzahlen pro Posteingang und Monatslimits für KI und WhatsApp.",
      },
      {
        title: "Deine Daten gehören dir",
        text: "ZIP-Export mit Tabellen und Anhängen.",
      },
    ],
  },
  about: {
    title: "Über uns",
    text: "Die Menschen hinter AloStudio. Schnapp dir eine Karte, wirf sie oder tippe sie an, um sie umzudrehen.",
    card: "Teamkarte {n}",
  },
  faq: {
    title: "Häufige Fragen vor dem Start",
    items: [
      {
        q: "Kann ich mein aktuelles WhatsApp Business verbinden, ohne die Handy-App zu verlieren?",
        a: "Ja. AloStudio unterstützt WhatsApp Cloud API mit QR-Koexistenz: Du verbindest deine Nummer über die geführte Anmeldung von Meta, deine Kontakte und bis zu 6 Monate Verlauf werden importiert, und du kannst sowohl in AloStudio als auch am Handy antworten (nach den Regeln von Meta: ohne Gruppen und selbstlöschende Nachrichten, und die mobile App muss mindestens alle 14 Tage geöffnet werden).",
      },
      {
        q: "Wie funktionieren die 30 Testtage und was passiert, wenn ich kündige?",
        a: "Die Tarife Basic und Pro enthalten 30 kostenlose Testtage (ein Test pro Konto); Max startet ohne Testphase. Wenn du kündigst oder eine Verlängerungszahlung fehlschlägt (mit 7 Tagen Kulanz), werden deine Gespräche, Kontakte und Dateien nicht gelöscht, und du kannst jederzeit ein vollständiges ZIP unter Einstellungen → Daten exportieren herunterladen.",
      },
      {
        q: "Wie viele Benutzer enthält jeder Tarif?",
        a: "Basic, Pro und Max enthalten jeweils 5 Benutzer (Administratoren und Mitarbeiter, einschließlich offener Einladungen). Bots, die KI und API- oder MCP-Tokens belegen keine Plätze. Wächst dein Team über 5 Benutzer hinaus, kannst du monatlich weitere hinzufügen.",
      },
      {
        q: "Wie werden KI und WhatsApp-Nachrichten abgerechnet?",
        a: "Jeder Tarif enthält jeden Monat KI-Credits (4.000 bei Basic, 12.000 bei Pro und 30.000 bei Max; 2.000 während der Testphase). Brauchst du mehr, lädst du KI-Guthaben ab USD 5 auf, das nicht verfällt. WhatsApp-Nachrichten bezahlst du direkt bei Meta, mit deiner eigenen Zahlungsmethode: AloStudio bezahlt sie nie, berechnet sie dir nie und zeigt dir die geschätzten Ausgaben in der Kostenübersicht. Meta berechnet die zugestellten Vorlagen; normale Antworten sind bis 1.000 pro Monat und Nummer kostenlos, danach werden sie ebenfalls berechnet.",
      },
      {
        q: "Kann ich Claude, ChatGPT oder einen anderen Assistenten mit meinem Konto verbinden?",
        a: "Ja. Mit dem Konnektor „Bring deinen Agenten mit“ (MCP-Server und OAuth 2.0) gibst du den Zugriff mit deinem Benutzer unter Einstellungen → OAuth-Apps frei oder erstellst Server-Tokens unter Einstellungen → API und MCP, um ihn in Tools wie n8n einzubinden.",
      },
      {
        q: "Was macht AloStudio mit den Daten meiner Konten und Kunden?",
        a: "Die Daten werden nur verwendet, um die Oberfläche des Kontos zu betreiben, das sie verbunden hat. AloStudio verkauft keine Daten, nutzt sie nicht für Werbung und trainiert keine KI-Modelle mit deinen Informationen oder denen deiner Kunden.",
      },
    ],
  },
  closing: {
    title: "Kundenservice und soziale Netzwerke in einer Oberfläche",
    text: "Erstelle dein Konto, lade dein Team ein und verbinde deine Kanäle in wenigen Minuten.",
    plans: "Tarife und Preise ansehen",
  },
  plans: {
    metaChannels:
      "Meta (WhatsApp, Instagram, Facebook und Threads) + E-Mail, Webchat und API",
    allChannels:
      "Alle Kanäle und Netzwerke (Meta, E-Mail, Webchat, API, Telegram, SMS, YouTube, TikTok, LinkedIn, X, Discord und Slack)",
    users: "{count} Benutzer inklusive (Administratoren und Mitarbeiter)",
    aiCap: "{count} KI-Credits pro Monat + Aufladung ohne Verfallsdatum",
    knowledge:
      "Wissensdatenbank: {documents} Dokumente · {storage} · {minutes} Min./Monat Audio und Video",
    forecasts: "ML-Prognosen (Nachfrage, Ausgaben und Beitragsleistung)",
    calls:
      "WhatsApp-Anrufe im Browser, Aufzeichnung, Zusammenfassung und Sprach-KI",
    writingAssist: "KI-Schreibhilfe (korrigieren, übersetzen und zusammenfassen)",
    callsAndForecasts: "WhatsApp-Anrufe und Sprach-KI + ML-Prognosen",
    hasForecasts: "Mit ML-Prognosen",
    extraUser: "{amount}/Monat pro zusätzlichem Benutzer",
    popular: "Am beliebtesten",
    perMonth: "/ Monat",
    trial: "{days} Tage kostenlos testen mit {count} KI-Credits",
    noTrial: "Ohne kostenlose Testphase",
    choose: "{plan} wählen",
  },
  pricingPage: {
    meta: {
      title: "Preise und Tarife · AloStudio",
      description:
        "Die AloStudio-Tarife Basic, Pro und Max mit 5 Benutzern, monatlichem KI-Limit, Prepaid-Guthaben ohne Verfallsdatum und klaren Limits der Wissensdatenbank.",
      ogDescription:
        "Wähle zwischen Basic (USD 30/Monat), Pro (USD 60/Monat) und Max (USD 120/Monat), alle mit 5 Benutzern inklusive.",
    },
    title: "Wähle den Tarif, der zu deinem Team passt",
    text: "Starte mit 30 kostenlosen Testtagen in Basic oder Pro, oder geh direkt zu Max, wenn du WhatsApp-Anrufe und Sprach-KI brauchst. Tarif wechseln oder kündigen kannst du jederzeit im Zahlungsportal.",
    note: "Monatstarife in USD · 5 Benutzer in allen inklusive",
    unavailableTitle:
      "Die Tarifdetails konnten gerade nicht geladen werden",
    unavailableText:
      "Lade die Seite in ein paar Sekunden neu oder schreib uns an {email}.",
    backHome: "Zur Startseite",
    extra: {
      title: "Zusätzliche Benutzer einzeln",
      priceLabel: "Preis pro zusätzlichem Benutzer",
      unit: "/ Benutzer / Monat",
      contact:
        "Brauchst du eine eigene Installation oder von Anfang an mehr Benutzer? Schreib uns an {email}.",
    },
    credits: {
      title: "Prepaid-KI-Guthaben",
      text: "Wenn du in einem Monat das KI-Limit deines Tarifs überschreitest, kannst du unter Einstellungen → Abrechnung einen beliebigen Betrag ab {amount} aufladen. Das Guthaben verfällt nicht und wird erst genutzt, wenn die Credits deines Tarifs aufgebraucht sind.",
      textExpires:
        "Wenn du in einem Monat das KI-Limit deines Tarifs überschreitest, kannst du unter Einstellungen → Abrechnung einen beliebigen Betrag ab {amount} aufladen. Das Guthaben hat ein Verfallsdatum und wird erst genutzt, wenn die Credits deines Tarifs aufgebraucht sind.",
      load: "Aufladung (USD, ohne Steuern)",
      credited: "Du bekommst",
      count: "{count} Credits",
      note: "Zum Vergleich: Eine KI-Antwort im Chat verbraucht meist weniger als 1 Credit, eine Minute Anruf mit der KI etwa 100.",
    },
    table: {
      title: "Was jeder Tarif enthält, ohne Kleingedrucktes",
      text: "Alle Limits entsprechen der tatsächlichen Konfiguration jedes Tarifs in AloStudio.",
      concept: "Leistung",
      price: "Monatspreis",
      trial: "Kostenloser Test",
      trialDays: "{days} Tage, mit {count} KI-Credits",
      noTrial: "Ohne Test",
      users: "Benutzer inklusive",
      usersCount: "{count} Benutzer",
      extraUser: "Zusätzlicher Benutzer (einzeln)",
      inbox: "Kanäle im gemeinsamen Posteingang",
      networks: "Veröffentlichung in Netzwerken",
      calls: "WhatsApp-Anrufe und Sprach-KI",
      forecasts: "ML-Prognosen (Nachfrage, Ausgaben und Netzwerke)",
      aiCap: "Monatliches KI-Limit inklusive",
      documents: "Wissensdatenbank · Dokumente",
      documentsCount: "Bis zu {count}",
      storage: "Wissensdatenbank · Speicher",
      media: "Wissensdatenbank · Audio und Video / Monat",
      mediaCount: "{count} Min. / Monat",
      rest: "CRM, Kampagnen, Umfragen, Formulare, MCP und ZIP-Export",
      included: "Enthalten",
      notIncluded: "Nicht enthalten",
    },
    commonTitle: "In Basic, Pro und Max enthalten",
    faqTitle: "Fragen zu Zahlungen und Tarifen",
    faqs: [
      {
        q: "Wie werden Steuern und Rechnungen abgewickelt?",
        a: "Die Zahlungen werden von Polar als Merchant of Record abgewickelt. Die angegebenen Preise sind in USD ohne Steuern; beim Bezahlen berechnet Polar die Steuern deines Landes und stellt die Belege im Abrechnungsportal aus.",
      },
      {
        q: "Wie viele kostenlose Tests kann ich nutzen?",
        a: "Die Tarife Basic und Pro bieten 30 kostenlose Testtage (ein Test pro Konto; Max enthält keinen Test). Du kannst jederzeit vor Ablauf unter Einstellungen → Abrechnung kündigen.",
      },
      {
        q: "Was passiert, wenn eine Verlängerungszahlung fehlschlägt?",
        a: "Schlägt eine Verlängerung fehl, bleibt der Zugriff noch 7 Tage bestehen, während Polar die Zahlung erneut versucht und wir dich bitten, deine Karte zu aktualisieren. Danach wird das Konto pausiert, ohne dass Daten gelöscht werden, bis die Zahlung geklärt ist.",
      },
      {
        q: "Sind die Kosten für WhatsApp-Nachrichten enthalten?",
        a: "Nein. WhatsApp-Nachrichten bezahlst du direkt bei Meta, mit deiner eigenen Zahlungsmethode: AloStudio bezahlt sie nie und berechnet sie dir nie. Meta berechnet die zugestellten Vorlagen; normale Antworten sind bis 1.000 pro Monat und Nummer kostenlos, danach werden sie ebenfalls berechnet. Der Preis hängt vom Land des Empfängers und von der Art der Nachricht ab: Hier findest du die {rates}. Das Limit des Tarifs und das Prepaid-Guthaben gelten nur für künstliche Intelligenz innerhalb von AloStudio.",
      },
    ],
    whatsappRates: "Preise von Meta",
    ctaTitle: "Bereit, AloStudio mit deinem Team zu testen?",
    ctaText:
      "Erstelle dein Konto und wähle deinen Tarif beim ersten Öffnen der Oberfläche.",
  },
  catalog: [
    "E-Mail",
    "Webchat",
    "Um deine Meta-Kanäle, E-Mail und Webchat zu ordnen",
    "Alle Netzwerke, mehr KI, Prognosen und mehr Kapazität",
    "Das Komplettpaket mit WhatsApp-Anrufen und Sprach-KI",
    "Jeder Tarif enthält 5 Benutzer (Administratoren und Mitarbeiter; Bots, die KI und MCP-Tokens belegen keine Plätze). Wächst dein Team, kannst du monatlich weitere Benutzer hinzufügen.",
    "5 Benutzer inklusive (Administratoren und Mitarbeiter)",
    "Gemeinsamer Posteingang mit Teams, Labels, Schnellantworten und privaten Notizen",
    "WhatsApp Cloud API mit QR-Koexistenz, Vorlagen, Kampagnen, Umfragen und Formularen",
    "Vollständiges CRM: Kontakte, Firmen, Termine mit Google Calendar, Aufgaben, Verkaufschancen, Angebote und Forderungen",
    "KI für den Chat-Service und KI-Agent in der Oberfläche",
    "Wissensdatenbank (PDF, Office, Bilder mit OCR, Audio und Video) mit Berechtigungen pro Kunde und Team",
    "Konnektor „Bring deinen Agenten mit“ über MCP und OAuth (Claude, ChatGPT, Codex, Copilot) und Datenexport als ZIP",
    "Berichte als CSV/Excel zum Herunterladen und Kostenkontrolle mit Monatslimits",
  ],
};

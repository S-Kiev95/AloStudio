import type { LandingText } from "./es";

export const en: LandingText = {
  meta: {
    title:
      "AloStudio · Customer service, social media, CRM and AI in one workspace",
    description:
      "Bring WhatsApp, Instagram, Messenger, email and web chat into one inbox, schedule posts on your social networks, run your CRM and add AI trained on your knowledge base.",
    ogTitle: "AloStudio · Customer service, social media, CRM and AI",
    ogDescription:
      "Unified inbox with WhatsApp Cloud API coexistence, chat and voice AI, CRM with scheduling and collections, social publishing, polls, forms and an MCP connector.",
    twitterDescription:
      "One workspace to serve your customers, publish on your social networks and put AI to work on your business information.",
  },
  chrome: {
    nav: {
      features: "Features",
      how: "How it works",
      pricing: "Pricing",
      about: "About us",
      faq: "FAQ",
    },
    navLabel: "Main navigation",
    openMenu: "Open menu",
    closeMenu: "Close menu",
    home: "AloStudio — Home",
    login: "Sign in",
    signup: "Create account",
    about:
      "Customer service, social media, CRM and artificial intelligence in one workspace for teams and businesses. Each business connects only its own accounts.",
    operator: "Operated by:",
    product: "Product",
    plansAndPricing: "Plans and pricing",
    legal: "Legal and data",
    legalLabel: "Legal links",
    privacy: "Privacy policy",
    terms: "Terms of service",
    deletion: "Data deletion",
    legalNote: "The legal pages are in Spanish.",
  },
  hero: {
    text: "AloStudio brings WhatsApp, Instagram, Messenger, email and web chat into the same inbox, schedules your social posts and adds AI that answers chats and calls using your business's own documents.",
    pricing: "See pricing",
    note: "30-day free trial on Basic and Pro · 5 users included in every plan",
    devices:
      "AloStudio on a laptop and a phone: the conversation inbox, the home screen and the CRM",
  },
  highlights: [
    { label: "5 users included", detail: "On Basic, Pro and Max" },
    { label: "WhatsApp Cloud API", detail: "QR coexistence and calls" },
    { label: "Knowledge base", detail: "Docs, OCR, audio and video" },
    { label: "MCP and OAuth connector", detail: "Claude, ChatGPT, Codex and more" },
  ],
  features: {
    title: "Real tools for everyday operations",
    text: "Every module shares contacts, history and permissions, so your team can stop jumping between five different tabs.",
    modules: "Modules",
    blocks: {
      bandeja: {
        name: "Unified inbox",
        short: "Unified inbox",
        title: "All your messages in one place, without losing your rhythm",
        summary:
          "WhatsApp Cloud API (with QR coexistence, so you can keep using the WhatsApp Business app on your phone), Instagram, Facebook Messenger, email, web chat, Telegram, SMS and API all land in a single inbox for the whole team.",
        bullets: [
          "Teams, automatic assignment, labels, priorities, private notes, quick replies and closing notes.",
          "Scheduled messages inside each chat and WhatsApp templates with images, videos or documents.",
          "Special Instagram messages: quick replies, buttons, cards, reactions and story replies.",
          "History search by words and by meaning, including transcribed voice notes and text inside images (OCR).",
        ],
      },
      ia: {
        name: "Artificial intelligence and Knowledge base",
        short: "AI and knowledge",
        title:
          "AI that handles chats and calls using your business's documentation",
        summary:
          "Turn on AI bots in shadow mode (they propose the answer for your team to approve) or live, to reply, book appointments, fill in the CRM and hand over to a person with a summary.",
        bullets: [
          "WhatsApp calls from the browser (receive them, or call with permission), optional recording, summaries and an AI voice agent.",
          "A knowledge base per account: upload PDF, Word, PowerPoint, Excel, CSV, HTML, images (OCR), audio and video, with permissions by customer and team and a log of every query.",
          "AI help button while you write (fixes, changes tone, shortens, translates or summarizes the conversation) and an AI Agent in the panel to draft and schedule posts.",
          "Real spending control: every plan includes a monthly AI cap, and you can add prepaid credits that don't expire.",
        ],
      },
      crm: {
        name: "CRM, scheduling and collections",
        short: "CRM and collections",
        title: "Follow every customer from first question to final payment",
        summary:
          "Your team works on the same contact record without switching tools: chat history, stages, opportunities, quotes, appointments and outstanding installments.",
        bullets: [
          "Contacts with configurable stages, saved segments, companies (legal name and tax ID) and a product catalog that syncs with Meta.",
          "Appointment calendar with Google Calendar sync for each user, plus tasks with due dates and reminders.",
          "Opportunities by stage, quotes you can print or send as PDF in the chat, and collections tracking with account statements.",
          "Meta Conversions API to report which conversations that started from ads ended in a lead or a sale.",
        ],
      },
      redes: {
        name: "Social publishing and analytics",
        short: "Social media",
        title: "Schedule content and measure results across all your accounts",
        summary:
          "Connect only your business's own accounts on Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn, X, Telegram, Discord and Slack.",
        bullets: [
          "A unified publishing calendar with a media library shared across the account.",
          "Comment moderation and replies, plus configurable auto-replies on Instagram posts.",
          "Reach and engagement analytics, and machine learning predictions (Pro and Max plans) for demand and best posting times.",
        ],
      },
      campanas: {
        name: "WhatsApp campaigns, polls and forms",
        short: "Campaigns and polls",
        title: "Reach people at scale and measure every answer without leaving WhatsApp",
        summary:
          "Send bulk campaigns by label or inbox using Meta-approved templates, respecting your number's quality, the daily pace and automatic opt-outs when a contact writes BAJA.",
        bullets: [
          "Polls with interactive buttons or lists (2 to 10 options) from the chat or in campaigns.",
          "Native WhatsApp forms (Flows) with one or several pages, 8 question types and a preview.",
          "A Statistics tab with a funnel per contact, response times, cross-tabs of two questions, CSV/Excel export and analysis with the agent.",
        ],
      },
      conector: {
        name: "Reports, costs and “Bring your own agent”",
        short: "Connector and reports",
        title:
          "Connect your own assistant through MCP and take your data with you anytime",
        summary:
          "Use AloStudio from the panel, or connect Claude, ChatGPT, Gemini (with Antigravity), Grok, Codex or Copilot with your own user and permissions through MCP and OAuth 2.0, plus tokens for automations.",
        bullets: [
          "Service, timing, closing reason and stage reports, downloadable as CSV and Excel (XLSX).",
          "A Costs screen for WhatsApp and AI with configurable monthly caps and alerts at 80% and 100%.",
          "Full export of your account in a ZIP with spreadsheets and attachments, available even if you pause your plan.",
        ],
      },
    },
  },
  relay: {
    managers: "Ways to run AloStudio",
    web: "Web",
    caption:
      "Run it from the web or bring your own agent, which works with your user and permissions.",
  },
  carousel: {
    label: "Networks AloStudio works with",
    role: "carousel",
    cardRole: "card",
    position: "{title}, {n} of {count}",
    email: "Email",
    uses: {
      whatsapp: "Chats, calls, templates and campaigns",
      instagram: "Messages, comments and posts",
      messenger: "Your page's messages in the inbox",
      facebook: "Posts and analytics for your page",
      gmail: "Email in the inbox, with templates",
      telegram: "Chats with your bot and channel posts",
      threads: "Scheduled posts and analytics",
      tiktok: "Scheduled videos",
      x: "Scheduled posts",
      youtube: "Scheduled videos",
      linkedin: "Scheduled posts",
      discord: "Scheduled messages in your channels",
      slack: "Scheduled messages in your channels",
    },
  },
  voice: {
    eyebrow: "AI voice agent",
    title: "An assistant that answers your business calls",
    text: "When a customer calls you on WhatsApp, the voice agent picks up, talks naturally and helps with your business's real information. It introduces itself as an AI from the first hello.",
    items: [
      {
        title: "Answers your WhatsApp calls",
        text: "Always, only after hours, or when nobody on the team picks up within 20 seconds. You choose in each inbox.",
      },
      {
        title: "Knows your business",
        text: "It answers with what you added in “About the business”, the Help Center, your products and the documents in your knowledge base.",
      },
      {
        title: "Gets things done while it talks",
        text: "It books appointments in slots that are really free, saves name and email, creates opportunities and moves stages in the CRM. Every action is noted in the conversation.",
      },
      {
        title: "Hands the call to your team",
        text: "If the customer asks for a person, it lets them know and leaves the conversation flagged with a note so someone gets in touch.",
      },
    ],
    live: "WhatsApp call · the AI is answering",
    tryIt: "Try our assistant",
    tryItHint: "Ask it anything about AloStudio. It answers in writing and, once your email is verified, by voice too.",
  },
  how: {
    title: "Get your operation running in four steps",
    steps: [
      {
        title: "Create your account",
        text: "Sign up in a minute, confirm your email and bring up to 5 people from your team at no extra cost on any plan.",
      },
      {
        title: "Connect your channels",
        text: "Link WhatsApp Cloud API (with a new number or by scanning the coexistence QR), Instagram, Facebook, email and your social networks.",
      },
      {
        title: "Add your information",
        text: "Upload your documents, prices, audio or manuals to the Knowledge base and decide whether the AI suggests answers or replies live.",
      },
      {
        title: "Serve, sell and measure",
        text: "Track opportunities, appointments, payments, campaigns and reports from the panel or by connecting your external assistant through MCP.",
      },
    ],
  },
  pricing: {
    title: "Clear pricing, with 5 users included",
    text: "Start with a 30-day trial on Basic or Pro, or choose Max if you need WhatsApp calls and voice AI.",
    compare: "Compare plans in detail",
    fallbackTitle: "See every plan and its limits",
    fallbackText:
      "Check what Basic, Pro and Max include, extra users and prepaid AI credits.",
    fallbackLink: "Go to Pricing",
  },
  data: {
    label: "YouTube, Google and your data",
    youtube:
      "With the channel owner's permission, AloStudio uploads the videos the business schedules in its calendar, reads and replies to the comments on those videos and shows the channel's analytics. It never acts without an explicit action from the business.",
    youtubeAssistants:
      "Outside assistants (Claude, ChatGPT and others) can't publish to YouTube or receive any of the channel's data: what they prepare stays a draft, and a person approves every video in AloStudio.",
    calendar:
      "With Google Calendar, each user can sync their Agenda appointments and dated tasks from Settings → My profile.",
    title: "Your data and access control",
    use: "AloStudio uses data from connected accounts (Meta, Google, YouTube and other channels) only to provide the service to the business that connected them: it doesn't sell it, use it for advertising or train models with it.",
    control:
      "You can revoke integrations, request deletion or export your whole account as a ZIP at any time. See the details in the {privacy}, the {terms} and the {deletion} guide.",
    privacy: "privacy policy",
    terms: "terms of service",
    deletion: "data deletion",
    items: [
      {
        title: "WhatsApp polls and Flows",
        text: "Funnel, response times and question cross-tabs, all exportable.",
      },
      {
        title: "Reports and cost control",
        text: "Metrics per inbox and monthly caps for AI and WhatsApp.",
      },
      {
        title: "Your data is yours",
        text: "ZIP export with spreadsheets and attachments.",
      },
    ],
  },
  about: {
    title: "About us",
    text: "The people behind AloStudio. Grab a card, throw it, or tap it to flip it over.",
    card: "Team card {n}",
  },
  faq: {
    title: "Common questions before you start",
    items: [
      {
        q: "Can I connect my current WhatsApp Business without losing the phone app?",
        a: "Yes. AloStudio supports WhatsApp Cloud API with QR coexistence: you connect your number through Meta's guided signup, your contacts and up to 6 months of history are imported, and you can reply from both AloStudio and your phone (under Meta's rules: no groups or disappearing messages, and opening the mobile app at least every 14 days).",
      },
      {
        q: "How does the 30-day trial work, and what happens if I cancel?",
        a: "The Basic and Pro plans include a 30-day free trial (one trial per account); Max starts without a trial. If you cancel or a renewal charge fails (with a 7-day grace period), your conversations, contacts and files are not deleted, and you can always download a full ZIP from Settings → Export data.",
      },
      {
        q: "How many users does each plan include?",
        a: "Basic, Pro and Max include 5 users each (administrators and agents, counting pending invitations). Bots, the AI and API or MCP tokens don't take up seats. If your team grows past 5 users, you can add extra users by the month.",
      },
      {
        q: "How are AI and WhatsApp messages charged?",
        a: "Each plan comes with AI credits every month (4,000 on Basic, 12,000 on Pro and 30,000 on Max; 2,000 during the free trial). If you need more, you can add AI credits from USD 5 that don't expire. You pay Meta directly for WhatsApp messages, with your own payment method: AloStudio never pays for them or charges you for them, and shows you the estimated spend on the Costs screen. Meta charges for the templates it delivers; regular replies are free up to 1,000 per month on each number, and after that it charges for them too.",
      },
      {
        q: "Can I connect Claude, ChatGPT or another assistant to my account?",
        a: "Yes. With the “Bring your own agent” connector (MCP server and OAuth 2.0) you approve access with your user from Settings → OAuth apps, or generate server tokens in Settings → API and MCP to integrate it with tools like n8n.",
      },
      {
        q: "What does AloStudio do with my accounts' and customers' data?",
        a: "The data is used only to run the panel of the account that connected it. AloStudio doesn't sell data, doesn't use it for advertising and doesn't train artificial intelligence models with your information or your customers'.",
      },
    ],
  },
  closing: {
    title: "Bring your customer service and social media into one workspace",
    text: "Create your account, invite your team and connect your channels in minutes.",
    plans: "See plans and pricing",
  },
  plans: {
    metaChannels:
      "Meta (WhatsApp, Instagram, Facebook and Threads) + email, web chat and API",
    allChannels:
      "Every channel and network (Meta, email, web chat, API, Telegram, SMS, YouTube, TikTok, LinkedIn, X, Discord and Slack)",
    users: "{count} users included (administrators and agents)",
    aiCap: "{count} AI credits a month + top-ups that don't expire",
    knowledge:
      "Knowledge base: {documents} documents · {storage} · {minutes} min/month of audio and video",
    forecasts: "ML predictions (demand, spending and post performance)",
    calls: "WhatsApp calls from the browser, recording, summaries and voice AI",
    writingAssist: "AI writing help (fix, translate and summarize)",
    callsAndForecasts: "WhatsApp calls and voice AI + ML predictions",
    hasForecasts: "Includes ML predictions",
    extraUser: "{amount}/month per extra user",
    popular: "Most popular",
    perMonth: "/ month",
    trial: "{days}-day free trial with {count} AI credits",
    noTrial: "No free trial",
    choose: "Choose {plan}",
  },
  pricingPage: {
    meta: {
      title: "Pricing and plans · AloStudio",
      description:
        "AloStudio's Basic, Pro and Max plans with 5 users included, a monthly AI cap, prepaid credits that don't expire and clear Knowledge base limits.",
      ogDescription:
        "Choose between Basic (USD 30/month), Pro (USD 60/month) and Max (USD 120/month), all with 5 users included.",
    },
    title: "Choose the plan that fits your team",
    text: "Start with a 30-day free trial on Basic or Pro, or go straight to Max if you need WhatsApp calls and voice AI. Change plans or cancel whenever you like from the billing portal.",
    note: "Monthly plans in USD · 5 users included in all of them",
    unavailableTitle: "We couldn't load the plan details right now",
    unavailableText:
      "Try reloading in a few seconds, or write to us at {email}.",
    backHome: "Back to home",
    extra: {
      title: "Additional users, one by one",
      priceLabel: "Price per extra user",
      unit: "/ user / month",
      contact:
        "Need a dedicated installation or more users from day one? Write to us at {email}.",
    },
    credits: {
      title: "Prepaid AI credits",
      text: "If you go over your plan's AI cap one month, you can top up any amount from {amount} in Settings → Billing. The balance doesn't expire and is only used once your plan's credits run out.",
      textExpires:
        "If you go over your plan's AI cap one month, you can top up any amount from {amount} in Settings → Billing. The balance expires and is only used once your plan's credits run out.",
      load: "Top-up (USD, before tax)",
      credited: "You get",
      count: "{count} credits",
      note: "For reference, an AI reply in a chat usually uses less than 1 credit and a minute of a call with the AI, about 100.",
    },
    table: {
      title: "What each plan includes, with no fine print",
      text: "Every limit matches the actual configuration of each plan in AloStudio.",
      concept: "Item",
      price: "Monthly price",
      trial: "Free trial",
      trialDays: "{days} days, with {count} AI credits",
      noTrial: "No trial",
      users: "Users included",
      usersCount: "{count} users",
      extraUser: "Extra user (each)",
      inbox: "Channels in the Unified inbox",
      networks: "Social publishing",
      calls: "WhatsApp calls and voice AI",
      forecasts: "ML predictions (demand, spending and social)",
      aiCap: "Monthly AI cap included",
      documents: "Knowledge base · Documents",
      documentsCount: "Up to {count}",
      storage: "Knowledge base · Storage",
      media: "Knowledge base · Audio and video / month",
      mediaCount: "{count} min / month",
      rest: "CRM, campaigns, polls, forms, MCP and ZIP export",
      included: "Included",
      notIncluded: "Not included",
    },
    commonTitle: "Included in Basic, Pro and Max",
    faqTitle: "Questions about payments and plans",
    faqs: [
      {
        q: "How are taxes and invoices handled?",
        a: "Payments are processed by Polar as Merchant of Record. Published prices are in USD before tax; at checkout, Polar applies the taxes for your country and issues the receipts from the billing portal.",
      },
      {
        q: "How many free trials can I use?",
        a: "The Basic and Pro plans offer a 30-day free trial (one trial per account; Max has no trial). You can cancel at any time from Settings → Billing before the period ends.",
      },
      {
        q: "What happens if a renewal payment fails?",
        a: "If a renewal fails, the account keeps its access for a 7-day grace period while Polar retries the charge and we let you know so you can update your card. After that, the account is paused, without deleting any data, until the payment is settled.",
      },
      {
        q: "Is the cost of WhatsApp messages included?",
        a: "No. You pay Meta directly for WhatsApp messages, with your own payment method: AloStudio never pays for them or charges you for them. Meta charges for the templates it delivers; regular replies are free up to 1,000 per month on each number, and after that it charges for them too. The price depends on the recipient's country and the type of message: see {rates}. The plan's cap and the prepaid credits are used only for artificial intelligence inside AloStudio.",
      },
    ],
    whatsappRates: "Meta's prices",
    ctaTitle: "Ready to try AloStudio with your team?",
    ctaText: "Create your account and choose your plan when you enter the panel.",
  },
  catalog: [
    "Email",
    "Web chat",
    "To organize your Meta channels, email and web chat",
    "Every network, more AI, predictions and higher capacity",
    "The complete operation, with WhatsApp calls and voice AI",
    "Every plan includes 5 users (administrators and agents; bots, the AI and MCP tokens don't take up seats). If your team grows, you can add more users by the month.",
    "5 users included (administrators and agents)",
    "Unified inbox with teams, labels, quick replies and private notes",
    "WhatsApp Cloud API with QR coexistence, templates, campaigns, polls and forms",
    "Full CRM: contacts, companies, scheduling with Google Calendar, tasks, opportunities, quotes and collections",
    "AI for chat service and an AI agent in the panel",
    "Knowledge base (PDF, Office, images with OCR, audio and video) with permissions by customer and team",
    "“Bring your own agent” connector through MCP and OAuth (Claude, ChatGPT, Codex, Copilot) and ZIP data export",
    "Reports downloadable as CSV/Excel and cost control with monthly caps",
  ],
};

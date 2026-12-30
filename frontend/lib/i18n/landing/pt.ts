import type { LandingText } from "./es";

export const pt: LandingText = {
  meta: {
    title:
      "AloStudio · Atendimento ao cliente, redes sociais, CRM e IA em um só painel",
    description:
      "Reúna WhatsApp, Instagram, Messenger, e-mail e chat web em uma única caixa de entrada, agende publicações nas suas redes, gerencie seu CRM e conte com IA treinada com a sua base de conhecimento.",
    ogTitle: "AloStudio · Atendimento ao cliente, redes sociais, CRM e IA",
    ogDescription:
      "Caixa de entrada unificada com WhatsApp Cloud API em coexistência, IA de chat e voz, CRM com agenda e cobranças, publicação em redes, enquetes, formulários e conector MCP.",
    twitterDescription:
      "Um só painel para atender seus clientes, publicar nas suas redes e trabalhar com IA sobre as informações do seu negócio.",
  },
  chrome: {
    nav: {
      features: "Recursos",
      how: "Como funciona",
      pricing: "Preços",
      about: "Sobre nós",
      faq: "Perguntas",
    },
    navLabel: "Navegação principal",
    openMenu: "Abrir menu",
    closeMenu: "Fechar menu",
    home: "AloStudio — Início",
    login: "Entrar",
    signup: "Criar conta",
    about:
      "Atendimento ao cliente, redes sociais, CRM e inteligência artificial em um só painel para equipes e negócios. Cada negócio conecta apenas as próprias contas.",
    operator: "Responsável:",
    product: "Produto",
    plansAndPricing: "Planos e preços",
    legal: "Legal e dados",
    legalLabel: "Links legais",
    privacy: "Política de privacidade",
    terms: "Termos de serviço",
    deletion: "Exclusão de dados",
    legalNote: "As páginas legais estão em espanhol.",
  },
  hero: {
    text: "O AloStudio reúne WhatsApp, Instagram, Messenger, e-mail e chat web na mesma caixa de entrada, agenda suas publicações nas redes e traz uma IA que responde chats e ligações com os documentos reais do seu negócio.",
    pricing: "Ver preços",
    note: "30 dias de teste grátis no Basic e no Pro · 5 usuários incluídos em todos os planos",
    devices:
      "AloStudio em um notebook e em um celular: a caixa de entrada de conversas, o início e o CRM",
  },
  highlights: [
    { label: "5 usuários incluídos", detail: "No Basic, Pro e Max" },
    { label: "WhatsApp Cloud API", detail: "Coexistência por QR e ligações" },
    { label: "Base de conhecimento", detail: "Docs, OCR, áudio e vídeo" },
    { label: "Conector MCP e OAuth", detail: "Claude, ChatGPT, Codex e mais" },
  ],
  features: {
    title: "Ferramentas reais para operar todos os dias",
    text: "Cada módulo compartilha contatos, histórico e permissões para que sua equipe pare de pular entre cinco abas diferentes.",
    modules: "Módulos",
    blocks: {
      bandeja: {
        name: "Caixa de entrada unificada",
        short: "Caixa de entrada",
        title: "Todas as suas mensagens no mesmo lugar, sem perder o ritmo",
        summary:
          "WhatsApp Cloud API (inclusive com coexistência por QR para continuar usando o app do WhatsApp Business no celular), Instagram, Facebook Messenger, e-mail, chat web, Telegram, SMS e API chegam a uma única caixa de entrada para toda a equipe.",
        bullets: [
          "Equipes, distribuição automática, etiquetas, prioridades, notas privadas, respostas rápidas e notas de encerramento.",
          "Mensagens agendadas dentro de cada chat e modelos do WhatsApp com imagem, vídeo ou documento.",
          "Mensagens especiais do Instagram: respostas rápidas, botões, cartões, reações e respostas a stories.",
          "Busca no histórico por palavras e por significado, incluindo notas de voz transcritas e texto em imagens (OCR).",
        ],
      },
      ia: {
        name: "Inteligência artificial e Base de conhecimento",
        short: "IA e conhecimento",
        title:
          "IA que atende chats e ligações usando a documentação do seu negócio",
        summary:
          "Ative bots de IA em modo sombra (propõem a resposta para sua equipe aprovar) ou ao vivo para responder, agendar compromissos, preencher dados no CRM e passar para uma pessoa com um resumo.",
        bullets: [
          "Ligações do WhatsApp pelo navegador (receber e ligar com permissão), gravação opcional, resumo e agente de voz com IA.",
          "Base de conhecimento por conta: envie PDF, Word, PowerPoint, Excel, CSV, HTML, imagens (OCR), áudios e vídeos, com permissões por cliente e por equipe e registro de cada consulta.",
          "Botão de ajuda da IA ao escrever (corrige, muda o tom, encurta, traduz ou resume a conversa) e Agente de IA no painel para redigir e agendar publicações.",
          "Controle real de gastos: cada plano inclui um limite mensal de IA e você pode somar créditos pré-pagos que não vencem.",
        ],
      },
      crm: {
        name: "CRM, agenda e cobranças",
        short: "CRM e cobranças",
        title: "Acompanhe cada cliente da primeira consulta até o pagamento",
        summary:
          "Sua equipe trabalha na mesma ficha de contato sem trocar de ferramenta: histórico de chats, etapas, oportunidades, orçamentos, compromissos e parcelas pendentes.",
        bullets: [
          "Contatos com etapas configuráveis, segmentos salvos, empresas (razão social e CNPJ) e catálogo de produtos sincronizável com a Meta.",
          "Agenda de compromissos em calendário com sincronização com o Google Calendar por usuário, além de tarefas com prazo e avisos.",
          "Oportunidades por etapa, orçamentos para imprimir ou enviar em PDF pelo chat e acompanhamento de cobranças com extrato por cliente.",
          "Conversions API da Meta para informar quais conversas vindas de anúncios terminaram em interesse ou venda.",
        ],
      },
      redes: {
        name: "Publicação e estatísticas nas redes",
        short: "Redes sociais",
        title: "Agende conteúdo e meça resultados em todas as suas contas",
        summary:
          "Conecte apenas as contas do seu próprio negócio no Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn, X, Telegram, Discord e Slack.",
        bullets: [
          "Calendário unificado de publicações com biblioteca de mídia compartilhada pela conta.",
          "Moderação e resposta de comentários, além de respostas automáticas configuráveis em publicações do Instagram.",
          "Estatísticas de alcance e interação e previsões com machine learning (planos Pro e Max) sobre demanda e melhor horário.",
        ],
      },
      campanas: {
        name: "Campanhas, enquetes e formulários do WhatsApp",
        short: "Campanhas e enquetes",
        title: "Comunique em escala e meça cada resposta sem sair do WhatsApp",
        summary:
          "Envie campanhas em massa por etiqueta ou caixa de entrada usando modelos aprovados pela Meta, respeitando a qualidade do número, o ritmo diário e os descadastros automáticos quando um contato escreve BAJA.",
        bullets: [
          "Enquetes com botões ou listas interativas (de 2 a 10 opções) pelo chat ou em campanhas.",
          "Formulários nativos do WhatsApp (Flows) de uma ou várias páginas, com 8 tipos de pergunta e pré-visualização.",
          "Aba de Estatísticas com funil por contato, tempos de resposta, cruzamento de duas perguntas, exportação para CSV/Excel e análise com o agente.",
        ],
      },
      conector: {
        name: "Relatórios, gastos e “Traga seu agente”",
        short: "Conector e relatórios",
        title:
          "Conecte seu próprio assistente por MCP e leve seus dados quando quiser",
        summary:
          "Use o AloStudio pelo painel ou conecte Claude, ChatGPT, Gemini (com o Antigravity), Grok, Codex ou Copilot com seu usuário e suas permissões via MCP e OAuth 2.0, além de tokens para automações.",
        bullets: [
          "Relatórios de atendimento, tempos, motivos de encerramento e etapas para baixar em CSV e Excel (XLSX).",
          "Tela de Gastos do WhatsApp e da IA com limites mensais configuráveis e alertas em 80% e 100%.",
          "Exportação completa da sua conta em um ZIP com planilhas e anexos, disponível mesmo se você pausar o plano.",
        ],
      },
    },
  },
  relay: {
    managers: "De onde se usa o AloStudio",
    web: "Web",
    caption:
      "Use pela web ou traga seu agente, que trabalha com seu usuário e suas permissões.",
  },
  carousel: {
    label: "Redes com as quais o AloStudio trabalha",
    role: "carrossel",
    cardRole: "cartão",
    position: "{title}, {n} de {count}",
    email: "E-mail",
    uses: {
      whatsapp: "Chats, ligações, modelos e campanhas",
      instagram: "Mensagens, comentários e publicações",
      messenger: "Mensagens da sua página na caixa de entrada",
      facebook: "Publicações e estatísticas da sua página",
      gmail: "E-mails na caixa de entrada, com modelos",
      telegram: "Chats com seu bot e posts em canais",
      threads: "Publicações agendadas e estatísticas",
      tiktok: "Vídeos agendados",
      x: "Posts agendados",
      youtube: "Vídeos agendados",
      linkedin: "Publicações agendadas",
      discord: "Mensagens agendadas nos seus canais",
      slack: "Mensagens agendadas nos seus canais",
    },
  },
  voice: {
    eyebrow: "Agente de voz com IA",
    title: "Um assistente que atende as ligações do seu negócio",
    text: "Quando um cliente liga pelo WhatsApp, o agente de voz atende, conversa com naturalidade e resolve com as informações reais do seu negócio. Desde a saudação, ele se apresenta como IA.",
    items: [
      {
        title: "Atende suas ligações do WhatsApp",
        text: "Sempre, só fora do horário ou quando ninguém da equipe atende em 20 segundos. Você escolhe em cada caixa de entrada.",
      },
      {
        title: "Conhece o seu negócio",
        text: "Responde com o que você cadastrou em “Sobre o negócio”, a Central de ajuda, seus produtos e os documentos da sua base de conhecimento.",
      },
      {
        title: "Faz coisas enquanto fala",
        text: "Agenda compromissos em horários realmente livres, salva nome e e-mail, cria oportunidades e move etapas no CRM. Cada ação fica anotada na conversa.",
      },
      {
        title: "Passa a ligação para sua equipe",
        text: "Se o cliente pede para falar com uma pessoa, ele avisa e deixa a conversa marcada com uma nota para que alguém entre em contato.",
      },
    ],
    live: "Ligação do WhatsApp · a IA está atendendo",
    tryIt: "Teste nosso assistente",
    tryItHint: "Pergunte o que quiser sobre o AloStudio. Ele responde por escrito e, com seu e-mail verificado, também por voz.",
  },
  how: {
    title: "Coloque sua operação para rodar em quatro passos",
    steps: [
      {
        title: "Crie sua conta",
        text: "Cadastre-se em um minuto, confirme seu e-mail e traga até 5 pessoas da sua equipe sem custo adicional em qualquer plano.",
      },
      {
        title: "Conecte seus canais",
        text: "Vincule o WhatsApp Cloud API (com um número novo ou escaneando o QR de coexistência), Instagram, Facebook, e-mail e suas redes.",
      },
      {
        title: "Adicione suas informações",
        text: "Envie seus documentos, preços, áudios ou manuais para a Base de conhecimento e defina se a IA sugere respostas ou atende ao vivo.",
      },
      {
        title: "Atenda, venda e meça",
        text: "Acompanhe oportunidades, compromissos, pagamentos, campanhas e relatórios pelo painel ou conectando seu assistente externo por MCP.",
      },
    ],
  },
  pricing: {
    title: "Preços claros, com 5 usuários incluídos",
    text: "Comece com 30 dias de teste no Basic ou no Pro, ou escolha o Max se precisar de ligações do WhatsApp e IA de voz.",
    compare: "Comparar planos em detalhe",
    fallbackTitle: "Confira todos os planos e limites por nível",
    fallbackText:
      "Veja o que Basic, Pro e Max incluem, os usuários extras e os créditos de IA pré-pagos.",
    fallbackLink: "Ir para Preços",
  },
  data: {
    label: "YouTube, Google e seus dados",
    youtube:
      "Com a permissão do dono do canal, o AloStudio envia os vídeos que o negócio agenda no seu calendário, lê e responde os comentários desses vídeos e mostra as estatísticas do canal. Nunca age sem uma ação explícita do negócio.",
    youtubeAssistants:
      "Os assistentes externos (Claude, ChatGPT e outros) não publicam no YouTube nem recebem dados do canal: o que preparam fica como rascunho, e uma pessoa aprova cada vídeo no AloStudio.",
    calendar:
      "Com o Google Calendar, cada usuário pode sincronizar seus compromissos da Agenda e suas tarefas com data em Configurações → Meu perfil.",
    title: "Seus dados e controle de acesso",
    use: "O AloStudio usa os dados das contas conectadas (Meta, Google, YouTube e outros canais) apenas para prestar o serviço ao negócio que as conectou: não os vende, não os usa para publicidade e não treina modelos com eles.",
    control:
      "Você pode revogar integrações, pedir a exclusão ou exportar sua conta completa em ZIP a qualquer momento. Veja os detalhes na {privacy}, nos {terms} e no guia de {deletion}.",
    privacy: "política de privacidade",
    terms: "termos de serviço",
    deletion: "exclusão de dados",
    items: [
      {
        title: "Enquetes e Flows do WhatsApp",
        text: "Funil, tempos de resposta e cruzamento de perguntas exportáveis.",
      },
      {
        title: "Relatórios e controle de gastos",
        text: "Métricas por caixa de entrada e limites mensais de IA e WhatsApp.",
      },
      {
        title: "Seus dados são seus",
        text: "Exportação em ZIP com planilhas e anexos.",
      },
    ],
  },
  about: {
    title: "Sobre nós",
    text: "As pessoas por trás do AloStudio. Pegue um cartão, jogue ou toque nele para virar.",
    card: "Cartão da equipe {n}",
  },
  faq: {
    title: "Dúvidas comuns antes de começar",
    items: [
      {
        q: "Posso conectar meu WhatsApp Business atual sem perder o app do celular?",
        a: "Sim. O AloStudio é compatível com o WhatsApp Cloud API com coexistência por QR: você conecta seu número pelo cadastro guiado da Meta, seus contatos e até 6 meses de histórico são importados, e você pode responder tanto pelo AloStudio quanto pelo celular (com as regras da Meta: sem grupos nem mensagens temporárias, e abrindo o app no celular pelo menos a cada 14 dias).",
      },
      {
        q: "Como funcionam os 30 dias de teste e o que acontece se eu cancelar?",
        a: "Os planos Basic e Pro incluem 30 dias de teste grátis (um teste por conta); o Max começa sem teste. Se você cancelar ou uma cobrança de renovação falhar (com 7 dias de tolerância), suas conversas, contatos e arquivos não são apagados e você sempre pode baixar um ZIP completo em Configurações → Exportar dados.",
      },
      {
        q: "Quantos usuários cada plano inclui?",
        a: "Basic, Pro e Max incluem 5 usuários cada um (administradores e atendentes, contando convites pendentes). Os bots, a IA e os tokens de API ou MCP não ocupam vagas. Se sua equipe passar de 5 usuários, você pode adicionar usuários extras por mês.",
      },
      {
        q: "Como são cobradas a IA e as mensagens do WhatsApp?",
        a: "Cada plano traz créditos de IA todos os meses (4.000 no Basic, 12.000 no Pro e 30.000 no Max; 2.000 durante o teste grátis). Se precisar de mais, você adiciona créditos de IA a partir de USD 5, que não vencem. Você paga as mensagens do WhatsApp diretamente à Meta, com a sua própria forma de pagamento: o AloStudio nunca paga por elas nem as cobra de você, e mostra o gasto estimado na tela de Gastos. A Meta cobra os modelos que entrega; as respostas comuns são grátis até 1.000 por mês em cada número e, depois disso, também são cobradas.",
      },
      {
        q: "Posso conectar o Claude, o ChatGPT ou outro assistente à minha conta?",
        a: "Sim. Com o conector “Traga seu agente” (servidor MCP e OAuth 2.0) você aprova o acesso com seu usuário em Configurações → Apps OAuth, ou gera tokens de servidor em Configurações → API e MCP para integrá-lo com ferramentas como o n8n.",
      },
      {
        q: "O que o AloStudio faz com os dados das minhas contas e dos meus clientes?",
        a: "Os dados são usados apenas para operar o painel da conta que os conectou. O AloStudio não vende dados, não os utiliza para publicidade e não treina modelos de inteligência artificial com suas informações nem com as dos seus clientes.",
      },
    ],
  },
  closing: {
    title: "Organize seu atendimento e suas redes em um só painel",
    text: "Crie sua conta, convide sua equipe e conecte seus canais em minutos.",
    plans: "Ver planos e preços",
  },
  plans: {
    metaChannels:
      "Meta (WhatsApp, Instagram, Facebook e Threads) + e-mail, chat web e API",
    allChannels:
      "Todos os canais e redes (Meta, e-mail, chat web, API, Telegram, SMS, YouTube, TikTok, LinkedIn, X, Discord e Slack)",
    users: "{count} usuários incluídos (administradores e atendentes)",
    aiCap: "{count} créditos de IA por mês + recarga sem vencimento",
    knowledge:
      "Base de conhecimento: {documents} documentos · {storage} · {minutes} min/mês de áudio e vídeo",
    forecasts: "Previsões com ML (demanda, gastos e desempenho de publicações)",
    calls:
      "Ligações do WhatsApp pelo navegador, gravação, resumo e IA de voz",
    writingAssist: "Ajuda de IA para escrever (corrigir, traduzir e resumir)",
    callsAndForecasts: "Ligações do WhatsApp e IA de voz + previsões com ML",
    hasForecasts: "Inclui previsões com ML",
    extraUser: "{amount}/mês por usuário extra",
    popular: "Mais escolhido",
    perMonth: "/ mês",
    trial: "{days} dias de teste grátis com {count} créditos de IA",
    noTrial: "Sem teste grátis",
    choose: "Escolher {plan}",
  },
  pricingPage: {
    meta: {
      title: "Preços e planos · AloStudio",
      description:
        "Planos Basic, Pro e Max do AloStudio com 5 usuários incluídos, limite mensal de IA, créditos pré-pagos sem vencimento e limites claros da Base de conhecimento.",
      ogDescription:
        "Escolha entre Basic (USD 30/mês), Pro (USD 60/mês) e Max (USD 120/mês), todos com 5 usuários incluídos.",
    },
    title: "Escolha o plano que acompanha sua equipe",
    text: "Comece com 30 dias de teste grátis no Basic ou no Pro, ou vá direto para o Max se precisar de ligações do WhatsApp e IA de voz. Mude de plano ou cancele quando quiser pelo portal de pagamentos.",
    note: "Planos mensais em USD · 5 usuários incluídos em todos",
    unavailableTitle:
      "Não conseguimos carregar os detalhes dos planos neste momento",
    unavailableText:
      "Tente recarregar em alguns segundos ou escreva para {email}.",
    backHome: "Voltar ao início",
    extra: {
      title: "Usuários adicionais por unidade",
      priceLabel: "Preço por usuário extra",
      unit: "/ usuário / mês",
      contact:
        "Precisa de uma instalação dedicada ou de mais usuários desde o primeiro dia? Escreva para {email}.",
    },
    credits: {
      title: "Créditos de IA pré-pagos",
      text: "Se em um mês você passar do limite de IA do seu plano, pode recarregar qualquer valor a partir de {amount} em Configurações → Faturamento. O saldo não vence e só é usado quando acabam os créditos do plano.",
      textExpires:
        "Se em um mês você passar do limite de IA do seu plano, pode recarregar qualquer valor a partir de {amount} em Configurações → Faturamento. O saldo tem vencimento e só é usado quando acabam os créditos do plano.",
      load: "Recarga (USD, sem impostos)",
      credited: "Você recebe",
      count: "{count} créditos",
      note: "Como referência, uma resposta da IA no chat costuma gastar menos de 1 crédito e um minuto de chamada com a IA, cerca de 100.",
    },
    table: {
      title: "O que cada plano inclui, sem letras miúdas",
      text: "Todos os limites correspondem à configuração real de cada plano no AloStudio.",
      concept: "Item",
      price: "Preço mensal",
      trial: "Teste grátis",
      trialDays: "{days} dias, com {count} créditos de IA",
      noTrial: "Sem teste",
      users: "Usuários incluídos",
      usersCount: "{count} usuários",
      extraUser: "Usuário extra (por unidade)",
      inbox: "Canais na Caixa de entrada unificada",
      networks: "Publicação em redes",
      calls: "Ligações do WhatsApp e IA de voz",
      forecasts: "Previsões com ML (demanda, gastos e redes)",
      aiCap: "Limite mensal de IA incluído",
      documents: "Base de conhecimento · Documentos",
      documentsCount: "Até {count}",
      storage: "Base de conhecimento · Armazenamento",
      media: "Base de conhecimento · Áudio e vídeo / mês",
      mediaCount: "{count} min / mês",
      rest: "CRM, campanhas, enquetes, formulários, MCP e exportação em ZIP",
      included: "Incluído",
      notIncluded: "Não incluído",
    },
    commonTitle: "Incluído no Basic, Pro e Max",
    faqTitle: "Perguntas sobre pagamentos e planos",
    faqs: [
      {
        q: "Como são cobrados os impostos e as faturas?",
        a: "As cobranças são processadas pela Polar como Merchant of Record. Os preços publicados são em USD, sem impostos; no momento do pagamento, a Polar aplica os impostos do seu país e emite os comprovantes pelo portal de faturamento.",
      },
      {
        q: "Quantos testes grátis posso usar?",
        a: "Os planos Basic e Pro oferecem 30 dias de teste grátis (um teste por conta; o Max não inclui teste). Você pode cancelar a qualquer momento em Configurações → Faturamento antes do fim do período.",
      },
      {
        q: "O que acontece se um pagamento de renovação falhar?",
        a: "Se uma renovação falhar, a conta mantém o acesso por 7 dias de tolerância enquanto a Polar tenta a cobrança de novo e avisamos você para atualizar o cartão. Depois desse prazo, a conta fica em pausa, sem apagar nenhum dado, até a regularização.",
      },
      {
        q: "O custo das mensagens do WhatsApp está incluído?",
        a: "Não. Você paga as mensagens do WhatsApp diretamente à Meta, com a sua própria forma de pagamento: o AloStudio nunca paga por elas nem as cobra de você. A Meta cobra os modelos que entrega; as respostas comuns são grátis até 1.000 por mês em cada número e, depois disso, também são cobradas. O preço depende do país de quem recebe e do tipo de mensagem: veja os {rates}. O limite do plano e os créditos pré-pagos são usados apenas para o consumo de inteligência artificial dentro do AloStudio.",
      },
    ],
    whatsappRates: "preços da Meta",
    ctaTitle: "Pronto para testar o AloStudio com sua equipe?",
    ctaText: "Crie sua conta e escolha o plano ao entrar no painel.",
  },
  catalog: [
    "E-mail",
    "Chat web",
    "Para organizar seus canais da Meta, e-mail e chat web",
    "Todas as redes, mais IA, previsões e maior capacidade",
    "Operação completa com ligações do WhatsApp e IA de voz",
    "Cada plano inclui 5 usuários (administradores e atendentes; os bots, a IA e os tokens MCP não ocupam vagas). Se sua equipe crescer, você pode adicionar usuários por mês.",
    "5 usuários incluídos (administradores e atendentes)",
    "Caixa de entrada unificada com equipes, etiquetas, respostas rápidas e notas privadas",
    "WhatsApp Cloud API com coexistência por QR, modelos, campanhas, enquetes e formulários",
    "CRM completo: contatos, empresas, agenda com Google Calendar, tarefas, oportunidades, orçamentos e cobranças",
    "IA para atendimento no chat e agente de IA no painel",
    "Base de conhecimento (PDF, Office, imagens com OCR, áudio e vídeo) com permissões por cliente e equipe",
    "Conector “Traga seu agente” por MCP e OAuth (Claude, ChatGPT, Codex, Copilot) e exportação de dados em ZIP",
    "Relatórios para baixar em CSV/Excel e controle de gastos com limites mensais",
  ],
};

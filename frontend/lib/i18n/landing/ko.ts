import type { LandingText } from "./es";

export const ko: LandingText = {
  meta: {
    title: "AloStudio · 고객 응대, 소셜 미디어, CRM, AI를 한 화면에서",
    description:
      "WhatsApp, Instagram, Messenger, 이메일, 웹 채팅을 하나의 받은편지함에 모으고, 소셜 게시물을 예약하고, CRM을 관리하고, 지식 베이스를 활용하는 AI를 더하세요.",
    ogTitle: "AloStudio · 고객 응대, 소셜 미디어, CRM, AI",
    ogDescription:
      "WhatsApp Cloud API 공존을 지원하는 통합 받은편지함, 채팅 및 음성 AI, 예약과 수금 관리를 갖춘 CRM, 소셜 게시, 설문, 양식, MCP 커넥터.",
    twitterDescription:
      "고객을 응대하고, 소셜에 게시하고, 비즈니스 정보를 바탕으로 AI를 활용하는 하나의 화면.",
  },
  chrome: {
    nav: {
      features: "기능",
      how: "이용 방법",
      pricing: "요금",
      about: "회사 소개",
      faq: "자주 묻는 질문",
    },
    navLabel: "기본 탐색",
    openMenu: "메뉴 열기",
    closeMenu: "메뉴 닫기",
    home: "AloStudio — 홈",
    login: "로그인",
    signup: "계정 만들기",
    about:
      "팀과 비즈니스를 위해 고객 응대, 소셜 미디어, CRM, 인공지능을 한 화면에 모았습니다. 각 비즈니스는 자신의 계정만 연결합니다.",
    operator: "운영 책임자:",
    product: "제품",
    plansAndPricing: "요금제 및 가격",
    legal: "법적 고지 및 데이터",
    legalLabel: "법적 고지 링크",
    privacy: "개인정보처리방침",
    terms: "서비스 약관",
    deletion: "데이터 삭제",
    legalNote: "법적 고지 페이지는 스페인어로 제공됩니다.",
  },
  hero: {
    text: "AloStudio는 WhatsApp, Instagram, Messenger, 이메일, 웹 채팅을 하나의 받은편지함에 모으고, 소셜 게시물을 예약하며, 비즈니스의 실제 문서로 채팅과 전화에 답하는 AI를 더합니다.",
    pricing: "요금 보기",
    note: "Basic과 Pro 30일 무료 체험 · 모든 요금제에 사용자 5명 포함",
    devices:
      "노트북과 휴대폰에서 보는 AloStudio: 대화 받은편지함, 홈, CRM",
  },
  highlights: [
    { label: "사용자 5명 포함", detail: "Basic, Pro, Max 모두" },
    { label: "WhatsApp Cloud API", detail: "QR 공존 및 통화" },
    { label: "지식 베이스", detail: "문서, OCR, 오디오, 동영상" },
    { label: "MCP 및 OAuth 커넥터", detail: "Claude, ChatGPT, Codex 등" },
  ],
  features: {
    title: "매일의 업무를 위한 진짜 도구",
    text: "모든 모듈이 연락처, 기록, 권한을 공유하므로 팀이 더 이상 다섯 개의 탭을 오갈 필요가 없습니다.",
    modules: "모듈",
    blocks: {
      bandeja: {
        name: "통합 받은편지함",
        short: "통합 받은편지함",
        title: "모든 메시지를 한곳에서, 흐름을 놓치지 않고",
        summary:
          "WhatsApp Cloud API(QR 공존으로 휴대폰의 WhatsApp Business 앱도 계속 사용 가능), Instagram, Facebook Messenger, 이메일, 웹 채팅, Telegram, SMS, API가 팀 전체의 받은편지함 하나로 들어옵니다.",
        bullets: [
          "팀, 자동 배정, 라벨, 우선순위, 비공개 메모, 빠른 답장, 종료 메모.",
          "채팅별 예약 메시지와 이미지, 동영상, 문서를 담은 WhatsApp 템플릿.",
          "Instagram 전용 메시지: 빠른 답장, 버튼, 카드, 반응, 스토리 답장.",
          "텍스트로 변환된 음성 메모와 이미지 속 글자(OCR)까지 단어와 의미로 기록 검색.",
        ],
      },
      ia: {
        name: "인공지능과 지식 베이스",
        short: "AI와 지식",
        title: "비즈니스 문서를 활용해 채팅과 전화에 응대하는 AI",
        summary:
          "AI 봇을 섀도 모드(답변을 제안하면 팀이 승인)나 실시간 모드로 켜서 답변하고, 예약을 잡고, CRM에 데이터를 입력하고, 요약과 함께 담당자에게 넘기세요.",
        bullets: [
          "브라우저에서 WhatsApp 통화(수신 및 허락받은 발신), 선택적 녹음, 요약, AI 음성 에이전트.",
          "계정별 지식 베이스: PDF, Word, PowerPoint, Excel, CSV, HTML, 이미지(OCR), 오디오, 동영상을 업로드하고 고객별, 팀별 권한과 모든 조회 기록을 관리합니다.",
          "글을 쓸 때 쓰는 AI 도움 버튼(교정, 어조 변경, 줄이기, 번역, 대화 요약)과 게시물을 작성하고 예약하는 AI 에이전트.",
          "확실한 비용 관리: 모든 요금제에 월간 AI 한도가 있고, 만료되지 않는 선불 크레딧을 추가할 수 있습니다.",
        ],
      },
      crm: {
        name: "CRM, 예약, 수금 관리",
        short: "CRM과 수금",
        title: "첫 문의부터 결제까지 모든 고객을 관리하세요",
        summary:
          "팀이 도구를 바꾸지 않고 같은 연락처 카드에서 일합니다. 채팅 기록, 단계, 영업 기회, 견적서, 예약, 미납 할부금까지 확인할 수 있습니다.",
        bullets: [
          "단계를 설정할 수 있는 연락처, 저장된 세그먼트, 회사(상호와 사업자 번호), Meta와 동기화되는 상품 카탈로그.",
          "사용자별 Google Calendar 동기화를 지원하는 예약 캘린더와 마감일 및 알림이 있는 할 일.",
          "단계별 영업 기회, 인쇄하거나 채팅에서 PDF로 보내는 견적서, 거래 내역이 포함된 수금 관리.",
          "Meta Conversions API로 광고에서 시작된 대화가 잠재 고객이나 판매로 이어졌는지 전달.",
        ],
      },
      redes: {
        name: "소셜 게시 및 통계",
        short: "소셜 미디어",
        title: "모든 계정에서 콘텐츠를 예약하고 성과를 측정하세요",
        summary:
          "Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn, X, Telegram, Discord, Slack에서 비즈니스가 직접 소유한 계정만 연결합니다.",
        bullets: [
          "계정 전체가 공유하는 미디어 라이브러리를 갖춘 통합 게시 캘린더.",
          "댓글 관리와 답글, Instagram 게시물의 자동 답장 설정.",
          "도달 및 참여 통계와 수요 및 최적 시간대에 대한 머신러닝 예측(Pro 및 Max 요금제).",
        ],
      },
      campanas: {
        name: "WhatsApp 캠페인, 설문, 양식",
        short: "캠페인과 설문",
        title: "WhatsApp 안에서 대규모로 소통하고 모든 응답을 측정하세요",
        summary:
          "Meta가 승인한 템플릿으로 라벨이나 받은편지함별 대량 캠페인을 보내세요. 번호 품질, 일일 발송 속도, 연락처가 BAJA라고 보내면 적용되는 자동 수신 거부를 지킵니다.",
        bullets: [
          "채팅이나 캠페인에서 보내는 버튼 또는 목록형 설문(선택지 2~10개).",
          "한 페이지 또는 여러 페이지로 된 WhatsApp 기본 양식(Flows), 8가지 질문 유형과 미리보기.",
          "연락처별 퍼널, 응답 시간, 두 질문의 교차 분석, CSV/Excel 내보내기, 에이전트 분석을 제공하는 통계 탭.",
        ],
      },
      conector: {
        name: "보고서, 비용, “내 에이전트 연결”",
        short: "커넥터와 보고서",
        title: "MCP로 내 어시스턴트를 연결하고 데이터는 언제든 가져가세요",
        summary:
          "AloStudio를 화면에서 사용하거나, MCP와 OAuth 2.0을 통해 내 사용자와 권한으로 Claude, ChatGPT, Gemini(Antigravity), Grok, Codex, Copilot을 연결하세요. 자동화용 토큰도 제공합니다.",
        bullets: [
          "응대, 시간, 종료 사유, 단계 보고서를 CSV와 Excel(XLSX)로 다운로드.",
          "월간 한도를 설정하고 80%와 100%에서 알림을 받는 WhatsApp 및 AI 비용 화면.",
          "스프레드시트와 첨부 파일이 담긴 계정 전체 ZIP 내보내기. 요금제를 일시 중지해도 이용할 수 있습니다.",
        ],
      },
    },
  },
  relay: {
    managers: "AloStudio를 사용하는 방법",
    web: "웹",
    caption:
      "웹에서 직접 사용하거나 내 에이전트를 연결하세요. 에이전트는 내 사용자와 권한으로 작동합니다.",
  },
  carousel: {
    label: "AloStudio가 지원하는 네트워크",
    role: "캐러셀",
    cardRole: "카드",
    position: "{title}, {count}개 중 {n}번째",
    email: "이메일",
    uses: {
      whatsapp: "채팅, 통화, 템플릿, 캠페인",
      instagram: "메시지, 댓글, 게시물",
      messenger: "페이지 메시지를 받은편지함에서",
      facebook: "페이지 게시물과 통계",
      gmail: "받은편지함 속 이메일과 템플릿",
      telegram: "봇 채팅과 채널 게시물",
      threads: "예약 게시물과 통계",
      tiktok: "예약 동영상",
      x: "예약 게시물",
      youtube: "예약 동영상",
      linkedin: "예약 게시물",
      discord: "채널 예약 메시지",
      slack: "채널 예약 메시지",
    },
  },
  voice: {
    eyebrow: "AI 음성 에이전트",
    title: "비즈니스 전화를 받아 주는 어시스턴트",
    text: "고객이 WhatsApp으로 전화하면 음성 에이전트가 받아 자연스럽게 대화하고 비즈니스의 실제 정보로 도와드립니다. 첫인사부터 AI임을 밝힙니다.",
    items: [
      {
        title: "WhatsApp 전화를 받습니다",
        text: "항상, 업무 시간 외에만, 또는 팀에서 20초 안에 아무도 받지 않을 때. 받은편지함마다 선택할 수 있습니다.",
      },
      {
        title: "비즈니스를 잘 압니다",
        text: "“비즈니스 소개”에 입력한 내용, 도움말 센터, 상품, 지식 베이스 문서를 바탕으로 답합니다.",
      },
      {
        title: "통화하면서 일을 처리합니다",
        text: "실제로 비어 있는 시간에 예약을 잡고, 이름과 이메일을 저장하고, 영업 기회를 만들고, CRM 단계를 옮깁니다. 모든 작업은 대화에 기록됩니다.",
      },
      {
        title: "팀에 전화를 넘깁니다",
        text: "고객이 담당자와 통화하기를 원하면 안내한 뒤, 누군가 연락할 수 있도록 대화에 메모와 표시를 남깁니다.",
      },
    ],
    live: "WhatsApp 통화 · AI가 응대 중",
    tryIt: "어시스턴트 체험하기",
    tryItHint: "AloStudio에 대해 무엇이든 물어보세요. 글로 답하고, 이메일을 인증하면 음성으로도 대화할 수 있습니다.",
  },
  how: {
    title: "네 단계로 운영을 시작하세요",
    steps: [
      {
        title: "계정을 만드세요",
        text: "1분이면 가입하고 이메일을 확인할 수 있습니다. 어떤 요금제든 추가 비용 없이 팀원 5명까지 함께할 수 있습니다.",
      },
      {
        title: "채널을 연결하세요",
        text: "WhatsApp Cloud API(새 번호 또는 공존 QR 스캔), Instagram, Facebook, 이메일, 소셜 네트워크를 연결하세요.",
      },
      {
        title: "정보를 올리세요",
        text: "문서, 가격표, 오디오, 매뉴얼을 지식 베이스에 업로드하고 AI가 답변을 제안할지 실시간으로 응대할지 정하세요.",
      },
      {
        title: "응대하고, 판매하고, 측정하세요",
        text: "영업 기회, 예약, 결제, 캠페인, 보고서를 화면에서 확인하거나 MCP로 외부 어시스턴트를 연결해 관리하세요.",
      },
    ],
  },
  pricing: {
    title: "명확한 요금, 사용자 5명 포함",
    text: "Basic이나 Pro의 30일 체험으로 시작하거나, WhatsApp 통화와 음성 AI가 필요하면 Max를 선택하세요.",
    compare: "요금제 자세히 비교",
    fallbackTitle: "모든 요금제와 한도를 확인하세요",
    fallbackText:
      "Basic, Pro, Max에 포함된 내용과 추가 사용자, 선불 AI 크레딧을 살펴보세요.",
    fallbackLink: "요금 페이지로 이동",
  },
  data: {
    label: "YouTube, Google, 그리고 내 데이터",
    youtube:
      "채널 소유자의 허락을 받아 AloStudio는 비즈니스가 캘린더에 예약한 동영상을 업로드하고, 해당 동영상의 댓글을 읽고 답하며, 채널 통계를 보여 줍니다. 비즈니스의 명시적인 동작 없이는 절대 작동하지 않습니다.",
    youtubeAssistants:
      "외부 어시스턴트(Claude, ChatGPT 등)는 YouTube에 게시하거나 채널 데이터를 받을 수 없습니다. 어시스턴트가 준비한 내용은 초안으로 남고, 모든 동영상은 사람이 AloStudio에서 승인합니다.",
    calendar:
      "Google Calendar를 사용하면 각 사용자가 설정 → 내 프로필에서 예약과 날짜가 있는 할 일을 동기화할 수 있습니다.",
    title: "내 데이터와 접근 관리",
    use: "AloStudio는 연결된 계정(Meta, Google, YouTube 및 기타 채널)의 데이터를 해당 계정을 연결한 비즈니스에 서비스를 제공하는 데에만 사용합니다. 데이터를 판매하거나 광고에 사용하지 않으며 모델 학습에도 쓰지 않습니다.",
    control:
      "언제든 연동을 해제하거나 삭제를 요청하거나 계정 전체를 ZIP으로 내보낼 수 있습니다. 자세한 내용은 {privacy}, {terms}, {deletion} 안내를 확인하세요.",
    privacy: "개인정보처리방침",
    terms: "서비스 약관",
    deletion: "데이터 삭제",
    items: [
      {
        title: "WhatsApp 설문과 Flows",
        text: "퍼널, 응답 시간, 질문 교차 분석을 내보낼 수 있습니다.",
      },
      {
        title: "보고서와 비용 관리",
        text: "받은편지함별 지표와 AI 및 WhatsApp 월간 한도.",
      },
      {
        title: "데이터는 여러분의 것",
        text: "스프레드시트와 첨부 파일이 담긴 ZIP 내보내기.",
      },
    ],
  },
  about: {
    title: "회사 소개",
    text: "AloStudio를 만드는 사람들입니다. 카드를 잡아 던져 보거나 탭해서 뒤집어 보세요.",
    card: "팀 카드 {n}",
  },
  faq: {
    title: "시작하기 전에 자주 묻는 질문",
    items: [
      {
        q: "휴대폰 앱을 그대로 쓰면서 현재 WhatsApp Business를 연결할 수 있나요?",
        a: "네. AloStudio는 QR 공존 방식의 WhatsApp Cloud API를 지원합니다. Meta의 안내에 따라 번호를 연결하면 연락처와 최대 6개월의 기록을 가져오고, AloStudio와 휴대폰 양쪽에서 답장할 수 있습니다(Meta 규정에 따라 그룹과 사라지는 메시지는 제외되며, 최소 14일마다 모바일 앱을 열어야 합니다).",
      },
      {
        q: "30일 체험은 어떻게 진행되며, 취소하면 어떻게 되나요?",
        a: "Basic과 Pro 요금제에는 30일 무료 체험이 포함됩니다(계정당 1회). Max는 체험 없이 시작합니다. 취소하거나 갱신 결제가 실패해도(7일의 유예 기간 제공) 대화, 연락처, 파일은 삭제되지 않으며, 설정 → 데이터 내보내기에서 언제든 전체 ZIP을 받을 수 있습니다.",
      },
      {
        q: "요금제마다 사용자가 몇 명 포함되나요?",
        a: "Basic, Pro, Max에는 각각 사용자 5명이 포함됩니다(관리자와 상담원, 대기 중인 초대 포함). 봇, AI, API 또는 MCP 토큰은 자리를 차지하지 않습니다. 팀이 5명을 넘으면 월 단위로 사용자를 추가할 수 있습니다.",
      },
      {
        q: "AI와 WhatsApp 메시지 요금은 어떻게 청구되나요?",
        a: "요금제마다 매월 AI 크레딧이 포함됩니다(Basic 4,000, Pro 12,000, Max 30,000, 무료 체험 중에는 2,000). 더 필요하면 만료되지 않는 AI 크레딧을 USD 5부터 충전할 수 있습니다. WhatsApp 메시지 비용은 본인의 결제 수단으로 Meta에 직접 결제합니다. AloStudio는 이 비용을 대신 내거나 청구하지 않으며, 비용 화면에 예상 지출을 보여 줍니다. Meta는 전달된 템플릿에 요금을 부과합니다. 일반 답장은 번호별로 월 1,000건까지 무료이고, 그 이후에는 요금이 부과됩니다.",
      },
      {
        q: "Claude, ChatGPT 또는 다른 어시스턴트를 내 계정에 연결할 수 있나요?",
        a: "네. “내 에이전트 연결” 커넥터(MCP 서버와 OAuth 2.0)를 사용하면 설정 → OAuth 앱에서 내 사용자로 접근을 승인하거나, 설정 → API 및 MCP에서 서버 토큰을 만들어 n8n 같은 도구와 연동할 수 있습니다.",
      },
      {
        q: "AloStudio는 내 계정과 고객의 데이터를 어떻게 사용하나요?",
        a: "데이터는 이를 연결한 계정의 화면을 운영하는 데에만 사용됩니다. AloStudio는 데이터를 판매하지 않고, 광고에 이용하지 않으며, 여러분이나 고객의 정보로 인공지능 모델을 학습시키지 않습니다.",
      },
    ],
  },
  closing: {
    title: "고객 응대와 소셜 미디어를 한 화면에서 정리하세요",
    text: "계정을 만들고, 팀을 초대하고, 몇 분 만에 채널을 연결하세요.",
    plans: "요금제 및 가격 보기",
  },
  plans: {
    metaChannels:
      "Meta(WhatsApp, Instagram, Facebook, Threads) + 이메일, 웹 채팅, API",
    allChannels:
      "모든 채널과 네트워크(Meta, 이메일, 웹 채팅, API, Telegram, SMS, YouTube, TikTok, LinkedIn, X, Discord, Slack)",
    users: "사용자 {count}명 포함(관리자 및 상담원)",
    aiCap: "월 AI 크레딧 {count} + 만료되지 않는 충전",
    knowledge:
      "지식 베이스: 문서 {documents}개 · {storage} · 오디오 및 동영상 월 {minutes}분",
    forecasts: "머신러닝 예측(수요, 비용, 게시물 성과)",
    calls: "브라우저 WhatsApp 통화, 녹음, 요약, 음성 AI",
    writingAssist: "AI 작성 도움(수정, 번역, 요약)",
    callsAndForecasts: "WhatsApp 통화와 음성 AI + 머신러닝 예측",
    hasForecasts: "머신러닝 예측 포함",
    extraUser: "추가 사용자 1명당 월 {amount}",
    popular: "가장 인기",
    perMonth: "/ 월",
    trial: "{days}일 무료 체험(AI 크레딧 {count} 포함)",
    noTrial: "무료 체험 없음",
    choose: "{plan} 선택",
  },
  pricingPage: {
    meta: {
      title: "요금 및 요금제 · AloStudio",
      description:
        "사용자 5명, 월간 AI 한도, 만료되지 않는 선불 크레딧, 명확한 지식 베이스 한도를 제공하는 AloStudio의 Basic, Pro, Max 요금제.",
      ogDescription:
        "Basic(월 USD 30), Pro(월 USD 60), Max(월 USD 120) 중에서 선택하세요. 모두 사용자 5명이 포함됩니다.",
    },
    title: "우리 팀에 맞는 요금제를 선택하세요",
    text: "Basic이나 Pro의 30일 무료 체험으로 시작하거나, WhatsApp 통화와 음성 AI가 필요하면 바로 Max로 가세요. 요금제 변경과 취소는 결제 포털에서 언제든 할 수 있습니다.",
    note: "USD 월간 요금제 · 모두 사용자 5명 포함",
    unavailableTitle: "지금은 요금제 정보를 불러올 수 없습니다",
    unavailableText:
      "몇 초 후 새로 고침하거나 {email}(으)로 문의해 주세요.",
    backHome: "홈으로 돌아가기",
    extra: {
      title: "사용자 개별 추가",
      priceLabel: "추가 사용자 1명당 가격",
      unit: "/ 사용자 / 월",
      contact:
        "전용 설치나 처음부터 더 많은 사용자가 필요하신가요? {email}(으)로 문의해 주세요.",
    },
    credits: {
      title: "선불 AI 크레딧",
      text: "한 달 사용량이 요금제의 AI 한도를 넘으면 설정 → 결제에서 {amount}부터 원하는 금액을 충전할 수 있습니다. 잔액은 만료되지 않으며 요금제의 크레딧을 다 쓴 뒤에 사용됩니다.",
      textExpires:
        "한 달 사용량이 요금제의 AI 한도를 넘으면 설정 → 결제에서 {amount}부터 원하는 금액을 충전할 수 있습니다. 잔액에는 만료일이 있으며 요금제의 크레딧을 다 쓴 뒤에 사용됩니다.",
      load: "충전 금액(USD, 세금 별도)",
      credited: "받는 크레딧",
      count: "{count} 크레딧",
      note: "참고로 채팅에서 AI 답변 하나에 보통 1크레딧 미만, AI와의 통화 1분에 약 100크레딧이 듭니다.",
    },
    table: {
      title: "요금제별 포함 내용, 숨은 조건 없이",
      text: "모든 한도는 AloStudio 각 요금제의 실제 설정과 같습니다.",
      concept: "항목",
      price: "월 요금",
      trial: "무료 체험",
      trialDays: "{days}일(AI 크레딧 {count} 포함)",
      noTrial: "체험 없음",
      users: "포함된 사용자",
      usersCount: "{count}명",
      extraUser: "추가 사용자(1명당)",
      inbox: "통합 받은편지함 채널",
      networks: "소셜 게시",
      calls: "WhatsApp 통화 및 음성 AI",
      forecasts: "머신러닝 예측(수요, 비용, 소셜)",
      aiCap: "포함된 월간 AI 한도",
      documents: "지식 베이스 · 문서",
      documentsCount: "최대 {count}개",
      storage: "지식 베이스 · 저장 공간",
      media: "지식 베이스 · 오디오 및 동영상 / 월",
      mediaCount: "{count}분 / 월",
      rest: "CRM, 캠페인, 설문, 양식, MCP, ZIP 내보내기",
      included: "포함",
      notIncluded: "미포함",
    },
    commonTitle: "Basic, Pro, Max에 모두 포함",
    faqTitle: "결제와 요금제에 대한 질문",
    faqs: [
      {
        q: "세금과 청구서는 어떻게 처리되나요?",
        a: "결제는 Merchant of Record인 Polar가 처리합니다. 표시된 가격은 세금을 제외한 USD 기준이며, 결제할 때 Polar가 해당 국가의 세금을 적용하고 결제 포털에서 영수증을 발행합니다.",
      },
      {
        q: "무료 체험은 몇 번 사용할 수 있나요?",
        a: "Basic과 Pro 요금제는 30일 무료 체험을 제공합니다(계정당 1회, Max는 체험 없음). 기간이 끝나기 전에 설정 → 결제에서 언제든 취소할 수 있습니다.",
      },
      {
        q: "갱신 결제가 실패하면 어떻게 되나요?",
        a: "갱신에 실패해도 7일의 유예 기간 동안 계정을 계속 사용할 수 있습니다. 그동안 Polar가 결제를 다시 시도하고, 카드를 업데이트하도록 알려 드립니다. 기간이 지나면 결제가 정리될 때까지 계정이 일시 중지되며 데이터는 삭제되지 않습니다.",
      },
      {
        q: "WhatsApp 메시지 비용이 포함되어 있나요?",
        a: "아니요. WhatsApp 메시지 비용은 본인의 결제 수단으로 Meta에 직접 결제합니다. AloStudio는 이 비용을 대신 내거나 청구하지 않습니다. Meta는 전달된 템플릿에 요금을 부과합니다. 일반 답장은 번호별로 월 1,000건까지 무료이고, 그 이후에는 요금이 부과됩니다. 요금은 받는 사람의 국가와 메시지 유형에 따라 다릅니다. {rates}을 확인하세요. 요금제 한도와 선불 크레딧은 AloStudio 안의 인공지능 사용에만 쓰입니다.",
      },
    ],
    whatsappRates: "Meta 요금",
    ctaTitle: "팀과 함께 AloStudio를 사용해 볼 준비가 되셨나요?",
    ctaText: "계정을 만들고 로그인 후 화면에서 요금제를 선택하세요.",
  },
  catalog: [
    "이메일",
    "웹 채팅",
    "Meta 채널, 이메일, 웹 채팅을 정리하기 위한 요금제",
    "모든 네트워크, 더 많은 AI, 예측, 더 큰 용량",
    "WhatsApp 통화와 음성 AI까지 갖춘 완전한 운영",
    "모든 요금제에는 사용자 5명이 포함됩니다(관리자와 상담원. 봇, AI, MCP 토큰은 자리를 차지하지 않습니다). 팀이 커지면 월 단위로 사용자를 추가할 수 있습니다.",
    "사용자 5명 포함(관리자 및 상담원)",
    "팀, 라벨, 빠른 답장, 비공개 메모를 갖춘 통합 받은편지함",
    "QR 공존, 템플릿, 캠페인, 설문, 양식을 지원하는 WhatsApp Cloud API",
    "완전한 CRM: 연락처, 회사, Google Calendar 연동 예약, 할 일, 영업 기회, 견적서, 수금 관리",
    "채팅 응대 AI와 화면 속 AI 에이전트",
    "고객별, 팀별 권한을 갖춘 지식 베이스(PDF, Office, OCR 이미지, 오디오, 동영상)",
    "MCP와 OAuth 기반 “내 에이전트 연결” 커넥터(Claude, ChatGPT, Codex, Copilot) 및 ZIP 데이터 내보내기",
    "CSV/Excel로 받는 보고서와 월간 한도를 통한 비용 관리",
  ],
};

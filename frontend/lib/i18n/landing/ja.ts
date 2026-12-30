import type { LandingText } from "./es";

export const ja: LandingText = {
  meta: {
    title: "AloStudio · 顧客対応・SNS・CRM・AIをひとつの画面で",
    description:
      "WhatsApp、Instagram、Messenger、メール、Webチャットをひとつの受信トレイに集約。SNSの予約投稿、CRMの管理、ナレッジベースを活用するAIまで、まとめて使えます。",
    ogTitle: "AloStudio · 顧客対応・SNS・CRM・AI",
    ogDescription:
      "WhatsApp Cloud APIの共存に対応した統合受信トレイ、チャットと音声のAI、予約と回収管理を備えたCRM、SNS投稿、アンケート、フォーム、MCPコネクター。",
    twitterDescription:
      "顧客対応、SNS投稿、自社の情報を活用するAIを、ひとつの画面で。",
  },
  chrome: {
    nav: {
      features: "機能",
      how: "使い方",
      pricing: "料金",
      about: "私たちについて",
      faq: "よくある質問",
    },
    navLabel: "メインナビゲーション",
    openMenu: "メニューを開く",
    closeMenu: "メニューを閉じる",
    home: "AloStudio — ホーム",
    login: "ログイン",
    signup: "アカウント作成",
    about:
      "顧客対応、SNS、CRM、AIをひとつの画面にまとめた、チームとビジネスのためのツールです。各ビジネスが接続するのは自社のアカウントのみです。",
    operator: "運営責任者:",
    product: "製品",
    plansAndPricing: "プランと料金",
    legal: "法的情報とデータ",
    legalLabel: "法的情報のリンク",
    privacy: "プライバシーポリシー",
    terms: "利用規約",
    deletion: "データの削除",
    legalNote: "法的情報のページはスペイン語です。",
  },
  hero: {
    text: "AloStudioは、WhatsApp、Instagram、Messenger、メール、Webチャットをひとつの受信トレイにまとめ、SNSの投稿を予約し、自社の実際の資料をもとにチャットや通話に答えるAIを加えます。",
    pricing: "料金を見る",
    note: "BasicとProは30日間無料 · 全プランに5ユーザー込み",
    devices:
      "ノートパソコンとスマートフォンに表示されたAloStudio:会話の受信トレイ、ホーム、CRM",
  },
  highlights: [
    { label: "5ユーザー込み", detail: "Basic・Pro・Maxすべて" },
    { label: "WhatsApp Cloud API", detail: "QRでの共存と通話" },
    { label: "ナレッジベース", detail: "文書・OCR・音声・動画" },
    { label: "MCP・OAuthコネクター", detail: "Claude、ChatGPT、Codexなど" },
  ],
  features: {
    title: "毎日の業務に使える、本物のツール",
    text: "すべてのモジュールが連絡先、履歴、権限を共有するので、チームが5つのタブを行き来する必要はもうありません。",
    modules: "モジュール",
    blocks: {
      bandeja: {
        name: "統合受信トレイ",
        short: "統合受信トレイ",
        title: "すべてのメッセージをひとつの場所に。対応のリズムはそのまま",
        summary:
          "WhatsApp Cloud API(QRでの共存により、スマートフォンのWhatsApp Businessアプリもそのまま使えます)、Instagram、Facebook Messenger、メール、Webチャット、Telegram、SMS、APIが、チーム全員のひとつの受信トレイに届きます。",
        bullets: [
          "チーム、自動割り当て、ラベル、優先度、非公開メモ、クイック返信、終了メモ。",
          "各チャット内での予約メッセージと、画像・動画・文書付きのWhatsAppテンプレート。",
          "Instagramの特別なメッセージ:クイック返信、ボタン、カード、リアクション、ストーリーズへの返信。",
          "文字起こしされたボイスメモや画像内の文字(OCR)も含め、言葉でも意味でも履歴を検索。",
        ],
      },
      ia: {
        name: "AIとナレッジベース",
        short: "AIとナレッジ",
        title: "自社の資料を使ってチャットと通話に対応するAI",
        summary:
          "AIボットは、返信を提案してチームが承認するシャドーモードでも、自動対応でも使えます。返信、予約の受付、CRMへの入力、要約付きの担当者への引き継ぎまで行います。",
        bullets: [
          "ブラウザでのWhatsApp通話(着信と、許可を得た発信)、任意の録音、要約、AI音声エージェント。",
          "アカウントごとのナレッジベース:PDF、Word、PowerPoint、Excel、CSV、HTML、画像(OCR)、音声、動画をアップロード。顧客別・チーム別の権限と、すべての照会の記録付き。",
          "入力中のAIヘルプボタン(修正、トーン変更、短縮、翻訳、会話の要約)と、投稿の作成・予約を行うAIエージェント。",
          "確かな費用管理:各プランにAIの月間上限があり、期限のないプリペイドクレジットを追加できます。",
        ],
      },
      crm: {
        name: "CRM・予約・回収管理",
        short: "CRMと回収管理",
        title: "最初の問い合わせから入金まで、すべての顧客をフォロー",
        summary:
          "チームはツールを切り替えずに同じ連絡先カードで作業できます。チャット履歴、ステージ、商談、見積書、予約、未払いの分割金まで確認できます。",
        bullets: [
          "ステージを設定できる連絡先、保存済みセグメント、会社情報(商号と税務番号)、Metaと同期できる商品カタログ。",
          "ユーザーごとにGoogle Calendarと同期する予約カレンダーと、期限・通知付きのタスク。",
          "ステージ別の商談、印刷またはチャットでPDF送信できる見積書、取引明細付きの回収管理。",
          "MetaのConversions APIで、広告から始まった会話が見込み客や販売につながったことを通知。",
        ],
      },
      redes: {
        name: "SNSの投稿と分析",
        short: "SNS",
        title: "すべてのアカウントで投稿を予約し、成果を測定",
        summary:
          "Facebook、Instagram、Threads、YouTube、TikTok、LinkedIn、X、Telegram、Discord、Slackの、自社のアカウントだけを接続します。",
        bullets: [
          "アカウント全体で共有するメディアライブラリ付きの統合投稿カレンダー。",
          "コメントの管理と返信に加え、Instagram投稿への自動返信も設定可能。",
          "リーチと反応の分析、需要と最適な時間帯の機械学習予測(ProとMax)。",
        ],
      },
      campanas: {
        name: "WhatsAppのキャンペーン・アンケート・フォーム",
        short: "キャンペーンとアンケート",
        title: "WhatsAppのまま大規模に発信し、すべての回答を測定",
        summary:
          "Metaが承認したテンプレートを使い、ラベルや受信トレイごとに一斉配信。番号の品質、1日の配信ペース、連絡先が「BAJA」と送信したときの自動配信停止に対応します。",
        bullets: [
          "ボタンまたはリスト形式のアンケート(選択肢2〜10個)をチャットやキャンペーンで送信。",
          "WhatsAppネイティブのフォーム(Flows)。1ページまたは複数ページ、8種類の質問、プレビュー付き。",
          "連絡先ごとのファネル、回答時間、2つの質問のクロス集計、CSV/Excel出力、エージェントによる分析を備えた統計タブ。",
        ],
      },
      conector: {
        name: "レポート・費用・「自分のエージェントを接続」",
        short: "コネクターとレポート",
        title: "MCPで自分のアシスタントを接続し、データはいつでも持ち出せます",
        summary:
          "AloStudioを画面から使うことも、MCPとOAuth 2.0を通じて自分のユーザーと権限でClaude、ChatGPT、Gemini(Antigravity)、Grok、Codex、Copilotを接続することもできます。自動化用のトークンもあります。",
        bullets: [
          "対応状況、時間、終了理由、ステージのレポートをCSVとExcel(XLSX)でダウンロード。",
          "WhatsAppとAIの費用画面。月間上限を設定でき、80%と100%で通知。",
          "表計算ファイルと添付ファイルを含むアカウント全体のZIP出力。プランを一時停止していても利用できます。",
        ],
      },
    },
  },
  relay: {
    managers: "AloStudioの使い方",
    web: "Web",
    caption:
      "Webから使うことも、自分のエージェントを接続することもできます。エージェントはあなたのユーザーと権限で動きます。",
  },
  carousel: {
    label: "AloStudioが対応するネットワーク",
    role: "カルーセル",
    cardRole: "カード",
    position: "{title}、{count}件中{n}件目",
    email: "メール",
    uses: {
      whatsapp: "チャット、通話、テンプレート、キャンペーン",
      instagram: "メッセージ、コメント、投稿",
      messenger: "ページのメッセージを受信トレイで",
      facebook: "ページの投稿と分析",
      gmail: "受信トレイでのメール、テンプレート付き",
      telegram: "ボットとのチャットとチャンネル投稿",
      threads: "予約投稿と分析",
      tiktok: "動画の予約投稿",
      x: "予約投稿",
      youtube: "動画の予約投稿",
      linkedin: "予約投稿",
      discord: "チャンネルへの予約メッセージ",
      slack: "チャンネルへの予約メッセージ",
    },
  },
  voice: {
    eyebrow: "AI音声エージェント",
    title: "ビジネスの電話に応対するアシスタント",
    text: "お客様からWhatsAppで電話がかかると、音声エージェントが応答し、自然に会話しながら、自社の実際の情報で対応します。最初の挨拶でAIであることを伝えます。",
    items: [
      {
        title: "WhatsAppの通話に応答",
        text: "常時、営業時間外のみ、またはチームの誰も20秒以内に出ないとき。受信トレイごとに選べます。",
      },
      {
        title: "ビジネスを理解",
        text: "「ビジネスについて」に登録した内容、ヘルプセンター、商品、ナレッジベースの資料をもとに答えます。",
      },
      {
        title: "話しながら作業を実行",
        text: "実際に空いている時間に予約を入れ、名前とメールを保存し、商談を作成し、CRMのステージを進めます。すべての操作は会話に記録されます。",
      },
      {
        title: "チームに引き継ぎ",
        text: "お客様が担当者との会話を希望したら、その旨を伝え、誰かが連絡できるよう会話にメモを付けて目印を残します。",
      },
    ],
    live: "WhatsApp通話 · AIが応対中",
    tryIt: "アシスタントを試す",
    tryItHint: "AloStudioについて何でも質問できます。文字で回答し、メールアドレスを確認すると音声でも話せます。",
  },
  how: {
    title: "4つのステップで運用を開始",
    steps: [
      {
        title: "アカウントを作成",
        text: "1分で登録し、メールを確認。どのプランでも、追加費用なしでチームの5人まで参加できます。",
      },
      {
        title: "チャネルを接続",
        text: "WhatsApp Cloud API(新しい番号、または共存用QRの読み取り)、Instagram、Facebook、メール、SNSを接続します。",
      },
      {
        title: "情報を登録",
        text: "文書、価格表、音声、マニュアルをナレッジベースにアップロードし、AIに返信を提案させるか、自動で対応させるかを決めます。",
      },
      {
        title: "対応し、販売し、測定する",
        text: "商談、予約、入金、キャンペーン、レポートを画面で確認。MCPで外部アシスタントを接続することもできます。",
      },
    ],
  },
  pricing: {
    title: "わかりやすい料金、5ユーザー込み",
    text: "BasicまたはProの30日間無料トライアルから始めるか、WhatsApp通話と音声AIが必要ならMaxをお選びください。",
    compare: "プランを詳しく比較",
    fallbackTitle: "すべてのプランと上限を確認",
    fallbackText:
      "Basic、Pro、Maxの内容、追加ユーザー、AIのプリペイドクレジットをご確認ください。",
    fallbackLink: "料金ページへ",
  },
  data: {
    label: "YouTube、Googleとお客様のデータ",
    youtube:
      "チャンネル所有者の許可のもと、AloStudioはビジネスがカレンダーで予約した動画をアップロードし、その動画のコメントを読んで返信し、チャンネルの統計を表示します。ビジネスの明示的な操作なしに動作することはありません。",
    youtubeAssistants:
      "外部アシスタント(Claude、ChatGPTなど)がYouTubeに公開したり、チャンネルのデータを受け取ったりすることはありません。用意した内容は下書きとして残り、どの動画も人がAloStudioで承認します。",
    calendar:
      "Google Calendarを使うと、各ユーザーは設定 → プロフィールから、予約と期限付きタスクを同期できます。",
    title: "データとアクセス管理",
    use: "AloStudioは、接続されたアカウント(Meta、Google、YouTubeなど)のデータを、接続したビジネスへのサービス提供のためだけに使用します。販売も、広告への利用も、モデルの学習も行いません。",
    control:
      "連携の解除、削除の依頼、アカウント全体のZIP出力はいつでも可能です。詳しくは{privacy}、{terms}、{deletion}の案内をご覧ください。",
    privacy: "プライバシーポリシー",
    terms: "利用規約",
    deletion: "データの削除",
    items: [
      {
        title: "WhatsAppのアンケートとFlows",
        text: "ファネル、回答時間、質問のクロス集計を出力できます。",
      },
      {
        title: "レポートと費用管理",
        text: "受信トレイ別の指標と、AI・WhatsAppの月間上限。",
      },
      {
        title: "データはお客様のもの",
        text: "表計算ファイルと添付ファイルを含むZIP出力。",
      },
    ],
  },
  about: {
    title: "私たちについて",
    text: "AloStudioをつくる人たちです。カードをつかんで投げたり、タップして裏返したりしてみてください。",
    card: "チームのカード {n}",
  },
  faq: {
    title: "始める前によくある質問",
    items: [
      {
        q: "スマートフォンのアプリを失わずに、今のWhatsApp Businessを接続できますか?",
        a: "はい。AloStudioはQRによる共存に対応したWhatsApp Cloud APIをサポートしています。Metaの案内に沿って番号を接続すると、連絡先と最大6か月分の履歴が取り込まれ、AloStudioからもスマートフォンからも返信できます(Metaの規則により、グループと消えるメッセージは対象外で、少なくとも14日に1回はモバイルアプリを開く必要があります)。",
      },
      {
        q: "30日間のトライアルの仕組みと、解約した場合について教えてください。",
        a: "BasicとProには30日間の無料トライアルが付きます(1アカウントにつき1回)。Maxにはトライアルがありません。解約した場合や更新の支払いに失敗した場合(7日間の猶予あり)も、会話、連絡先、ファイルは削除されず、設定 → データのエクスポートからいつでも完全なZIPをダウンロードできます。",
      },
      {
        q: "各プランには何ユーザー含まれますか?",
        a: "Basic、Pro、Maxにはそれぞれ5ユーザーが含まれます(管理者と担当者、保留中の招待を含む)。ボット、AI、APIやMCPのトークンは人数に数えません。5ユーザーを超える場合は、月単位でユーザーを追加できます。",
      },
      {
        q: "AIとWhatsAppメッセージの料金はどうなりますか?",
        a: "各プランには毎月のAIクレジットが含まれます(Basicは4,000、Proは12,000、Maxは30,000。無料トライアル中は2,000)。さらに必要な場合は、期限のないAIクレジットをUSD 5から追加できます。WhatsAppメッセージの料金は、ご自身の支払い方法でMetaに直接お支払いいただきます。AloStudioが支払うことも請求することもなく、費用画面に見込み額を表示します。Metaは配信したテンプレートに課金します。通常の返信は番号ごとに月1,000件まで無料で、それを超えた分には課金されます。",
      },
      {
        q: "Claude、ChatGPT、その他のアシスタントを接続できますか?",
        a: "はい。「自分のエージェントを接続」コネクター(MCPサーバーとOAuth 2.0)では、設定 → OAuth アプリで自分のユーザーとしてアクセスを承認するか、設定 → API と MCPでサーバートークンを発行してn8nなどのツールと連携できます。",
      },
      {
        q: "AloStudioは私のアカウントや顧客のデータをどう扱いますか?",
        a: "データは、接続したアカウントの画面を運用するためだけに使用します。AloStudioはデータを販売せず、広告にも利用せず、お客様やその顧客の情報でAIモデルを学習させることもありません。",
      },
    ],
  },
  closing: {
    title: "顧客対応とSNSを、ひとつの画面に",
    text: "アカウントを作成し、チームを招待して、数分でチャネルを接続しましょう。",
    plans: "プランと料金を見る",
  },
  plans: {
    metaChannels:
      "Meta(WhatsApp、Instagram、Facebook、Threads)+ メール、Webチャット、API",
    allChannels:
      "すべてのチャネルとSNS(Meta、メール、Webチャット、API、Telegram、SMS、YouTube、TikTok、LinkedIn、X、Discord、Slack)",
    users: "{count}ユーザー込み(管理者と担当者)",
    aiCap: "AIクレジット 月{count} + 期限のない追加",
    knowledge:
      "ナレッジベース:文書{documents}件 · {storage} · 音声と動画 月{minutes}分",
    forecasts: "機械学習による予測(需要、費用、投稿の成果)",
    calls: "ブラウザでのWhatsApp通話、録音、要約、音声AI",
    writingAssist: "AI文章作成アシスト(修正、翻訳、要約)",
    callsAndForecasts: "WhatsApp通話と音声AI + 機械学習による予測",
    hasForecasts: "機械学習による予測付き",
    extraUser: "追加ユーザー1人あたり月{amount}",
    popular: "一番人気",
    perMonth: "/ 月",
    trial: "{days}日間無料(AIクレジット{count}付き)",
    noTrial: "無料トライアルなし",
    choose: "{plan}を選択",
  },
  pricingPage: {
    meta: {
      title: "料金とプラン · AloStudio",
      description:
        "AloStudioのBasic、Pro、Maxプラン。5ユーザー込み、AIの月間上限、期限のないプリペイドクレジット、明確なナレッジベースの上限。",
      ogDescription:
        "Basic(月USD 30)、Pro(月USD 60)、Max(月USD 120)から選べます。すべて5ユーザー込み。",
    },
    title: "チームに合ったプランを選ぶ",
    text: "BasicまたはProの30日間無料トライアルから始めるか、WhatsApp通話と音声AIが必要ならMaxへ。プランの変更や解約は、支払いポータルからいつでもできます。",
    note: "月額プラン(USD)· すべて5ユーザー込み",
    unavailableTitle: "現在、プランの詳細を読み込めません",
    unavailableText:
      "数秒後に再読み込みするか、{email} までご連絡ください。",
    backHome: "ホームに戻る",
    extra: {
      title: "ユーザーの追加(1人単位)",
      priceLabel: "追加ユーザー1人あたりの料金",
      unit: "/ ユーザー / 月",
      contact:
        "専用環境や、初日から多くのユーザーが必要ですか?{email} までご連絡ください。",
    },
    credits: {
      title: "AIのプリペイドクレジット",
      text: "プランに含まれるAIの上限を超えた月は、設定 → 請求から {amount} 以上の好きな金額を追加できます。残高に期限はなく、プランのクレジットを使い切った後に使われます。",
      textExpires:
        "プランに含まれるAIの上限を超えた月は、設定 → 請求から {amount} 以上の好きな金額を追加できます。残高には期限があり、プランのクレジットを使い切った後に使われます。",
      load: "追加額(USD、税抜)",
      credited: "受け取るクレジット",
      count: "{count} クレジット",
      note: "目安として、チャットでのAIの返信1件で通常1クレジット未満、AIとの通話1分で約100クレジットを使います。",
    },
    table: {
      title: "各プランの内容を、すべて明確に",
      text: "すべての上限は、AloStudioの各プランの実際の設定と一致しています。",
      concept: "項目",
      price: "月額料金",
      trial: "無料トライアル",
      trialDays: "{days}日間(AIクレジット{count}付き)",
      noTrial: "なし",
      users: "含まれるユーザー",
      usersCount: "{count}ユーザー",
      extraUser: "追加ユーザー(1人単位)",
      inbox: "統合受信トレイのチャネル",
      networks: "SNSへの投稿",
      calls: "WhatsApp通話と音声AI",
      forecasts: "機械学習による予測(需要、費用、SNS)",
      aiCap: "含まれるAIの月間上限",
      documents: "ナレッジベース · 文書",
      documentsCount: "最大{count}件",
      storage: "ナレッジベース · 容量",
      media: "ナレッジベース · 音声と動画 / 月",
      mediaCount: "{count}分 / 月",
      rest: "CRM、キャンペーン、アンケート、フォーム、MCP、ZIP出力",
      included: "あり",
      notIncluded: "なし",
    },
    commonTitle: "Basic・Pro・Maxに共通の機能",
    faqTitle: "お支払いとプランに関する質問",
    faqs: [
      {
        q: "税金と請求書はどうなりますか?",
        a: "お支払いはMerchant of RecordであるPolarが処理します。表示価格はUSDの税抜価格です。お支払い時にPolarがお客様の国の税金を適用し、請求ポータルから領収書を発行します。",
      },
      {
        q: "無料トライアルは何回使えますか?",
        a: "BasicとProには30日間の無料トライアルがあります(1アカウントにつき1回。Maxにはありません)。期間が終わる前なら、設定 → 請求からいつでも解約できます。",
      },
      {
        q: "更新の支払いに失敗した場合はどうなりますか?",
        a: "更新に失敗しても、7日間の猶予期間中はアカウントを利用できます。その間にPolarが再請求を行い、カードの更新をお知らせします。期間を過ぎると、お支払いが完了するまでアカウントは一時停止しますが、データは削除されません。",
      },
      {
        q: "WhatsAppメッセージの費用は含まれていますか?",
        a: "いいえ。WhatsAppメッセージの料金は、ご自身の支払い方法でMetaに直接お支払いいただきます。AloStudioが支払うことも請求することもありません。Metaは配信したテンプレートに課金します。通常の返信は番号ごとに月1,000件まで無料で、それを超えた分には課金されます。料金は受信者の国とメッセージの種類によって異なります。詳しくは{rates}をご覧ください。プランの上限とプリペイドクレジットは、AloStudio内のAI利用にのみ使われます。",
      },
    ],
    whatsappRates: "Metaの料金",
    ctaTitle: "チームでAloStudioを試してみませんか?",
    ctaText: "アカウントを作成し、ログイン後の画面でプランを選べます。",
  },
  catalog: [
    "メール",
    "Webチャット",
    "Metaのチャネル、メール、Webチャットの整理に",
    "すべてのSNS、より多くのAI、予測、大きな容量",
    "WhatsApp通話と音声AIまで揃ったフル機能",
    "各プランに5ユーザーが含まれます(管理者と担当者。ボット、AI、MCPトークンは人数に数えません)。チームが大きくなったら、月単位でユーザーを追加できます。",
    "5ユーザー込み(管理者と担当者)",
    "チーム、ラベル、クイック返信、非公開メモを備えた統合受信トレイ",
    "QRでの共存、テンプレート、キャンペーン、アンケート、フォームに対応したWhatsApp Cloud API",
    "フル機能のCRM:連絡先、会社、Google Calendar連携の予約、タスク、商談、見積書、回収管理",
    "チャット対応のAIと画面内のAIエージェント",
    "顧客別・チーム別の権限を備えたナレッジベース(PDF、Office、OCR対応の画像、音声、動画)",
    "MCPとOAuthの「自分のエージェントを接続」コネクター(Claude、ChatGPT、Codex、Copilot)とZIPでのデータ出力",
    "CSV/Excelでダウンロードできるレポートと、月間上限による費用管理",
  ],
};

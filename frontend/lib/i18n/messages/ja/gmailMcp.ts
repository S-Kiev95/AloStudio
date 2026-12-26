import type { gmailMcp as es } from "../es/gmailMcp";
import type { Strings } from "../types";

export const gmailMcp: Strings<typeof es> = {
  title: "エージェント用 Gmail",
  intro: "エージェントが会社の Gmail を検索して読みます。AloStudio を通らなかった古いメールも対象です。チーム全員がエージェントのチャットの Fast モードで使えます。メールを受信トレイに取り込むものではありません。それには Gmail チャネルを使います。",
  connectedAs: "{email} に接続中",
  revoked: "Google がこの接続を受け付けなくなりました。7 日以内に接続し直さないと、接続とそれを使ったチャットは削除されます。",
  notInPlan: "このアカウントではこの機能を使えなくなりました。エージェントは接続を使っていません。接続を解除できます。",
  accessTitle: "できること",
  access: {
    read: "検索と閲覧",
    write: "検索、閲覧、作成",
  },
  accessHint: {
    read: "Gmail の内容は変更できません。",
    write: "下書き、ラベル、メールの送信もできます。変更は必ず先に表示し、依頼した本人が確認した場合だけ実行します。",
  },
  disclosure: "接続すると、オペレーターを含むチーム全員が、エージェントを通じてそのアカウントのすべてのメールを見られるようになります。誰かがエージェントに Gmail のことを頼むたびに、AloStudio がメールを読みます。読んだ内容は、回答のためだけにエージェントの AI である OpenAI に送られます。接続とチャットは暗号化して保存します。接続を解除すると、接続と Gmail を使ったチャットは削除されます。",
  tickBox: "Google の画面で、Gmail の権限のチェックボックスにチェックを入れてください。最初はチェックが入っていません。",
  connect: "同意して Gmail を接続",
  reconnect: "同意して再接続",
  disconnect: "接続を解除",
  disconnectTitle: "Gmail の接続を解除しますか？",
  disconnectConfirm: "エージェントはメールを見られなくなり、メールを使ったエージェントのチャットは、チーム全員の分が削除されます。Gmail の内容は変わりません。",
  connecting: "Gmail を接続しています…",
  back: "AloStudio に戻る",
  problems: {
    unavailable: "このインストールではエージェント用 Gmail が設定されていません。",
    state: "リンクの期限切れか、別の人のリンクです。もう一度お試しください。",
    exchange: "Google が接続を受け付けませんでした。もう一度お試しください。",
    scope: "Google の画面でメールの権限にチェックが入っていませんでした。チェックを入れてもう一度お試しください。",
    no_refresh_token: "Google が継続的なアクセスを許可しませんでした。もう一度お試しください。",
    other_account: "接続中のものとは別の Gmail が選ばれました。変更するには、先に今の接続を解除してください。",
    cancelled: "Google との接続がキャンセルされました。",
    failed: "Google に接続できませんでした。",
  },
};

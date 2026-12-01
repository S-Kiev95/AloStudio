import type { oauth as es } from "../es/oauth";
import type { Strings } from "../types";

export const oauth: Strings<typeof es> = {
  scope: {
    readPosts: "投稿、チャネル、統計の閲覧",
    readConversations: "会話と連絡先の閲覧",
    writePosts: "投稿の予約と削除",
    writeConversations: "会話への返信と整理",
    operateConversations: "受信箱の会話、連絡先、商談、予定への対応",
    adminWrite: "SNS への投稿、キャンペーン作成、商品・ラベルの管理",
  },
  cannotAuthorize: "承認できません",
  invalidRequest: "アプリのリクエストが正しくありません。",
  backToApp: "AloStudio に戻る",
  createdBy: "作成者",
  selfRegistered: "このアプリは自動で登録され、名前もアプリ自身が付けたものです。{host} に見覚えがある場合のみ続けてください。",
  willBeAbleTo: "次のことができるようになります:",
  whichAccount: "どのアカウントですか？",
  roleNotAllowed: "このアカウントでのあなたの権限では、このアクセスを許可できません",
  sendFailed: "回答を送信できませんでした。",
  authorize: "承認",
  wantsAccess: "{app} が AloStudio アカウントへのアクセスを求めています",
  privacyTitle: "データは {app} に送信されます",
  privacyNotice: "このアシスタントが参照するメッセージや連絡先は、ご自身の契約と {app} 提供元のプライバシーポリシーの下で処理されます。個人プランでは会話データの学習利用をオフにしてください。",
  redirectNote: "{host} に移動します。アクセスは 設定 → OAuth アプリ でいつでも取り消せます。",
};

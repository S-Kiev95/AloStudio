import type { settingsMcp as es } from "../es/settingsMcp";
import type { Strings } from "../types";

export const settingsMcp: Strings<typeof es> = {
  rotateConfirm: "トークン「{name}」を再発行しますか？現在のトークンを使っているクライアントはすぐに失敗します。",
  deleteConfirm: "トークン「{name}」を削除しますか？",
  lastUsed: "最終使用 {when}",
  new: "新しいトークン",
  intro: "これらのトークンを使うと、API と MCP サーバー経由でアカウントを自動化し、AI エージェント、n8n、CLI などの外部ツールを AloStudio に接続できます。各トークンは読み取り、書き込み、管理のいずれかの権限でこのアカウントに紐づきます。",
  edit: "トークンを編集",
  loadFailed: "トークンを読み込めませんでした。アカウントは管理者ですか？",
  empty: "トークンはまだありません。",
  rotateFailed: "再発行できませんでした。",
  neverUsed: "未使用",
  saveNow: "今すぐ保存してください",
  shownOnce: "このトークンは一度しか表示されません。紛失した場合は再発行して新しいトークンを生成する必要があります。",
  copied: "コピーしました",
  copy: "コピー",
  holdNamed: "長押しで表示：{label}",
  hideNamed: "隠す：{label}",
  copyFailed: "コピーできませんでした",
  saveFailed: "トークンを保存できませんでした。",
  namePlaceholder: "例: support-agent",
  permissions: "権限",
  generate: "トークンを生成",
  scopes: {
    read: "読み取り",
    operate: "操作",
    write: "書き込み",
    admin: "管理者",
  },
  scopeHints: {
    read: "会話、連絡先、投稿などの読み取りのみ。",
    operate: "会話、メモ、連絡先、請求回収、予定に対応します (投稿やキャンペーンは不可)。",
    write: "作成と変更ができます (返信、ラベル付け、公開)。",
    admin: "管理者と同じフルアクセス。",
  },
  privacyNotice: "トークンを使った参照では、対象のメッセージや連絡先がその外部サービスへ送信されます。必要最小限の権限を選び、不安がある場合は再発行してください。",
};

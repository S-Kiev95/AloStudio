import type { settingsAgents as es } from "../es/settingsAgents";
import type { Strings } from "../types";

export const settingsAgents: Strings<typeof es> = {
  nameEmailRequired: "名前とメールアドレスは必須です。",
  inviteFailed: "招待を送信できませんでした。",
  invite: "オペレーターを招待",
  role: "役割",
  roles: {
    agent: "オペレーター",
    administrator: "管理者",
  },
  inviteNote: "パスワードを設定するためのリンクがメールで届きます。",
  sendInvite: "招待を送信",
  loadFailed: "オペレーターを読み込めませんでした。",
  empty: "このアカウントにはまだオペレーターがいません。",
  roleFailed: "役割を変更できませんでした。",
  removeFromAccount: "アカウントから外す",
  removeConfirm:
    "{name} をアカウントから外しますか？担当していた会話は未割り当てになり、作成した API キーは使えなくなります。",
  removeNamed: "{name} を外す",
  invited: "{email} に招待を送りました。リンクはパスワードの設定後に無効になります。",
};

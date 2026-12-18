import type { dataGraph as es } from "../es/dataGraph";
import type { Strings } from "../types";

export const dataGraph: Strings<typeof es> = {
  title: "関係",
  intro: "アカウント内のつながり：会話、商談、予約、商品、キャンペーン、広告、エージェント。連絡先や会話をタップすると開きます。",
  depthLabel: "範囲",
  depth1: "直接",
  depth2: "2ステップ",
  loadFailed: "関係を読み込めませんでした。",
  empty: "まだ関係はありません。",
  truncated: "表示しきれない関係があります：最初のものを表示しています。",
  graphLabel: "関係の図",
  kinds: {
    contact: "連絡先",
    conversation: "会話",
    product: "商品",
    campaign: "キャンペーン",
    ad: "広告",
    agent: "エージェント",
    opportunity: "商談",
    appointment: "予約",
    company: "会社",
    label: "ラベル",
    post: "投稿",
  },
};

import type { settingsHours as es } from "../es/settingsHours";
import type { Strings } from "../types";

export const settingsHours: Strings<typeof es> = {
  saveFailed: "営業時間を保存できませんでした。",
  loading: "営業時間を読み込み中…",
  loadFailed: "営業時間を読み込めませんでした。",
  weekly: "週間スケジュール",
  useHours: "この受信箱でこの営業時間を使う",
  useHoursHint: "AI はこの時間内でのみ予約を提案し、音声 AI は「営業時間外」の判断と通話のライブ転送に使います。サイトのチャットは、担当者がいないことを知らせます。",
  timezone: "タイムゾーン",
  closed: "休業",
  allDay: "24 時間",
  opens: "開始",
  closes: "終了",
  inboxesLoadFailed: "受信箱を読み込めませんでした。",
  noInboxes: "接続済みの受信箱はまだありません。",
};

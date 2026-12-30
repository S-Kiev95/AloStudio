import type { tour as es } from "../es/tour";
import type { Strings } from "../types";

export const tour: Strings<typeof es> = {
  open: "ツアーを見る",
  step: "{at} / {total}",
  welcome: {
    title: "AloStudio へようこそ",
    titleNamed: "{name}さん、AloStudio へようこそ",
    text: "主な機能の場所を1分でご案内します。後で見る場合は、右上のユーザーメニューからいつでも開けます。",
    start: "見てみる",
    later: "後で",
  },
  menu: "このボタンでメニューが開きます。すべての機能がここにあります。",
  calendar: "SNS への投稿を予約し、公開済みの投稿を確認できます。",
  agent: "会話を探す、投稿を作るなど、やりたいことを普段の言葉で頼めます。何かを変更する前に内容を表示し、確認をお願いします。",
  conversations: "WhatsApp、Instagram、Messenger など、接続したチャネルのメッセージがここに届きます。すべて1か所で返信できます。",
  crm: "連絡先、進行中の商談、タスク、予約のカレンダーです。",
  settings: "チャネルの接続、メンバーの追加、お客様に対応する AI の設定ができます。",
  settingsAgent: "プロフィール、言語、受け取る通知を設定できます。",
  help: "見つからないものがあれば、ここで質問してください。画面の操作をご案内します。",
  ready: {
    title: "主な機能のご案内は以上です",
    connect: "まずはチャネルを接続しましょう。接続するとメッセージが届き始めます。",
    again: "このツアーは、ユーザーメニューからいつでも見直せます。",
    connectButton: "チャネルを接続",
    explore: "自分で見てみる",
  },
  back: "戻る",
  next: "次へ",
  close: "ツアーを終了",
};

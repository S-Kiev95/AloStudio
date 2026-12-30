import type { tour as es } from "../es/tour";
import type { Strings } from "../types";

export const tour: Strings<typeof es> = {
  open: "둘러보기",
  step: "{at} / {total}",
  welcome: {
    title: "AloStudio에 오신 것을 환영합니다",
    titleNamed: "{name}님, AloStudio에 오신 것을 환영합니다",
    text: "주요 기능이 어디에 있는지 1분 안에 알려 드립니다. 나중에 보려면 오른쪽 위 사용자 메뉴에서 언제든지 열 수 있습니다.",
    start: "시작하기",
    later: "나중에",
  },
  menu: "이 버튼을 누르면 모든 기능이 담긴 메뉴가 열립니다.",
  calendar: "소셜 네트워크 게시물을 예약하고 이미 게시된 항목을 확인하세요.",
  agent: "대화를 찾거나 게시물을 만드는 일처럼 원하는 것을 평소 말로 부탁하세요. 무언가를 바꾸기 전에 먼저 보여 주고 확인을 받습니다.",
  conversations: "WhatsApp, Instagram, Messenger 등 연결한 채널의 메시지가 여기로 들어옵니다. 모두 한곳에서 답장하세요.",
  crm: "연락처, 진행 중인 영업, 할 일, 예약 일정을 관리합니다.",
  settings: "채널을 연결하고, 팀원을 추가하고, 고객을 응대하는 AI를 설정하세요.",
  settingsAgent: "내 프로필, 언어, 받을 알림을 설정합니다.",
  help: "찾는 것이 없나요? 여기에 물어보면 화면을 따라 안내해 드립니다.",
  ready: {
    title: "주요 기능을 모두 살펴봤습니다",
    connect: "첫 단계는 채널 연결입니다. 연결하면 메시지가 들어오기 시작합니다.",
    again: "사용자 메뉴에서 언제든지 다시 볼 수 있습니다.",
    connectButton: "채널 연결",
    explore: "직접 둘러보기",
  },
  back: "이전",
  next: "다음",
  close: "둘러보기 종료",
};

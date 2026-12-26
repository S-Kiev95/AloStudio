import type { gmailMcp as es } from "../es/gmailMcp";
import type { Strings } from "../types";

export const gmailMcp: Strings<typeof es> = {
  title: "에이전트용 Gmail",
  intro: "에이전트가 회사 Gmail을 검색하고 읽습니다. AloStudio를 거치지 않은 오래된 메일도 포함됩니다. 팀 전체가 에이전트 채팅의 Fast 모드에서 사용합니다. 메일을 받은편지함으로 가져오지는 않습니다. 그 일은 Gmail 채널이 합니다.",
  connectedAs: "{email}에 연결됨",
  revoked: "Google이 더 이상 이 연결을 허용하지 않습니다. 7일 안에 다시 연결하지 않으면 연결과 이를 사용한 채팅이 삭제됩니다.",
  notInPlan: "이 계정에서는 더 이상 이 기능을 쓸 수 없습니다. 에이전트는 이 연결을 사용하지 않습니다. 연결을 해제할 수 있습니다.",
  accessTitle: "할 수 있는 일",
  access: {
    read: "검색하고 읽기",
    write: "검색하고 읽고 쓰기",
  },
  accessHint: {
    read: "Gmail의 내용을 바꿀 수 없습니다.",
    write: "초안, 라벨, 메일 보내기도 할 수 있습니다. 변경할 때마다 먼저 보여 주고, 요청한 사람이 확인해야만 실행합니다.",
  },
  disclosure: "연결하면 상담원을 포함한 팀 전체가 에이전트를 통해 해당 계정의 모든 메일을 볼 수 있습니다. 누군가 에이전트에게 Gmail 관련 요청을 할 때마다 AloStudio가 메일을 읽습니다. 읽은 내용은 답변을 위해서만 에이전트의 AI인 OpenAI로 전송됩니다. 연결과 채팅은 암호화되어 저장됩니다. 연결을 해제하면 연결과 Gmail을 사용한 채팅이 삭제됩니다.",
  tickBox: "Google 화면에서 Gmail 권한의 체크박스를 선택하세요. 처음에는 선택되어 있지 않습니다.",
  connect: "동의하고 Gmail 연결",
  reconnect: "동의하고 다시 연결",
  disconnect: "연결 해제",
  disconnectTitle: "Gmail 연결을 해제할까요?",
  disconnectConfirm: "에이전트가 더 이상 메일을 볼 수 없고, 메일을 사용한 팀 전체의 에이전트 채팅이 삭제됩니다. Gmail에서는 아무것도 바뀌지 않습니다.",
  connecting: "Gmail을 연결하는 중…",
  back: "AloStudio로 돌아가기",
  problems: {
    unavailable: "이 설치에는 에이전트용 Gmail이 설정되어 있지 않습니다.",
    state: "링크가 만료되었거나 다른 사람의 링크입니다. 다시 시도하세요.",
    exchange: "Google이 연결을 받아들이지 않았습니다. 다시 시도하세요.",
    scope: "Google 화면에서 메일 권한이 선택되지 않았습니다. 권한을 선택하고 다시 시도하세요.",
    no_refresh_token: "Google이 지속적인 접근을 허용하지 않았습니다. 다시 시도하세요.",
    other_account: "연결된 것과 다른 Gmail을 선택했습니다. 바꾸려면 먼저 현재 연결을 해제하세요.",
    cancelled: "Google 연결이 취소되었습니다.",
    failed: "Google에 연결할 수 없습니다.",
  },
};

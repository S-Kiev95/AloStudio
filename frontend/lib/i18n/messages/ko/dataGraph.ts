import type { dataGraph as es } from "../es/dataGraph";
import type { Strings } from "../types";

export const dataGraph: Strings<typeof es> = {
  title: "관계",
  intro: "계정 안에서 연결된 것: 대화, 영업 기회, 예약, 상품, 캠페인, 광고, 상담원. 연락처나 대화를 누르면 열립니다.",
  depthLabel: "범위",
  depth1: "직접",
  depth2: "두 단계",
  loadFailed: "관계를 불러오지 못했습니다.",
  empty: "아직 관계가 없습니다.",
  truncated: "표시할 수 있는 것보다 관계가 많습니다: 처음 것만 보여 줍니다.",
  graphLabel: "관계 그림",
  kinds: {
    contact: "연락처",
    conversation: "대화",
    product: "상품",
    campaign: "캠페인",
    ad: "광고",
    agent: "상담원",
    opportunity: "영업 기회",
    appointment: "예약",
    company: "회사",
    label: "라벨",
    post: "게시물",
  },
};

import type { actions as es } from "../es/actions";
import type { Strings } from "../types";

export const actions: Strings<typeof es> = {
  apply: "적용",
  cancel: "취소",
  selectPlaceholder: "선택…",
  edit: "편집",
  clear: "지우기",
  previous: "이전",
  next: "다음",
  addPlaceholder: "추가…",
  back: "뒤로",
  send: "보내기",
  close: "닫기",
  retry: "다시 시도",
  discard: "버리기",
  yes: "예",
  no: "아니요",
  page: "{n}페이지",
  delete: "삭제",
  closeDialog: "대화상자 닫기",
  deleteFailed: "삭제하지 못했습니다.",
  save: "저장",
  confirm: "확인",
  confirmTitle: "작업 확인",
  holdToConfirm: "버튼을 길게 눌러 확인하세요.",
};

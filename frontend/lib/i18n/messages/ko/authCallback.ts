import type { authCallback as es } from "../es/authCallback";
import type { Strings } from "../types";

export const authCallback: Strings<typeof es> = {
  googleCancelled: "Google 로그인이 취소되었습니다.",
  googleFailed: "Google로 로그인하지 못했습니다.",
  googleTitle: "Google로 로그인",
  signingIn: "로그인하는 중…",
  ssoNoToken: "접속 링크에 토큰이 없습니다.",
  ssoFailed: "로그인하지 못했습니다. 링크가 만료되었을 수 있습니다.",
  ssoTitle: "Postiz에서 접속",
  /** Read by a customer's visitor: neutral, like the chat's texts. */
  chatTitle: "Google로 인증 중",
  chatLost: "이 창을 닫고 채팅에서 다시 시도해 주세요.",
};

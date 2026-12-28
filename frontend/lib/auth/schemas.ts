import { z } from "zod";

import type { MessageKey } from "@/lib/i18n/translate";

// Error messages are message keys: the form shows them with `t()`, in the
// visitor's language. `satisfies` keeps each one a real key.
const V = {
  emailInvalid: "validation.emailInvalid",
  passwordRequired: "validation.passwordRequired",
  confirmPassword: "validation.confirmPassword",
  passwordsDontMatch: "validation.passwordsDontMatch",
} as const satisfies Record<string, MessageKey>;

/** A zod error message as a message key, for `t()`. */
export function errorKey(message: string | undefined): MessageKey {
  return (message ?? V.emailInvalid) as MessageKey;
}

export const loginSchema = z.object({
  email: z.string().email(V.emailInvalid),
  password: z.string().min(1, V.passwordRequired),
});

export type LoginInput = z.infer<typeof loginSchema>;

const S = {
  accountNameRequired: "auth.signup.accountNameRequired",
  fullNameRequired: "auth.signup.fullNameRequired",
  passwordMin: "auth.signup.passwordMin",
} as const satisfies Record<string, MessageKey>;

/** Whether the backend takes it as a new password: 8 characters at least,
 *  and 72 bytes at most (bcrypt), where one with an accent is two. */
export function fitsPassword(value: string): boolean {
  return [...value].length >= 8 && new TextEncoder().encode(value).length <= 72;
}

const newPassword = z.string().refine(fitsPassword, S.passwordMin);

export const signupSchema = z
  .object({
    account_name: z.string().trim().min(1, S.accountNameRequired),
    user_full_name: z.string().trim().min(1, S.fullNameRequired),
    email: z.string().email(V.emailInvalid),
    password: newPassword,
    passwordConfirmation: z.string().min(1, V.confirmPassword),
  })
  .refine((v) => v.password === v.passwordConfirmation, {
    message: V.passwordsDontMatch,
    path: ["passwordConfirmation"],
  });

export type SignupInput = z.infer<typeof signupSchema>;

export const forgotSchema = z.object({
  email: z.string().email(V.emailInvalid),
});

export type ForgotInput = z.infer<typeof forgotSchema>;

export const resetSchema = z
  .object({
    password: newPassword,
    passwordConfirmation: z.string().min(1, V.confirmPassword),
  })
  .refine((v) => v.password === v.passwordConfirmation, {
    message: V.passwordsDontMatch,
    path: ["passwordConfirmation"],
  });

export type ResetInput = z.infer<typeof resetSchema>;

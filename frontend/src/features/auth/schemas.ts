import { z } from "zod";

export const MIN_PASSWORD_LENGTH = 8;

export const newPassword = z
  .string()
  .min(MIN_PASSWORD_LENGTH, `Use at least ${MIN_PASSWORD_LENGTH} characters`)
  .max(200, "Too long");

export const username = z
  .string()
  .trim()
  .min(3, "Use at least 3 characters")
  .max(50, "Too long")
  .regex(/^[A-Za-z0-9._-]+$/, "Use only letters, numbers, dot, dash or underscore (no spaces)");

export const email = z.email("Enter a valid email address");

/** New password + confirmation, used by setup, reset and change-password forms. */
export const passwordPair = {
  password: newPassword,
  confirm: z.string(),
};

export function passwordsMatch(data: { password: string; confirm: string }) {
  return data.password === data.confirm;
}

export const passwordsMatchError = { message: "The two passwords don't match", path: ["confirm"] };

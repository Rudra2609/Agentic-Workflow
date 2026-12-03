/**
 * Password rules shown while the user types (sign-up, reset, change password). The server checks the same rules
 * (`PASSWORD_RULES` in backend/src/hmap/services/accounts/security.py) plus two it can only check itself: not your
 * name or email, and not a common password. Keep both lists in the same order.
 */
export const MIN_PASSWORD = 10;
export const MAX_PASSWORD = 256;

export type PasswordRule = { id: "length" | "max_length" | "special" | "number" | "upper" | "lower"; label: string };

export const PASSWORD_RULES: PasswordRule[] = [
  { id: "length", label: `At least ${MIN_PASSWORD} characters` },
  { id: "max_length", label: `No more than ${MAX_PASSWORD} characters` },
  { id: "special", label: "At least one special character" },
  { id: "number", label: "At least one number" },
  { id: "upper", label: "At least one uppercase letter" },
  { id: "lower", label: "At least one lowercase letter" },
];

/** Same meaning as the server: not a letter, not a digit, not whitespace. */
const isSpecial = (c: string) => !/[\p{L}\p{N}\s]/u.test(c);

export function passwordChecks(password: string): Record<PasswordRule["id"], boolean> {
  const chars = Array.from(password);
  return {
    length: chars.length >= MIN_PASSWORD,
    max_length: chars.length > 0 && chars.length <= MAX_PASSWORD,
    special: chars.some(isSpecial),
    number: chars.some((c) => /\p{Nd}/u.test(c)),
    upper: chars.some((c) => c !== c.toLowerCase() && c === c.toUpperCase()),
    lower: chars.some((c) => c !== c.toUpperCase() && c === c.toLowerCase()),
  };
}

/** The first unmet rule as a sentence for the form error, or null when every rule is met. */
export function firstPasswordProblem(password: string): string | null {
  const ok = passwordChecks(password);
  const missing = PASSWORD_RULES.find((r) => !ok[r.id]);
  if (!missing) return null;
  if (missing.id === "length") return `Use at least ${MIN_PASSWORD} characters.`;
  if (missing.id === "max_length") return `Use at most ${MAX_PASSWORD} characters.`;
  return `Include ${missing.label.replace(/^At least /, "").toLowerCase()}.`;
}

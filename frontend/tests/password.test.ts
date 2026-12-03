/** The live password checklist (src/lib/password.ts) must agree with the server's rules (security.py). */
import { describe, expect, it } from "vitest";

import { PASSWORD_RULES, firstPasswordProblem, passwordChecks } from "@/lib/password";

describe("password rules", () => {
  it("lists the same six rules the server checks", () => {
    expect(PASSWORD_RULES.map((r) => r.id)).toEqual(["length", "max_length", "special", "number", "upper", "lower"]);
  });

  it("accepts a password that meets every rule", () => {
    expect(Object.values(passwordChecks("Blue-otter-lantern-4821")).every(Boolean)).toBe(true);
    expect(firstPasswordProblem("Blue-otter-lantern-4821")).toBeNull();
  });

  it("checks each rule on its own", () => {
    expect(passwordChecks("Abcdefg9!").length).toBe(false);          // 9 characters
    expect(passwordChecks("Abcdefg10!").length).toBe(true);          // exactly 10
    expect(passwordChecks("Ab1!".repeat(64)).max_length).toBe(true); // exactly 256
    expect(passwordChecks("Ab1!".repeat(64) + "e").max_length).toBe(false);
    expect(passwordChecks("Abcdefghij!").number).toBe(false);
    expect(passwordChecks("abcdefgh1!").upper).toBe(false);
    expect(passwordChecks("ABCDEFGH1!").lower).toBe(false);
    expect(passwordChecks("Abcdefgh12").special).toBe(false);
  });

  it("matches the server on edge cases", () => {
    expect(passwordChecks("Blue otter lantern 4821").special).toBe(false);   // a space is not a special character
    const accented = passwordChecks("Éclair-du-matin-7");
    expect(accented.upper && accented.lower && accented.special && accented.number).toBe(true);
    expect(passwordChecks("").max_length).toBe(false);                       // nothing typed: nothing met
  });

  it("explains the first missing rule", () => {
    expect(firstPasswordProblem("short")).toBe("Use at least 10 characters.");
    expect(firstPasswordProblem("abcdefghij")).toBe("Include one special character.");
    expect(firstPasswordProblem("abcdefghi!")).toBe("Include one number.");
    expect(firstPasswordProblem("abcdefgh1!")).toBe("Include one uppercase letter.");
    expect(firstPasswordProblem("ABCDEFGH1!")).toBe("Include one lowercase letter.");
  });
});

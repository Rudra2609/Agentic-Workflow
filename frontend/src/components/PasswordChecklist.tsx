"use client";

/** Live "Password requirements" card under a new-password field: one row per rule, a progress bar and a status. */
import { PASSWORD_RULES, passwordChecks } from "@/lib/password";

import { cx } from "./ui";

function Mark({ met }: { met: boolean }) {
  return met ? (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="size-[18px] shrink-0 text-success">
      <circle cx="10" cy="10" r="8.5" fill="currentColor" />
      <path d="M6.2 10.3l2.4 2.4 5.2-5.4" fill="none" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ) : (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="size-[18px] shrink-0 text-muted">
      <circle cx="10" cy="10" r="7.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}

export function PasswordChecklist({ password, id }: { password: string; id?: string }) {
  const ok = passwordChecks(password);
  const met = PASSWORD_RULES.filter((r) => ok[r.id]).length;
  const total = PASSWORD_RULES.length;
  const status = !password ? "Not set" : met === total ? "Strong" : met >= total - 2 ? "Almost there" : "Weak";
  const barColor = met === total ? "bg-success" : met >= total - 2 ? "bg-warning" : "bg-danger";
  return (
    <div id={id} className="rounded-lg border border-line bg-surface-2 p-4" aria-live="polite">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold">Password requirements</p>
        <p className="text-sm font-medium text-fg-2">{status}</p>
      </div>
      <div
        className="mt-3 h-1.5 overflow-hidden rounded-full bg-line"
        role="progressbar"
        aria-label="Password requirements met"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={password ? met : 0}
      >
        <div className={cx("h-full rounded-full transition-all", barColor)} style={{ width: `${password ? (met / total) * 100 : 0}%` }} />
      </div>
      <ul className="mt-3 space-y-2">
        {PASSWORD_RULES.map((rule) => {
          const done = Boolean(password) && ok[rule.id];
          return (
            <li key={rule.id} className={cx("flex items-center gap-2.5 text-sm", done ? "text-fg" : "text-fg-2")}>
              <Mark met={done} />
              <span>
                {rule.label}
                <span className="sr-only">{done ? " (met)" : " (not met)"}</span>
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-xs text-muted">It also can&apos;t contain your name or email, or be a very common password.</p>
    </div>
  );
}

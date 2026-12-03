/**
 * Help: getting started, account and passwords, FAQ and troubleshooting, and a glossary of states. Public (no sign-in
 * needed), so people can read the password rules before creating an account. State and role names come from
 * lib/plain.ts, the same text the dashboard shows.
 */
import Link from "next/link";
import type { ReactNode } from "react";

import { HmapMark } from "@/components/AppShell";
import { PASSWORD_RULES } from "@/lib/password";
import { PROJECT_STATE_TEXT, ROLES, TASK_STATE_TEXT } from "@/lib/plain";

const SECTIONS = [
  { id: "getting-started", title: "Getting started" },
  { id: "account", title: "Account and passwords" },
  { id: "faq", title: "FAQ and troubleshooting" },
  { id: "glossary", title: "What the states mean" },
] as const;

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-6">
      <h2 id={`${id}-title`} className="text-xl font-semibold tracking-tight">
        {title}
      </h2>
      <div className="mt-4 space-y-4 text-[0.9375rem] leading-relaxed text-fg-2">{children}</div>
    </section>
  );
}

function Qa({ q, children }: { q: string; children: ReactNode }) {
  return (
    <details className="group rounded-lg border border-line bg-surface px-4 py-3 open:bg-surface-2">
      <summary className="cursor-pointer list-none font-medium text-fg marker:hidden">
        <span className="mr-2 inline-block text-muted transition-transform group-open:rotate-90" aria-hidden="true">
          ›
        </span>
        {q}
      </summary>
      <div className="mt-2 space-y-2 pl-5 text-sm">{children}</div>
    </details>
  );
}

function StateTable({ rows }: { rows: [string, { label: string; explain: string }][] }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-line">
      <table className="w-full min-w-[28rem] text-left text-sm">
        <thead className="bg-surface-2 text-xs text-muted">
          <tr>
            <th className="px-3 py-2 font-medium">Shown as</th>
            <th className="px-3 py-2 font-medium">What it means</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([key, t]) => (
            <tr key={key} className="border-t border-line align-top">
              <td className="px-3 py-2 font-medium whitespace-nowrap text-fg">{t.label}</td>
              <td className="px-3 py-2">{t.explain}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function HelpView() {
  const projectStates = Object.entries(PROJECT_STATE_TEXT);
  const taskStates = Object.entries(TASK_STATE_TEXT);
  // one card per role name (several capabilities can share a role, e.g. writing and revising code)
  const roles = [...new Map(Object.entries(ROLES).filter(([cap]) => cap !== "echo").map(([, r]) => [r.name, r])).values()];
  return (
    <div className="min-h-screen bg-canvas">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2" aria-label="hmap home">
            <HmapMark className="size-7" />
            <span className="font-display text-lg font-semibold tracking-tight">hmap</span>
            <span className="text-sm text-muted">Help</span>
          </Link>
          <Link href="/" className="text-sm font-medium text-accent-ink hover:underline">
            Back to your workspace
          </Link>
        </div>
      </header>

      <main id="main" className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
        <h1 className="text-3xl font-bold tracking-tight">How to use hmap</h1>
        <p className="mt-2 max-w-[60ch] text-fg-2">
          You give hmap a goal or a project brief. A manager agent turns it into a plan, and a team of AI agents carries it
          out: reading the brief, researching, writing and testing code, writing documentation and checking the result
          against your requirements.
        </p>

        <nav aria-label="On this page" className="mt-8 rounded-lg border border-line bg-surface p-4">
          <p className="text-xs font-medium text-muted">On this page</p>
          <ol className="mt-2 grid gap-1.5 text-sm sm:grid-cols-2">
            {SECTIONS.map((s, i) => (
              <li key={s.id}>
                <a href={`#${s.id}`} className="text-accent-ink hover:underline">
                  {i + 1}. {s.title}
                </a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="mt-12 space-y-14">
          <Section id="getting-started" title="1. Getting started">
            <ol className="list-decimal space-y-3 pl-5">
              <li>
                <strong className="text-fg">Create an account</strong> with your name, your <code>@dau.ac.in</code> email
                address and a password (see <a href="#account" className="text-accent-ink hover:underline">password rules</a>).
              </li>
              <li>
                <strong className="text-fg">Start a project.</strong> On <em>My projects</em>, type your goal in plain
                language, or upload your brief: PDF, Word (DOCX), text, Markdown or images. You can upload up to 20 files
                (25&nbsp;MB each), including whole folders.
              </li>
              <li>
                <strong className="text-fg">Check what it understood.</strong> The <em>Requirements</em> tab lists the
                requirements, constraints and deliverables it found, each linked to where it came from in your document.
                You can edit them.
              </li>
              <li>
                <strong className="text-fg">Approve the plan.</strong> The plan is shown as steps with their order.
                Nothing runs until you approve it. You can also reject it with a comment, and it will be revised.
              </li>
              <li>
                <strong className="text-fg">Follow the work.</strong> Each step shows its state, and the activity feed
                explains what happened in plain sentences. Press <em>Stop</em> at any time, or send a change request;
                finished steps are kept.
              </li>
              <li>
                <strong className="text-fg">Get the result.</strong> When the whole run has finished, the reviewer marks
                each requirement as passed, partly met or failed, with evidence. Use <em>Download submission</em> to get
                the code and documents as one zip, and <em>Plan document</em> for the plan.
              </li>
            </ol>
          </Section>

          <Section id="account" title="2. Account and passwords">
            <p>A new password must meet all of these:</p>
            <ul className="space-y-1.5">
              {PASSWORD_RULES.map((r) => (
                <li key={r.id} className="flex items-center gap-2">
                  <span aria-hidden="true" className="inline-block size-1.5 rounded-full bg-accent" />
                  {r.label}
                </li>
              ))}
            </ul>
            <p>
              It also can&apos;t contain your name or the first part of your email address, and very common passwords
              (like <code>Password123!</code>) are refused. A short phrase with a number and a symbol works well, for
              example <code>Blue-otter-lantern-4821</code> (don&apos;t use this one).
            </p>
            <Qa q="Who can create an account?">
              <p>On the deployed version, only addresses ending in <code>@dau.ac.in</code>. Other addresses are refused.</p>
            </Qa>
            <Qa q="I forgot my password">
              <p>
                Use <em>Forgot password</em> on the sign-in page. A reset link is sent to your email and works once, for
                30 minutes. Choosing a new password signs you out everywhere else. If no email arrives, ask the team
                running the server: it may not be connected to an email service.
              </p>
            </Qa>
            <Qa q="Why was I signed out?">
              <p>
                Changing or resetting your password signs out every other session. Signing out on one device does not
                affect others. If the server restarts, you may need to sign in again.
              </p>
            </Qa>
            <Qa q="Too many sign-in attempts">
              <p>After 10 wrong attempts in 5 minutes, sign-in is paused for a few minutes to stop password guessing.</p>
            </Qa>
            <Qa q="Can other people see my projects?">
              <p>No. Each project belongs to the account that created it; other users can&apos;t open or change it.</p>
            </Qa>
          </Section>

          <Section id="faq" title="3. FAQ and troubleshooting">
            <Qa q="The top bar says “Server: unreachable”">
              <p>
                The dashboard can&apos;t reach the hmap server. It may be restarting or offline. Wait a minute and refresh
                the page; your projects and their progress are kept on the server.
              </p>
            </Qa>
            <Qa q="My project looks stuck">
              <p>
                Some steps (research, coding) make many model calls and can take several minutes. Refresh the page: if the
                step still shows <em>Working</em>, it is still running. If it shows <em>Retrying soon</em>, a model was
                busy and it will try again by itself.
              </p>
            </Qa>
            <Qa q="“The server is busy” when I start a project">
              <p>
                To share the free AI model quota fairly, the server runs at most 3 projects at once and 1 per person, and
                allows 10 runs per person per day. Wait for a running project to finish, or try again later.
              </p>
            </Qa>
            <Qa q="Why does the plan need my approval?">
              <p>
                So that nothing runs, and no model quota is used, until you agree with the plan. You can turn on automatic
                approval for a project if you don&apos;t want to check it each time.
              </p>
            </Qa>
            <Qa q="Which programming languages can it build?">
              <p>
                The coding agent builds <strong className="text-fg">Python</strong> projects. If your brief asks for
                another stack (for example React, Django or a database server), the requested technologies are recorded
                as constraints, but the code is written as a Python prototype.
              </p>
            </Qa>
            <Qa q="The Download submission button is greyed out">
              <p>The zip is offered only after the whole run has finished, so you never get half-finished code.</p>
            </Qa>
            <Qa q="Which file types can I upload?">
              <p>
                PDF, Word (DOCX), plain text, Markdown and images (scanned pages are read with OCR). Up to 20 files, 25&nbsp;MB
                each. Files whose content doesn&apos;t match their type are refused.
              </p>
            </Qa>
          </Section>

          <Section id="glossary" title="4. What the states mean">
            <h3 className="text-base font-semibold text-fg">Project</h3>
            <StateTable rows={projectStates} />
            <h3 className="pt-2 text-base font-semibold text-fg">Step</h3>
            <StateTable rows={taskStates} />
            <h3 className="pt-2 text-base font-semibold text-fg">Your AI team</h3>
            <ul className="grid gap-2 sm:grid-cols-2">
              {roles.map((r) => (
                <li key={r.name} className="rounded-lg border border-line bg-surface px-3 py-2 text-sm">
                  <span className="font-medium text-fg">{r.name}</span> · {r.does}
                </li>
              ))}
            </ul>
          </Section>
        </div>

        <p className="mt-16 border-t border-line pt-6 text-xs text-muted">IT-314 Group 23 · hmap</p>
      </main>
    </div>
  );
}

/** White-box tests for the plain-language layer (src/lib/plain.ts): every event sentence, tone and fallback. */
import { describe, expect, it } from "vitest";

import {
  describeEvent,
  eventTone,
  greeting,
  nameFromGoal,
  projectStateText,
  roleOf,
  taskStateText,
} from "@/lib/plain";
import type { HmapEvent } from "@/lib/types";

const ev = (event_type: string, data: Record<string, unknown> = {}, aggregate_id = "T-1") =>
  ({ event_type, aggregate_id, data }) as unknown as HmapEvent;

describe("roles and states", () => {
  it("maps known capabilities to roles and humanizes unknown ones", () => {
    expect(roleOf("code.implement").name).toBe("Developer");
    expect(roleOf("data.clean")).toEqual({ name: "Data clean", does: "Handles “data.clean” work." });
  });
  it("falls back for unknown states", () => {
    expect(projectStateText("EXECUTING").label).toBe("Working");
    expect(projectStateText("ON_HOLD")).toEqual({ label: "On hold", explain: "", tone: "neutral" });
    expect(taskStateText("DEAD_LETTERED").tone).toBe("danger");
    expect(taskStateText("PAUSED").label).toBe("Paused");
  });
});

describe("describeEvent", () => {
  it.each([
    [ev("project.created", { name: "Chat app" }), "Project “Chat app” was created."],
    [ev("project.created"), "Project “Untitled” was created."],
    [ev("project.ingesting"), "Your AI team started reading the request."],
    [ev("document.uploaded", { source: "goal" }), "Your request was received."],
    [ev("document.uploaded", { files: [{ folder: "a" }, { folder: "b" }, { folder: "a" }] }), "3 documents were added from 2 folders."],
    [ev("document.uploaded", { files: [{ folder: "a" }, { folder: "a" }] }), "2 documents were added from 1 folder."],
    [ev("document.uploaded", { files: [{}, {}] }), "2 documents were added."],
    [ev("document.uploaded", { filename: "brief.pdf" }), "Document “brief.pdf” was added."],
    [ev("document.uploaded"), "Document “file” was added."],
    [ev("approval.requested"), "Your plan is ready for review."],
    [ev("approval.decided", { auto: true }), "The plan was approved automatically (this project runs without a review step)."],
    [ev("approval.decided", { approved: true }), "You approved the plan."],
    [ev("approval.decided", { approved: false }), "The plan was rejected."],
    [ev("project.executing"), "Work on the plan started."],
    [ev("project.completed"), "All work finished successfully."],
    [ev("project.failed"), "The work could not be completed."],
    [ev("project.cancelled", { reason: "stopped by user" }), "Work was stopped."],
    [ev("project.cancelled", { reason: "out of budget" }), "Work was stopped (out of budget)."],
    [ev("project.updated", { archived: true }), "The project was archived."],
    [ev("project.updated", { archived: false }), "The project was restored."],
    [ev("project.updated", { name: "x" }), "The project was renamed."],
    [ev("project.deleted"), "The project was deleted."],
    [ev("task.started", { capability: "test.run" }), "Tester started."],
    [ev("task.completed"), "A step finished."],
    [ev("task.failed"), "A step could not be completed."],
    [ev("task.dead_lettered"), "A step failed after every retry and needs attention."],
    [ev("task.retrying"), "A step hit a temporary problem and will be retried."],
    [ev("task.blocked"), "A step cannot start because an earlier step did not finish."],
    [ev("task.cancelled"), "A step was stopped."],
    [ev("agent.offline", { capability: "research.run" }), "A team member (Researcher) went offline."],
    [ev("agent.offline"), "A team member (worker) went offline."],
    [ev("agent.recovered"), "A team member is back online."],
  ])("%#: %s", (event, sentence) => {
    expect(describeEvent(event)).toBe(sentence);
  });

  it("uses the step title when the caller knows it and hides low-level events", () => {
    expect(describeEvent(ev("task.completed"), (id) => (id === "T-1" ? "Write the report" : undefined))).toBe(
      "Write the report finished.",
    );
    expect(describeEvent(ev("task.progress"))).toBeNull();
    expect(describeEvent({ event_type: "project.ingesting", aggregate_id: "P" } as unknown as HmapEvent)).toBe(
      "Your AI team started reading the request.",
    );
  });
});

describe("tones, greeting and names", () => {
  it.each([
    ["task.failed", "danger"], ["task.dead_lettered", "danger"], ["agent.offline", "danger"],
    ["approval.requested", "warning"], ["task.retrying", "warning"], ["task.blocked", "warning"],
    ["project.completed", "success"], ["agent.recovered", "success"],
    ["project.cancelled", "muted"], ["project.deleted", "muted"], ["project.created", "neutral"],
  ])("%s -> %s", (type, tone) => {
    expect(eventTone(type)).toBe(tone);
  });

  it("greets by the hour", () => {
    const at = (h: number) => new Date(2026, 10, 27, h);
    expect(greeting(at(3))).toBe("Good evening");
    expect(greeting(at(9))).toBe("Good morning");
    expect(greeting(at(14))).toBe("Good afternoon");
    expect(greeting(at(20))).toBe("Good evening");
    expect(typeof greeting()).toBe("string");
  });

  it("names a project from the goal", () => {
    expect(nameFromGoal("Build a TCP chat app. It needs rooms.")).toBe("Build a TCP chat app");
    expect(nameFromGoal("   ")).toBe("Untitled project");
    expect(nameFromGoal("?!")).toBe("Untitled project");
    const long = nameFromGoal("A".repeat(80));
    expect(long.endsWith("…")).toBe(true);
    expect(long.length).toBe(58);
  });
});

import type { Metadata } from "next";

import { HelpView } from "@/views/HelpView";

export const metadata: Metadata = { title: "Help" };

/** Public: readable before signing in (password rules, sign-up). */
export default function Page() {
  return <HelpView />;
}

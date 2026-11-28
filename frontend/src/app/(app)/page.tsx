import type { Metadata } from "next";
import { Suspense } from "react";

import { WorkspaceView } from "@/views/WorkspaceView";

export const metadata: Metadata = { title: "My projects" };

export default function Home() {
  return (
    <Suspense>
      <WorkspaceView />
    </Suspense>
  );
}

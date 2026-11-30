import type { Metadata } from "next";
import { Suspense } from "react";

import { ProjectDetailView } from "@/views/ProjectDetailView";

export const metadata: Metadata = { title: "Project" };

export default async function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense>
      <ProjectDetailView key={id} projectId={decodeURIComponent(id)} />
    </Suspense>
  );
}

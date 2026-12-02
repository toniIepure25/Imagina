import type { Metadata } from "next";

import ReplayViewer from "@/components/platform/ReplayViewer";

export const metadata: Metadata = {
  title: "IMAGINA replay — event timeline",
  description: "A deterministic state timeline reconstructed from the local append-only event log.",
};

export default async function PlatformReplayPage({
  params,
}: {
  params: Promise<{ sessionId: string }>;
}) {
  const { sessionId } = await params;
  return <ReplayViewer sessionId={sessionId} />;
}

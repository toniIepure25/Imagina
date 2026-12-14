import type { Metadata } from "next";
import PlatformSessionRunner from "@/components/platform/PlatformSessionRunner";

export const metadata: Metadata = {
  title: "IMAGINA session — HYPERION / EIDOLON / HYPNOS",
  description: "One persisted session spanning behavioural practice, a procedural scenario, and guided preparation.",
};

export default async function PlatformSessionPage({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await params;
  return <PlatformSessionRunner key={sessionId} sessionId={sessionId} />;
}

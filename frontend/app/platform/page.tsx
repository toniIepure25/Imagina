import type { Metadata } from "next";
import PlatformHome from "@/components/platform/PlatformHome";

export const metadata: Metadata = {
  title: "IMAGINA — Train your mind. Experience the imagined.",
  description:
    "One local-first session spanning adaptive imagination practice, procedural immersive worlds, and non-clinical guided preparation.",
};

export default function PlatformPage() {
  return <PlatformHome />;
}

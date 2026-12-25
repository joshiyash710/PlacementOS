import { Suspense } from "react";
import type { Metadata } from "next";
import { ProofClient } from "./ProofClient";

// FR-F5 / spec §11.11: public cards must never be indexed by search engines.
export const metadata: Metadata = {
  robots: { index: false, follow: false },
};

export default function ProofCardPage() {
  return (
    <main className="min-h-screen bg-surface">
      <Suspense fallback={null}>
        <ProofClient />
      </Suspense>
    </main>
  );
}

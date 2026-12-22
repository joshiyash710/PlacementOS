"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { fetchPublicCard, type PublicCard } from "@/lib/proofCard";
import { ProofCardPublic } from "@/components/proof/ProofCardPublic";
import { EmptyState, Spinner } from "@/components/ui";

/**
 * Public Proof Card loader (`/proof?id=…`). No login. Static export has no
 * dynamic routes, so the opaque id is a query param (Constitution §3.5). A
 * missing/removed card shows a neutral not-found (no existence leak).
 */
type Phase = "loading" | "ready" | "not-found";

export function ProofClient() {
  const publicId = useSearchParams().get("id");
  const [phase, setPhase] = useState<Phase>("loading");
  const [card, setCard] = useState<PublicCard | null>(null);

  useEffect(() => {
    let active = true;
    if (!publicId) {
      setPhase("not-found");
      return;
    }
    fetchPublicCard(publicId)
      .then((c) => {
        if (active) {
          setCard(c);
          setPhase("ready");
        }
      })
      .catch(() => {
        if (active) setPhase("not-found");
      });
    return () => {
      active = false;
    };
  }, [publicId]);

  if (phase === "loading") return <Spinner label="Loading Proof Card…" />;
  if (phase === "ready" && card) return <ProofCardPublic card={card} />;
  return (
    <EmptyState
      title="Proof Card not found"
      description="This card may have been removed, or the link is incorrect."
    />
  );
}

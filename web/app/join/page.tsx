"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { invite } from "@/lib/supabase";

/** Invite links look like /join#code. The part after # never reaches a server or its logs. */
export default function Join() {
  const router = useRouter();
  useEffect(() => {
    const token = window.location.hash.slice(1);
    if (/^[0-9a-f]{64}$/.test(token)) invite.set(token);
    router.replace("/");
  }, [router]);
  return <main className="account"><p className="muted">Opening your invite.</p></main>;
}

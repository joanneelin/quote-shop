"use client";

import type { Session } from "@supabase/supabase-js";
import { useCallback, useEffect, useState } from "react";
import { invite, supabase } from "@/lib/supabase";
import { LogIn, NewPassword, SetUpShop } from "./Account";
import QuoteApp from "./QuoteApp";

type Member = { role: "owner" | "member" } | null;

/** Decides which screen someone sees: log in, choose a new password, set up a shop, or the app. */
export default function Gate() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [member, setMember] = useState<Member | undefined>(undefined);
  const [recovering, setRecovering] = useState(false);
  const [error, setError] = useState("");
  const userId = session?.user.id;

  useEffect(() => {
    // A failed email link comes back as #error_description=...
    const problem = new URLSearchParams(window.location.hash.slice(1)).get("error_description");
    if (problem) {
      setError("That email link has expired or was already used. Log in, or ask for a new link.");
      window.history.replaceState(null, "", window.location.pathname);
    }
    const { data } = supabase.auth.onAuthStateChange((event, s) => {
      if (event === "PASSWORD_RECOVERY") setRecovering(true);
      if (event === "SIGNED_OUT") setRecovering(false);
      setSession(s);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  const findShop = useCallback(async () => {
    if (!userId) return;
    setError("");
    const { data, error } = await supabase.from("shop_members").select("role").eq("user_id", userId).maybeSingle();
    if (error) return setError("Your shop couldn't be loaded. Check your connection and try again.");
    if (data) invite.clear();
    setMember(data as Member);
  }, [userId]);
  useEffect(() => {
    setMember(undefined);
    findShop();
  }, [findShop]);

  const logOut = () => supabase.auth.signOut({ scope: "local" });

  if (session && member && !recovering) {
    return <QuoteApp key={session.user.id} me={{ id: session.user.id, owner: member.role === "owner" }} onLogOut={logOut} />;
  }
  return (
    <>
      <header className="topbar">
        <div className="brand">QuoteShop</div>
        {session && <button type="button" className="on-bar" onClick={logOut}>Log out</button>}
      </header>
      {error && (
        <div className="error" role="alert"><span>{error}</span>{session && <button type="button" onClick={findShop}>Try again</button>}</div>
      )}
      {session === null && <LogIn />}
      {session && recovering && <NewPassword onDone={() => setRecovering(false)} />}
      {session && !recovering && member === null && <SetUpShop email={session.user.email ?? ""} onDone={findShop} />}
    </>
  );
}

"use client";

import { useEffect, useState } from "react";
import { call } from "@/lib/api";
import { invite, supabase } from "@/lib/supabase";
import { Field } from "./fields";

const MIN_PASSWORD = 8;

/** Runs a form's action once at a time and keeps its error message. */
function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = (action: () => Promise<{ message: string } | null | void>) => async (e?: React.FormEvent) => {
    e?.preventDefault();
    setBusy(true);
    setError("");
    try {
      const problem = await action();
      if (problem) setError(problem.message);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, setError, submit };
}

const Problem = ({ text }: { text: string }) => (text ? <p className="notice" role="alert">{text}</p> : null);

function Password({ label, value, onChange, isNew }: { label: string; value: string; onChange: (v: string) => void; isNew: boolean }) {
  return (
    <Field label={label}>
      {(id) => (
        <input id={id} type="password" required minLength={isNew ? MIN_PASSWORD : undefined} autoComplete={isNew ? "new-password" : "current-password"} value={value} onChange={(e) => onChange(e.target.value)} />
      )}
    </Field>
  );
}

const TEXT = {
  login: { title: "Log in", button: "Log in" },
  signup: { title: "Create your account", button: "Create account" },
  forgot: { title: "Reset your password", button: "Email me a link" },
} as const;

export function LogIn() {
  const [mode, setMode] = useState<keyof typeof TEXT>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [sent, setSent] = useState("");
  const [invited, setInvited] = useState(false);
  const { busy, error, setError, submit } = useAction();
  useEffect(() => {
    if (invite.get()) {
      setInvited(true);
      setMode("signup");
    }
  }, []);

  const go = (m: keyof typeof TEXT) => { setMode(m); setError(""); setSent(""); };
  const onSubmit = submit(async () => {
    const back = window.location.origin;
    if (mode === "login") return (await supabase.auth.signInWithPassword({ email, password })).error;
    if (mode === "forgot") {
      const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: back });
      if (!error) setSent(`If ${email} has an account, a link to choose a new password is on its way.`);
      return error;
    }
    const { data, error } = await supabase.auth.signUp({ email, password, options: { emailRedirectTo: back } });
    if (!error && !data.session) setSent(`Check ${email} for a link to confirm your account. If you already have an account, log in instead.`);
    return error;
  });

  return (
    <main className="account">
      <h1>{TEXT[mode].title}</h1>
      {invited && mode !== "forgot" && !sent && <p>You&rsquo;ve been invited to join a shop. {mode === "signup" ? "Create an account" : "Log in"} to accept.</p>}
      {sent ? <p className="notice" role="status">{sent}</p> : (
        <form onSubmit={onSubmit}>
          <Field label="Email">{(id) => <input id={id} type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
          {mode !== "forgot" && <Password label={mode === "signup" ? `Password (at least ${MIN_PASSWORD} characters)` : "Password"} value={password} onChange={setPassword} isNew={mode === "signup"} />}
          <Problem text={error} />
          <button type="submit" className="primary" disabled={busy}>{TEXT[mode].button}</button>
        </form>
      )}
      <div className="button-row">
        {mode !== "login" && <button type="button" className="link" onClick={() => go("login")}>Log in instead</button>}
        {mode === "login" && <button type="button" className="link" onClick={() => go("signup")}>Create an account</button>}
        {mode === "login" && <button type="button" className="link" onClick={() => go("forgot")}>Forgot password?</button>}
      </div>
    </main>
  );
}

export function NewPassword({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const { busy, error, submit } = useAction();
  const save = submit(async () => {
    const { error } = await supabase.auth.updateUser({ password });
    if (!error) onDone();
    return error;
  });
  return (
    <main className="account">
      <h1>Choose a new password</h1>
      <form onSubmit={save}>
        <Password label={`New password (at least ${MIN_PASSWORD} characters)`} value={password} onChange={setPassword} isNew />
        <Problem text={error} />
        <button type="submit" className="primary" disabled={busy}>Save password</button>
      </form>
    </main>
  );
}

type LocalData = { materials: number; quotes: number };

export function SetUpShop({ email, onDone }: { email: string; onDone: () => void }) {
  const [token, setToken] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [local, setLocal] = useState<LocalData | null>(null);
  const [bring, setBring] = useState(true);
  const [notBrought, setNotBrought] = useState(false);
  const { busy, error, submit } = useAction();
  useEffect(() => {
    setToken(invite.get());
    call<LocalData>("/api/local-data").then(setLocal).catch(() => setLocal(null));
  }, []);
  const hasLocal = local !== null && local.materials + local.quotes > 0;

  const join = submit(async () => {
    const { error } = await supabase.rpc("accept_invite", { token });
    if (!error) onDone();
    return error;
  });
  const create = submit(async () => {
    const { error } = await supabase.rpc("create_shop", { shop_name: name });
    if (error) return error;
    invite.clear();
    try {
      if (hasLocal && bring) await call("/api/local-data", { method: "POST" });
      onDone();
    } catch {
      setNotBrought(true); // the shop itself exists by now
    }
  });

  if (notBrought) {
    return (
      <main className="account">
        <h1>Your shop is ready</h1>
        <p>The settings and quotes saved on this computer couldn&rsquo;t be brought in. They&rsquo;re still safe on this computer.</p>
        <button type="button" className="primary" onClick={onDone}>Continue</button>
      </main>
    );
  }
  if (token) {
    return (
      <main className="account">
        <h1>Join your shop</h1>
        <p>You&rsquo;re logged in as {email}. You&rsquo;ll share its settings and quotes with your coworkers.</p>
        <Problem text={error} />
        <button type="button" className="primary" disabled={busy} onClick={() => join()}>Join shop</button>
        <button type="button" className="link" onClick={() => { invite.clear(); setToken(null); }}>Set up my own shop instead</button>
      </main>
    );
  }
  return (
    <main className="account">
      <h1>Set up your shop</h1>
      <p>Joining a shop that already uses QuoteShop? Ask its owner for an invite link instead.</p>
      <form onSubmit={create}>
        <Field label="Shop name">{(id) => <input id={id} required maxLength={100} autoComplete="organization" value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        {hasLocal && (
          <label className="option">
            <input type="checkbox" checked={bring} onChange={(e) => setBring(e.target.checked)} />
            <span>Bring in what&rsquo;s saved on this computer (materials: {local.materials}, past quotes: {local.quotes})</span>
          </label>
        )}
        <Problem text={error} />
        <button type="submit" className="primary" disabled={busy}>Create shop</button>
      </form>
    </main>
  );
}

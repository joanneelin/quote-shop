"use client";

import { useCallback, useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import Dialog from "./Dialog";
import { Field } from "./fields";

type Member = { user_id: string; email: string; role: "owner" | "member" };

export default function TeamDialog({ me, onClose }: { me: { id: string; owner: boolean }; onClose: () => void }) {
  const [members, setMembers] = useState<Member[]>([]);
  const [link, setLink] = useState("");
  const [copied, setCopied] = useState(false);
  const [removing, setRemoving] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const { data, error } = await supabase.from("shop_members").select("user_id, email, role").order("created_at");
    if (error) setError("Your team couldn't be loaded. Try again.");
    else setMembers(data as Member[]);
  }, []);
  useEffect(() => { load(); }, [load]);

  async function makeLink() {
    setError("");
    const { data, error } = await supabase.rpc("create_invite");
    if (error) return setError(error.message);
    setLink(`${window.location.origin}/join#${data}`);
    setCopied(false);
  }

  async function remove(id: string) {
    setError("");
    const { error } = await supabase.from("shop_members").delete().eq("user_id", id);
    if (error) setError("They couldn't be removed. Try again.");
    setRemoving("");
    load();
  }

  return (
    <Dialog title="Team" onClose={onClose}>
      <p className="muted">Everyone here can see and change this shop&rsquo;s settings and quotes.</p>
      {error && <p className="notice" role="alert">{error}</p>}
      <ul className="people">
        {members.map((m) => (
          <li key={m.user_id}>
            <span>{m.email}{m.user_id === me.id && " (you)"}<span className="hint"> {m.role === "owner" ? "Owner" : "Member"}</span></span>
            {me.owner && m.user_id !== me.id && (removing === m.user_id
              ? <span className="actions"><button type="button" className="primary" onClick={() => remove(m.user_id)}>Yes, remove</button><button type="button" onClick={() => setRemoving("")}>Keep</button></span>
              : <button type="button" onClick={() => setRemoving(m.user_id)}>Remove</button>)}
          </li>
        ))}
      </ul>
      {me.owner ? (
        <>
          {link && (
            <>
              <Field label="Send this link to one coworker">{(id) => <input id={id} readOnly value={link} onFocus={(e) => e.target.select()} />}</Field>
              <p className="hint">It works once, for 7 days. Anyone who has it can join, so send it privately.</p>
            </>
          )}
          <div className="actions">
            {link && <button type="button" className="primary" onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true), () => setCopied(false))}>{copied ? "Copied" : "Copy link"}</button>}
            <button type="button" className={link ? undefined : "primary"} onClick={makeLink}>{link ? "Make another link" : "Invite a coworker"}</button>
          </div>
        </>
      ) : <p className="hint">Only the owner can invite or remove people.</p>}
    </Dialog>
  );
}

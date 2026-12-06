import { useState } from "react";
import { toast } from "sonner";
import { MailCheck, LogOut } from "lucide-react";
import { http, errMsg, useAuth } from "@/lib/api";

const DiscordIcon = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M20.3 4.4A19.8 19.8 0 0 0 15.4 3l-.6 1.3a18.4 18.4 0 0 0-5.6 0L8.6 3a19.7 19.7 0 0 0-4.9 1.4C.6 9 0 13.5.3 18a19.9 19.9 0 0 0 6 3l1.3-2a12.9 12.9 0 0 1-2-1l.5-.4a14.2 14.2 0 0 0 12 0l.5.4-2 1 1.3 2a19.8 19.8 0 0 0 6-3c.5-5.2-.8-9.7-3.6-13.6ZM8.5 15.3c-1.2 0-2.1-1.1-2.1-2.4s.9-2.4 2.1-2.4 2.2 1.1 2.1 2.4c0 1.3-.9 2.4-2.1 2.4Zm7 0c-1.2 0-2.1-1.1-2.1-2.4s.9-2.4 2.1-2.4 2.2 1.1 2.1 2.4c0 1.3-.9 2.4-2.1 2.4Z" /></svg>
);

export const startDiscordConnect = async () => {
  try {
    const r = await http.post("/discord/authorize-url", { redirect_uri: `${window.location.origin}/discord/callback` });
    window.location.href = r.data.url;
  } catch (e) { toast.error(errMsg(e)); }
};

const GateShell = ({ children, testid }) => {
  const { signOut } = useAuth();
  return (
    <div className="min-h-screen grid place-items-center p-6 bg-[#F9F8FF]">
      <div className="taffy-card p-10 max-w-md w-full text-center fade-up" data-testid={testid}>
        {children}
        <button data-testid="gate-signout" onClick={signOut} className="mt-6 text-sm text-[#8A87A1] inline-flex items-center gap-1 hover:text-[#2D2A3E]"><LogOut size={14} /> Sign out</button>
      </div>
    </div>
  );
};

export function VerifyEmailGate() {
  const { user, setUser } = useAuth();
  const [code, setCode] = useState("");
  const verify = async (e) => {
    e.preventDefault();
    try { setUser((await http.post("/auth/verify-email", { code })).data); toast.success("Email verified!"); }
    catch (er) { toast.error(errMsg(er)); }
  };
  const resend = async () => {
    try { await http.post("/auth/resend-code"); toast.success("New code sent"); } catch (er) { toast.error(errMsg(er)); }
  };
  if (!user.email) return (
    <GateShell testid="email-required-gate">
      <MailCheck className="mx-auto text-[#B19CD9]" size={40} />
      <h1 className="font-fredoka text-2xl mt-4">Add an email first</h1>
      <p className="text-sm text-[#5D5A72] mt-2">Staff accounts need a verified email. Ask the owner to add one, or add it in Account settings.</p>
    </GateShell>
  );
  return (
    <GateShell testid="verify-email-gate">
      <MailCheck className="mx-auto text-[#B19CD9]" size={40} />
      <h1 className="font-fredoka text-2xl mt-4">Verify your email</h1>
      <p className="text-sm text-[#5D5A72] mt-2">We sent a 6-digit code to <b>{user.email}</b>. You can't use the dashboard until it's verified.</p>
      <form onSubmit={verify} className="mt-6 space-y-3">
        <input data-testid="verify-code-input" inputMode="numeric" maxLength={6} className="taffy-input text-center text-2xl tracking-[0.5em] font-bold" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
        <button data-testid="verify-code-submit" className="taffy-btn btn-primary w-full justify-center">Verify</button>
      </form>
      <button data-testid="resend-code-btn" onClick={resend} className="mt-3 text-sm text-[#8B6FC6] font-bold">Send a new code</button>
    </GateShell>
  );
}

export function DiscordGate() {
  return (
    <GateShell testid="discord-gate">
      <div className="mx-auto h-16 w-16 rounded-2xl bg-[#5865F2] text-white grid place-items-center"><DiscordIcon /></div>
      <h1 className="font-fredoka text-2xl mt-4">Please connect Discord to view your servers</h1>
      <p className="text-sm text-[#5D5A72] mt-2">We only read your Discord name and avatar. Overseer then shows the servers you share with the bot.</p>
      <button data-testid="connect-discord-btn" onClick={startDiscordConnect} className="taffy-btn w-full justify-center mt-6 text-white" style={{ background: "#5865F2" }}>
        <DiscordIcon /> Connect Discord
      </button>
    </GateShell>
  );
}

import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Heart, Lock, ShieldCheck } from "lucide-react";
import { http, errMsg, useAuth } from "@/lib/api";
import { Field } from "@/components/kit";
import { Footer } from "@/pages/TosPage";

const FLOATERS = [
  ["8%", "14%", 34, "0s"], ["84%", "10%", 26, "1.5s"], ["14%", "78%", 22, "3s"], ["90%", "70%", 38, "0.8s"],
  ["50%", "6%", 18, "2.2s"], ["70%", "88%", 24, "4s"], ["30%", "40%", 14, "2.8s"], ["62%", "34%", 16, "1.1s"],
];

const AuthBackdrop = () => (
  <div aria-hidden className="auth-bg absolute inset-0 overflow-hidden">
    <div className="auth-blob bg-[#FFB5CC] -left-32 -top-32 h-[520px] w-[520px]" />
    <div className="auth-blob bg-[#C9B6FF] -right-40 top-10 h-[600px] w-[600px]" style={{ animationDelay: "-6s" }} />
    <div className="auth-blob bg-[#A8E6CF] left-1/4 -bottom-48 h-[520px] w-[520px]" style={{ animationDelay: "-12s" }} />
    <div className="auth-grid absolute inset-0" />
    {FLOATERS.map(([l, t, s, d], i) => (
      <Heart key={i} size={s} fill="#fff" className="auth-float absolute text-white/80" style={{ left: l, top: t, animationDelay: d }} />
    ))}
    <div className="auth-grain absolute inset-0" />
  </div>
);

export const Shell = ({ children }) => (
  <div className="relative min-h-screen flex flex-col items-center justify-center px-4 py-12">
    <AuthBackdrop />
    <div className="relative w-full max-w-[520px] fade-up" data-testid="auth-shell">
      <div className="flex flex-col items-center text-center mb-7">
        <div className="h-16 w-16 rounded-[22px] bg-white/80 backdrop-blur border-2 border-white grid place-items-center shadow-[0_10px_30px_-10px_rgba(194,64,94,0.5)] rotate-[-6deg]">
          <Heart size={30} className="text-[#C2405E]" fill="#FF8FA3" />
        </div>
        <div className="mt-3 font-fredoka text-3xl font-semibold text-[#2D2A3E]">Overseer</div>
        <p className="text-sm text-[#5D5A72]">Your cozy little mod headquarters</p>
      </div>
      <div className="auth-card">{children}</div>
      <Footer centered />
    </div>
  </div>
);

export const PasswordNote = () => (
  <div data-testid="password-privacy-note" className="flex gap-3 rounded-2xl bg-[#E3F4EC] border-2 border-[#95D5B2] p-4 text-xs text-[#2F7A5C]">
    <ShieldCheck size={28} className="shrink-0" />
    <span>Your password is scrambled (bcrypt hashing) the moment it reaches the server and only the scrambled version is stored. Nobody — not even the owner — can see or recover it; the dashboard has no screen that shows passwords.</span>
  </div>
);

const PwFields = ({ pw, setPw }) => (
  <>
    <Field label="Password (8+ characters)"><input data-testid="password-input" type="password" required className="taffy-input" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} /></Field>
    <Field label="Type it again"><input data-testid="password-confirm-input" type="password" required className="taffy-input" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} /></Field>
  </>
);

export function LoginPage() {
  const { signIn } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ identifier: "", password: "" });
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const r = await http.post("/auth/login", f); await signIn(r.data.token); nav("/"); }
    catch (err) { toast.error(errMsg(err)); }
    setBusy(false);
  };
  return (
    <Shell>
      <form onSubmit={submit} className="taffy-card p-8 space-y-5 fade-up" data-testid="login-form">
        <div className="text-center"><h2 className="font-fredoka text-3xl" data-testid="login-title">Welcome back!</h2><p className="text-sm text-[#8A87A1] mt-1">So happy to see you again — sign in to continue.</p></div>
        <Field label="Username or email"><input data-testid="login-identifier" required className="taffy-input" value={f.identifier} onChange={(e) => setF({ ...f, identifier: e.target.value })} /></Field>
        <Field label="Password"><input data-testid="login-password" type="password" required className="taffy-input" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
        <button data-testid="login-submit" disabled={busy} className="taffy-btn btn-primary w-full justify-center"><Lock size={15} />{busy ? "Signing in…" : "Sign in"}</button>
        <div className="flex justify-between text-sm text-[#8A87A1]">
          <span>No account? <Link to="/register" data-testid="go-register" className="text-[#8B6FC6] font-bold">Create one</Link></span>
          <Link to="/forgot" data-testid="go-forgot" className="text-[#8B6FC6] font-bold">Forgot password?</Link>
        </div>
      </form>
    </Shell>
  );
}

export function RegisterPage() {
  const { signIn } = useAuth();
  const nav = useNavigate();
  const [mode, setMode] = useState("username");
  const [id, setId] = useState("");
  const [pw, setPw] = useState({ a: "", b: "" });
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try {
      const r = await http.post("/auth/register", { [mode]: id, password: pw.a, confirm: pw.b });
      await signIn(r.data.token); nav("/");
    } catch (err) { toast.error(errMsg(err)); }
    setBusy(false);
  };
  return (
    <Shell>
      <form onSubmit={submit} className="taffy-card p-8 space-y-5 fade-up" data-testid="register-form">
        <h2 className="font-fredoka text-3xl">Create an account</h2>
        <div className="flex gap-2">
          {["username", "email"].map((m) => (
            <button type="button" key={m} data-testid={`register-mode-${m}`} onClick={() => setMode(m)}
              className={`taffy-btn flex-1 justify-center ${mode === m ? "btn-pink" : "btn-ghost"}`}>{m === "username" ? "Username" : "Email"}</button>
          ))}
        </div>
        <Field label={mode === "username" ? "Username" : "Email (we'll send a code)"}>
          <input data-testid="register-identifier" required type={mode === "email" ? "email" : "text"} className="taffy-input" value={id} onChange={(e) => setId(e.target.value)} />
        </Field>
        <PwFields pw={pw} setPw={setPw} />
        <PasswordNote />
        <button data-testid="register-submit" disabled={busy} className="taffy-btn btn-primary w-full justify-center">{busy ? "Creating…" : "Create account"}</button>
        <p className="text-sm text-[#8A87A1]">Have an account? <Link to="/login" className="text-[#8B6FC6] font-bold">Sign in</Link></p>
      </form>
    </Shell>
  );
}

export function SetupPage() {
  const { token } = useParams();
  const { signIn } = useAuth();
  const nav = useNavigate();
  const [info, setInfo] = useState(null);
  const [err, setErr] = useState("");
  const [pw, setPw] = useState({ a: "", b: "" });
  useEffect(() => { http.get(`/auth/setup/${token}`).then((r) => setInfo(r.data)).catch((e) => setErr(errMsg(e))); }, [token]);
  const submit = async (e) => {
    e.preventDefault();
    try { const r = await http.post("/auth/setup", { token, password: pw.a, confirm: pw.b, email: pw.email || null }); await signIn(r.data.token); nav("/"); }
    catch (er) { toast.error(errMsg(er)); }
  };
  return (
    <Shell>
      {err ? <div className="taffy-card p-8 text-[#C2405E]" data-testid="setup-error">{err}</div> : !info ? null : (
        <form onSubmit={submit} className="taffy-card p-8 space-y-5 fade-up" data-testid="setup-form">
          <h2 className="font-fredoka text-3xl">Set your password</h2>
          <p className="text-sm text-[#5D5A72]">Your login: <b data-testid="setup-login-name">{info.username}</b> (member account). This link works once and expires 5 minutes after it was made.</p>
          <Field label="Email (optional)" hint="Only for password resets. You can add it later instead.">
            <input data-testid="setup-email" type="email" className="taffy-input" value={pw.email || ""} onChange={(e) => setPw({ ...pw, email: e.target.value })} />
          </Field>
          <PwFields pw={pw} setPw={setPw} />
          <PasswordNote />
          <button data-testid="setup-submit" className="taffy-btn btn-primary w-full justify-center">Save password</button>
        </form>
      )}
    </Shell>
  );
}

export function DiscordCallback() {
  const [sp] = useSearchParams();
  const { setUser } = useAuth();
  const nav = useNavigate();
  const [err, setErr] = useState("");
  const [claim, setClaim] = useState(null);
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const code = sp.get("code");
    if (!code) { setErr(sp.get("error_description") || "Discord connection was cancelled"); return; }
    http.post("/discord/callback", { code, state: sp.get("state"), redirect_uri: `${window.location.origin}/discord/callback` })
      .then((r) => { setUser(r.data); toast.success("Discord connected!"); nav("/"); })
      .catch((e) => { const d = e?.response?.data?.detail; if (d?.claim) setClaim(d); else setErr(errMsg(e)); });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const move = async (e) => {
    e.preventDefault();
    setBusy(true);
    try { const r = await http.post("/discord/claim", { claim: claim.claim, password: pw }); setUser(r.data); toast.success("Discord moved to this account!"); nav("/account"); }
    catch (er) { toast.error(errMsg(er)); }
    setBusy(false);
  };
  if (claim) return (
    <Shell>
      <form onSubmit={move} className="taffy-card p-8 space-y-4 fade-up" data-testid="discord-claim-form">
        <h2 className="font-fredoka text-2xl">Discord is connected somewhere else</h2>
        <p className="text-sm text-[#5D5A72]">{claim.message} It's linked to <b data-testid="discord-claim-masked">{claim.masked}</b>. If that's your account, enter its password to move Discord here.</p>
        <Field label={`Password for ${claim.masked}`}><input data-testid="discord-claim-password" type="password" required className="taffy-input" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <button data-testid="discord-claim-submit" disabled={busy} className="taffy-btn btn-primary w-full justify-center">{busy ? "Moving…" : "Move Discord to this account"}</button>
        <Link to="/account" data-testid="discord-claim-cancel" className="block text-center text-sm text-[#8B6FC6] font-bold">Cancel</Link>
      </form>
    </Shell>
  );
  return <Shell><div className="taffy-card p-8" data-testid="discord-callback">{err ? <span className="text-[#C2405E]">{err} <Link to="/" className="underline">Back</Link></span> : "Connecting Discord…"}</div></Shell>;
}


export function ForgotPage() {
  const [id, setId] = useState("");
  const [sent, setSent] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    try { const r = await http.post("/auth/forgot", { identifier: id }); setSent(r.data.message); } catch (er) { toast.error(errMsg(er)); }
  };
  return (
    <Shell>
      <form onSubmit={submit} className="taffy-card p-8 space-y-5 fade-up" data-testid="forgot-form">
        <h2 className="font-fredoka text-3xl">Reset password</h2>
        <p className="text-sm text-[#5D5A72]">Your account needs an email. We'll send a one-time reset link (valid 1 hour).</p>
        <Field label="Username or email"><input data-testid="forgot-identifier" required className="taffy-input" value={id} onChange={(e) => setId(e.target.value)} /></Field>
        <button data-testid="forgot-submit" className="taffy-btn btn-primary w-full justify-center">Send reset link</button>
        {sent && <p data-testid="forgot-sent" className="text-sm text-[#2F7A5C]">{sent}</p>}
        <Link to="/login" data-testid="forgot-back-link" className="block pt-2 text-center text-sm text-[#8B6FC6] font-bold">Back to sign in</Link>
      </form>
    </Shell>
  );
}

export function ResetPage() {
  const { token } = useParams();
  const nav = useNavigate();
  const [pw, setPw] = useState({ a: "", b: "" });
  const submit = async (e) => {
    e.preventDefault();
    try { await http.post("/auth/reset", { token, password: pw.a, confirm: pw.b }); toast.success("Password changed — sign in now"); nav("/login"); }
    catch (er) { toast.error(errMsg(er)); }
  };
  return (
    <Shell>
      <form onSubmit={submit} className="taffy-card p-8 space-y-5 fade-up" data-testid="reset-form">
        <h2 className="font-fredoka text-3xl">Choose a new password</h2>
        <PwFields pw={pw} setPw={setPw} />
        <PasswordNote />
        <button data-testid="reset-submit" className="taffy-btn btn-primary w-full justify-center">Save new password</button>
      </form>
    </Shell>
  );
}

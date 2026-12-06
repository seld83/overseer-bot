import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";

export const CONTACT = { name: "seld83", id: "1365545417793736807" };

export const Footer = ({ centered }) => (
  <footer data-testid="site-footer" className={`mt-16 py-6 border-t-2 border-[#E8E6F2] text-xs text-[#8A87A1] flex flex-wrap gap-x-4 gap-y-1 ${centered ? "justify-center text-center" : ""}`}>
    <span>© Overseer</span>
    <Link to="/tos" data-testid="footer-tos-link" className="text-[#8B6FC6] font-bold">Terms of Service</Link>
    <Link to="/privacy" data-testid="footer-privacy-link" className="text-[#8B6FC6] font-bold">Privacy Policy</Link>
    <Link to="/stats" data-testid="footer-stats-link" className="text-[#8B6FC6] font-bold">Live stats</Link>
    <span data-testid="footer-contact">Contact me on Discord: <b>{CONTACT.name}</b> (ID {CONTACT.id})</span>
  </footer>
);

export const S = ({ t, children }) => (
  <section className="space-y-2"><h2 className="font-fredoka text-xl">{t}</h2><div className="text-sm text-[#5D5A72] leading-relaxed space-y-2">{children}</div></section>
);

export default function TosPage() {
  return (
    <div className="min-h-screen bg-[#F9F8FF] p-6 sm:p-12">
      <div className="max-w-3xl mx-auto taffy-card p-8 sm:p-12 space-y-6 fade-up" data-testid="tos-page">
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-[#8A87A1]"><ArrowLeft size={15} /> Back</Link>
        <h1 className="font-fredoka text-4xl font-semibold">Terms of Service</h1>
        <p className="text-xs text-[#8A87A1]">Last updated June 2026</p>
        <S t="1. What Overseer is">Overseer is a Discord moderation and community bot with a web dashboard. By adding the bot to a server, creating a dashboard account or connecting Discord, you agree to these terms.</S>
        <S t="2. Approved servers">The bot only works in servers approved by the bot owner (seld83). If it's added to an unapproved server, it stays inactive, messages the server owner, and leaves by itself after 7 days if it isn't approved.</S>
        <S t="3. Accounts">You are responsible for your account and for keeping your password private. Passwords are stored only as secure hashes and are never visible to anyone, including the owner. Staff accounts must verify an email address.</S>
        <S t="4. Data we keep">See the <a href="/privacy" className="text-[#8B6FC6] font-bold">Privacy Policy</a> for exactly what Overseer stores, who can see it and how long it's kept.</S>
        <S t="5. Acceptable use">Don't use Overseer to cause harm, harass or threaten anyone, or to spam. Follow Discord's Terms of Service and Community Guidelines at all times, and don't try to break, overload or misuse the bot or dashboard. Servers or accounts that do may lose access without notice.</S>
        <S t="6. No warranty">Overseer is provided as-is. We do our best to keep it running and accurate, but we're not liable for missed moderation actions, downtime or data loss.</S>
        <S t="7. Changes">These terms may change. Continued use after a change means you accept the new terms.</S>
        <S t="8. Contact">Questions, data removal requests or permission to use the bot: message <b>{CONTACT.name}</b> on Discord (user ID {CONTACT.id}).</S>
        <Footer />
      </div>
    </div>
  );
}

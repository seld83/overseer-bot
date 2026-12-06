import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "@/lib/api";
import Layout from "@/components/Layout";
import ServersPage from "@/pages/ServersPage";
import ServerPage from "@/pages/ServerPage";
import ViewServerPage from "@/pages/ViewServerPage";
import CommunityPage from "@/pages/CommunityPage";
import OwnerPage from "@/pages/OwnerPage";
import AccountPage from "@/pages/AccountPage";
import MyOverseerPage from "@/pages/MyOverseerPage";
import TrialsPage from "@/pages/TrialsPage";
import StatsPage from "@/pages/StatsPage";
import { LoginPage, RegisterPage, SetupPage, DiscordCallback, ForgotPage, ResetPage } from "@/pages/AuthPages";
import { Toaster } from "@/components/ui/sonner";
import TosPage from "@/pages/TosPage";
import PrivacyPage from "@/pages/PrivacyPage";

function Protected() {
  const { user } = useAuth();
  if (user === undefined) return <div className="p-10 font-fredoka text-[#8A87A1]">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return <Layout />;
}

function PublicOnly({ children }) {
  const { user } = useAuth();
  if (user === undefined) return null;
  return user ? <Navigate to="/" replace /> : children;
}

function CallbackRoute() {
  const { user } = useAuth();
  if (user === undefined) return null;
  return user ? <DiscordCallback /> : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
          <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
          <Route path="/setup/:token" element={<SetupPage />} />
          <Route path="/forgot" element={<PublicOnly><ForgotPage /></PublicOnly>} />
          <Route path="/reset/:token" element={<ResetPage />} />
          <Route path="/discord/callback" element={<CallbackRoute />} />
          <Route path="/tos" element={<TosPage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/stats" element={<StatsPage />} />
          <Route element={<Protected />}>
            <Route path="/" element={<ServersPage />} />
            <Route path="/servers/:gid" element={<ServerPage />} />
            <Route path="/view/:gid" element={<ViewServerPage />} />
            <Route path="/community/:gid" element={<CommunityPage />} />
            <Route path="/owner" element={<OwnerPage />} />
            <Route path="/owner/:section" element={<OwnerPage />} />
            <Route path="/team" element={<Navigate to="/owner/logins" replace />} />
            <Route path="/settings" element={<Navigate to="/owner/settings" replace />} />
            <Route path="/account" element={<AccountPage />} />
            <Route path="/me" element={<MyOverseerPage />} />
            <Route path="/trials" element={<TrialsPage />} />
            <Route path="/activity" element={<Navigate to="/owner/activity" replace />} />
            <Route path="/inbox" element={<Navigate to="/owner/inbox" replace />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <Toaster position="top-right" richColors />
      </AuthProvider>
    </BrowserRouter>
  );
}

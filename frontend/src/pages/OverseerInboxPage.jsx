import { Navigate } from "react-router-dom";
import { MessageCircle } from "lucide-react";
import { useApi, useMe } from "@/lib/api";
import { Inbox } from "@/pages/tabs/InboxTab";

export default function OverseerInboxPage() {
  const api = useApi();
  const me = useMe();
  if (me?.role !== "owner") return <Navigate to="/" replace />;
  return (
    <div className="space-y-6" data-testid="overseer-inbox-page">
      <div className="fade-up">
        <p className="label-tiny">Overseer only</p>
        <h1 className="font-fredoka text-4xl font-semibold tracking-tight inline-flex items-center gap-3"><MessageCircle /> Inbox</h1>
        <p className="text-[#8A87A1] mt-1">Replies from server owners you messaged. Start a new one from a server's "Message owner" button.</p>
      </div>
      <Inbox api={api} base="/overseer/inbox" fileBase="/overseer/inbox-file" />
    </div>
  );
}

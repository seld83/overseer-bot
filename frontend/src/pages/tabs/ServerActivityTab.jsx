import { ActivityLog } from "@/pages/ActivityPage";

export default function ServerActivityTab({ api, gid }) {
  return <ActivityLog api={api} base={`/guilds/${gid}/audit`} />;
}

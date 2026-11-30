import { useEffect, useState } from "react";
import { api, type PublicSessionShareResponse } from "@/lib/api";

export function SharedConversationPage({ token }: { token: string }) {
  const [data, setData] = useState<PublicSessionShareResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    api.getPublicSessionShare(token)
      .then((response) => { if (active) setData(response); })
      .catch(() => { if (active) setError("This shared conversation is not available. The link may be turned off."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);

  return (
    <main className="ethos-shared-page" dir="auto">
      <header className="ethos-shared-header">
        <span className="ethos-shared-badge">Shared from Ethos · read only</span>
        {data && <h1>{data.title}</h1>}
      </header>
      {loading && <p className="ethos-shared-status">Loading…</p>}
      {error && <p className="ethos-shared-status" role="alert">{error}</p>}
      {data && data.messages.length === 0 && <p className="ethos-shared-status">This conversation has no messages yet.</p>}
      {data && data.messages.length > 0 && (
        <div className="ethos-shared-stream">
          {data.messages.map((message, index) => (
            <article key={index} className={message.role === "user" ? "ethos-shared-msg is-user" : "ethos-shared-msg is-assistant"}>
              <span className="ethos-shared-role">{message.role === "user" ? "User" : "Ethos"}</span>
              <div className="ethos-shared-text">{message.content}</div>
            </article>
          ))}
        </div>
      )}
    </main>
  );
}

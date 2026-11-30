import { useEffect, useState } from "react";
import { Check, Globe, Info, Link2, Lock, Mail, Share2, X } from "lucide-react";
import { api, ETHOS_BASE_PATH, type SessionShareResponse, type SessionShareVisibility } from "@/lib/api";

type Tab = "share" | "collaborate";

interface Props {
  sessionId: string;
  profile?: string;
  onClose(): void;
}

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function absoluteShareUrl(path: string | null): string {
  if (!path) return "";
  return `${window.location.origin}${ETHOS_BASE_PATH}${path}`;
}

function copyWithFallback(text: string): Promise<boolean> {
  if (navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text).then(() => true, () => false);
  }
  return Promise.resolve(false);
}

export function SessionShareSheet({ sessionId, profile, onClose }: Props) {
  const [tab, setTab] = useState<Tab>("share");
  const [share, setShare] = useState<SessionShareResponse | null>(null);
  const [selected, setSelected] = useState<SessionShareVisibility>("private");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");

  useEffect(() => {
    let active = true;
    api.getSessionShare(sessionId, profile)
      .then((response) => {
        if (!active) return;
        setShare(response);
        setSelected(response.visibility);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load sharing settings.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [sessionId, profile]);

  const shareUrl = absoluteShareUrl(share?.path ?? null);
  const isPublic = share?.visibility === "public" && Boolean(shareUrl);
  const unchanged = share !== null && selected === share.visibility;

  async function copyLink(): Promise<void> {
    if (!shareUrl) return;
    const ok = await copyWithFallback(shareUrl);
    setNotice(ok ? "Link copied." : shareUrl);
  }

  async function shareNow(): Promise<void> {
    if (busy || unchanged) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await api.updateSessionShare(sessionId, selected, profile);
      setShare(response);
      if (response.visibility === "public") {
        const url = absoluteShareUrl(response.path);
        const ok = await copyWithFallback(url);
        setNotice(ok ? "Public link is live and copied." : `Public link is live: ${url}`);
      } else {
        setNotice("Only you can see this conversation.");
      }
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Could not update sharing.");
    } finally {
      setBusy(false);
    }
  }

  async function nativeShare(): Promise<void> {
    if (!shareUrl) return;
    const nav = navigator as Navigator & { share?: (data: ShareData) => Promise<void> };
    if (nav.share) {
      try {
        await nav.share({ title: "Ethos conversation", url: shareUrl });
        return;
      } catch {
        // User cancelled or the platform refused; fall back to copying.
      }
    }
    await copyLink();
  }

  function openExternal(url: string): void {
    window.open(url, "_blank", "noopener,noreferrer");
  }

  const encoded = encodeURIComponent(shareUrl);
  const shareText = encodeURIComponent("Ethos conversation");

  async function invite(): Promise<void> {
    const email = inviteEmail.trim();
    if (!EMAIL_RE.test(email) || busy) {
      setError("Enter a valid email address.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await api.inviteSessionCollaborator(sessionId, email, profile);
      setShare(response);
      setInviteEmail("");
      setInviteOpen(false);
      setNotice("Collaborator added.");
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Could not add collaborator.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ethos-mode-sheet-root ethos-share-root" dir="ltr">
      <button type="button" className="ethos-mode-sheet-backdrop" aria-label="Close share" onClick={onClose} />
      <section className="ethos-mode-sheet ethos-share-sheet" role="dialog" aria-modal="true" aria-labelledby="ethos-share-title">
        <div className="ethos-share-top">
          <button type="button" className="ethos-share-close" onClick={onClose} aria-label="Close">
            <X className="h-5 w-5" />
          </button>
        </div>
        <h2 id="ethos-share-title" className="sr-only">Share conversation</h2>

        <div className="ethos-share-tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === "share"} className={tab === "share" ? "is-active" : ""} onClick={() => setTab("share")}>Share</button>
          <button type="button" role="tab" aria-selected={tab === "collaborate"} className={tab === "collaborate" ? "is-active" : ""} onClick={() => setTab("collaborate")}>Collaborate</button>
        </div>

        {loading ? (
          <p className="ethos-share-status">Loading…</p>
        ) : tab === "share" ? (
          <>
            <div className="ethos-share-options" role="radiogroup" aria-label="Who can view">
              <button type="button" role="radio" aria-checked={selected === "private"} className="ethos-share-option" onClick={() => setSelected("private")}>
                <span className="ethos-share-option-icon"><Lock className="h-5 w-5" /></span>
                <span className="ethos-share-option-copy"><strong>Only me</strong><small>Viewable by yourself only</small></span>
                {selected === "private" && <Check className="h-5 w-5" aria-hidden="true" />}
              </button>
              <button type="button" role="radio" aria-checked={selected === "public"} className="ethos-share-option" onClick={() => setSelected("public")}>
                <span className="ethos-share-option-icon"><Globe className="h-5 w-5" /></span>
                <span className="ethos-share-option-copy"><strong>Public Access</strong><small>Anyone with a link can view</small></span>
                {selected === "public" && <Check className="h-5 w-5" aria-hidden="true" />}
              </button>
            </div>

            <button type="button" className="ethos-share-now" onClick={() => void shareNow()} disabled={busy || unchanged}>
              {busy ? "Saving…" : "Share now"}
            </button>

            <div className="ethos-share-actions" aria-label="Share options">
              <button type="button" onClick={() => void copyLink()} disabled={!isPublic}>
                <span className="ethos-share-action-icon"><Link2 className="h-5 w-5" /></span>Copy link
              </button>
              <button type="button" onClick={() => void nativeShare()} disabled={!isPublic}>
                <span className="ethos-share-action-icon"><Share2 className="h-5 w-5" /></span>Share to...
              </button>
              <button type="button" onClick={() => openExternal(`https://wa.me/?text=${encodeURIComponent(`Ethos conversation ${shareUrl}`)}`)} disabled={!isPublic}>
                <span className="ethos-share-action-icon is-whatsapp">W</span>WhatsApp
              </button>
              <button type="button" onClick={() => openExternal(`https://twitter.com/intent/tweet?url=${encoded}&text=${shareText}`)} disabled={!isPublic}>
                <span className="ethos-share-action-icon is-x">X</span>X
              </button>
              <button type="button" onClick={() => openExternal(`https://www.linkedin.com/sharing/share-offsite/?url=${encoded}`)} disabled={!isPublic}>
                <span className="ethos-share-action-icon is-linkedin">in</span>LinkedIn
              </button>
            </div>
            {!isPublic && <p className="ethos-share-hint">Turn on Public Access and tap Share now to get a link.</p>}
          </>
        ) : (
          <>
            <div className="ethos-share-members">
              <div className="ethos-share-member">
                <span className="ethos-share-avatar">You</span>
                <span className="ethos-share-option-copy"><strong>You</strong><small>Owner</small></span>
              </div>
              {(share?.collaborators ?? []).map((member) => (
                <div className="ethos-share-member" key={member.email}>
                  <span className="ethos-share-avatar"><Mail className="h-4 w-4" /></span>
                  <span className="ethos-share-option-copy"><strong>{member.email}</strong><small>Invited · no edit access yet</small></span>
                </div>
              ))}
            </div>

            {inviteOpen ? (
              <form className="ethos-share-invite" onSubmit={(event) => { event.preventDefault(); void invite(); }}>
                <input type="email" value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} placeholder="name@example.com" aria-label="Collaborator email" autoFocus />
                <button type="submit" disabled={busy}>{busy ? "Adding…" : "Add"}</button>
              </form>
            ) : (
              <button type="button" className="ethos-share-now" onClick={() => setInviteOpen(true)}>Invite collaborator</button>
            )}
            <button type="button" className="ethos-share-secondary" onClick={() => void copyLink()} disabled={!isPublic}>Share invite link</button>
            {!isPublic && <p className="ethos-share-hint">The invite link is the public link. Turn on Public Access in Share first.</p>}
            <p className="ethos-share-hint">Invited people are recorded only. Collaborator editing is not built yet, so they get no extra access.</p>
          </>
        )}

        {error && <p className="ethos-share-error" role="alert">{error}</p>}
        {notice && !error && <p className="ethos-share-notice" role="status">{notice}</p>}
        <p className="ethos-share-footer"><Info className="h-4 w-4" aria-hidden="true" /> Don&apos;t share personal information or third-party content without permission.</p>
      </section>
    </div>
  );
}

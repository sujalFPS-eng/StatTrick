import { useEffect, useState } from "react";
import { call } from "../lib/account";
import { goToGoogle, inAppBrowser, type Way } from "../lib/google";

/** Nothing until the API says Google is set up. */
export default function GoogleButton({ way, onError }: { way: Way; onError: (text: string) => void }) {
  const [client, setClient] = useState<string | null>(null), [busy, setBusy] = useState(false), inside = inAppBrowser(navigator.userAgent);
  useEffect(() => {
    let live = true;
    call<{ client_id: string | null }>("/game/google").then((r) => { if (live) setClient(r.client_id); }).catch(() => undefined);
    const back = (e: PageTransitionEvent) => { if (e.persisted) setBusy(false); };           // Back from Google shows this page as it was left
    addEventListener("pageshow", back);
    return () => { live = false; removeEventListener("pageshow", back); };
  }, []);
  if (!client) return null;
  if (inside) return <p className="small">To use Google, open this page in your normal browser: Google doesn't allow it inside other apps.</p>;
  return (
    <button type="button" className="google-btn" disabled={busy} onClick={() => { setBusy(true); goToGoogle(client, way).catch(() => { setBusy(false); onError("Your browser blocks what Google sign-in needs. Use a name and password instead."); }); }}>
      <svg viewBox="0 0 48 48" width="20" height="20" aria-hidden="true">
        <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
        <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
        <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
        <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
      </svg>
      {way === "in" ? "Continue with Google" : "Connect Google"}
    </button>
  );
}

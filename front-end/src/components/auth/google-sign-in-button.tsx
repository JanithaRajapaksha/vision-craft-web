"use client";

import { useEffect, useRef, useState } from "react";
import { AuthUser, setAuthSession } from "@/lib/auth";

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (config: {
            client_id: string;
            callback: (response: { credential?: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: Record<string, unknown>
          ) => void;
        };
      };
    };
  }
}

interface GoogleSignInButtonProps {
  text?: "signin_with" | "signup_with" | "continue_with";
  onSuccess: (user: AuthUser) => void;
  onError: (message: string) => void;
}

const GSI_SCRIPT_ID = "google-identity-services-script";

export function GoogleSignInButton({
  text = "continue_with",
  onSuccess,
  onError,
}: GoogleSignInButtonProps) {
  const buttonRef = useRef<HTMLDivElement | null>(null);
  const [clientId, setClientId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Fetch runtime client ID from backend (avoids frontend rebuild when GOOGLE_CLIENT_ID is set)
  useEffect(() => {
    let active = true;
    fetch("/api/v1/auth/google/config")
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (active && data?.enabled && data?.client_id) {
          setClientId(data.client_id);
        }
      })
      .catch(() => {
        // Silently hide button if config endpoint is unreachable
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!clientId || !buttonRef.current) return;

    const handleCredential = async (response: { credential?: string }) => {
      if (!response.credential) {
        onError("Google did not return a valid sign-in credential.");
        return;
      }
      setBusy(true);
      try {
        const res = await fetch("/api/v1/auth/google", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ credential: response.credential }),
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || "Google sign-in failed.");
        }
        setAuthSession(data.access_token, data.user);
        onSuccess(data.user);
      } catch (err: any) {
        onError(err.message || "Google sign-in failed. Please try again.");
      } finally {
        setBusy(false);
      }
    };

    const render = () => {
      if (!window.google?.accounts?.id || !buttonRef.current) return;
      buttonRef.current.innerHTML = "";
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: handleCredential,
      });
      window.google.accounts.id.renderButton(buttonRef.current, {
        type: "standard",
        theme: "filled_black",
        size: "large",
        text,
        shape: "rectangular",
        logo_alignment: "left",
        width: 340,
        locale: "en",
      });
    };

    if (window.google?.accounts?.id) {
      render();
      return;
    }

    let script = document.getElementById(GSI_SCRIPT_ID) as HTMLScriptElement | null;
    if (!script) {
      script = document.createElement("script");
      script.id = GSI_SCRIPT_ID;
      script.src = "https://accounts.google.com/gsi/client?hl=en";
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
    script.addEventListener("load", render);
    return () => {
      script?.removeEventListener("load", render);
    };
  }, [clientId, text, onSuccess, onError]);

  if (!clientId) return null;

  return (
    <div className="mb-5">
      <div className="flex justify-center">
        <div
          ref={buttonRef}
          className={busy ? "opacity-50 pointer-events-none" : ""}
        />
      </div>
      <div className="relative my-5">
        <div className="absolute inset-0 flex items-center">
          <div className="w-full border-t border-slate-800" />
        </div>
        <div className="relative flex justify-center text-[11px] uppercase">
          <span className="bg-slate-900 px-3 text-slate-500 font-medium">
            or continue with email
          </span>
        </div>
      </div>
    </div>
  );
}

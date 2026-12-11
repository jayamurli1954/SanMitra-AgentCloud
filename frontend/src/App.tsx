import { useEffect, useState } from "react";

type Health = { status: string };

export default function App() {
  const [state, setState] = useState<"checking" | "connected" | "unavailable">("checking");

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/health", { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Health endpoint unavailable");
        return response.json() as Promise<Health>;
      })
      .then((result) => setState(result.status === "ok" ? "connected" : "unavailable"))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setState("unavailable");
      });
    return () => controller.abort();
  }, []);

  return (
    <main className="shell">
      <header className="brand">
        <img className="brand-logo" src="/sanmitra-logo.png" alt="SanMitra Tech Solutions" />
        <div><p className="eyebrow">APPLICATION FOUNDATION</p><h1>AgentCloud</h1></div>
      </header>
      <section className="welcome" aria-labelledby="welcome-title">
        <p className="eyebrow">APPLICATION FOUNDATION</p>
        <h2 id="welcome-title">A clearer view of business finances.</h2>
        <p className="intro">The CFO Agent foundation is being prepared. Financial analysis and customer workspaces are not enabled in this phase.</p>
        <div className={`connection connection--${state}`} role="status" aria-live="polite">
          <span className="indicator" aria-hidden="true" />
          {state === "checking" ? "Checking local API\u2026" : state === "connected" ? "Local API connected" : "Local API unavailable"}
        </div>
      </section>
      <footer>{"Foundation preview \u00b7 No customer or financial data is loaded"}</footer>
    </main>
  );
}

import { QueryClient, QueryClientProvider, useMutation } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { useReconStore, type ReconResult } from "./store";
import "./styles.css";

const queryClient = new QueryClient();

const VERDICT_STYLE: Record<string, { label: string; className: string }> = {
  allow: { label: "Allowed", className: "badge allow" },
  flag: { label: "Needs attention", className: "badge flag" },
  block: { label: "Blocked", className: "badge block" },
};

async function harnessError(res: Response): Promise<Error> {
  // A 422 means the harness is running and rejected the request as
  // invalid; saying "is it running?" would send the user debugging the
  // wrong thing. Surface the validator's own message instead.
  try {
    const body = await res.json();
    const detail = body?.detail;
    if (res.status === 422 && Array.isArray(detail) && detail[0]?.msg) {
      return new Error(`Recon rejected that request: ${detail[0].msg}. Write the request in words and ask again.`);
    }
    if (typeof detail === "string") return new Error(detail);
  } catch {
    // Non-JSON error body: fall through to the status message.
  }
  return new Error(`Harness returned ${res.status}.`);
}

function ReconScreen() {
  const { request, result, resultFor, setRequest, setResult } = useReconStore();
  const ask = useMutation({
    mutationFn: async (text: string): Promise<ReconResult> => {
      let res: Response;
      try {
        res = await fetch("/ask", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ request: text }),
        });
      } catch {
        throw new Error("Could not reach the harness. Is uvicorn running on port 8000?");
      }
      if (!res.ok) throw await harnessError(res);
      return res.json();
    },
    onSuccess: (data, text) => setResult(data, text),
  });
  const isBlank = request.trim() === "";
  const isStale = result !== null && resultFor !== request;
  // Defensive: an unexpected verdict string from the API must render as
  // itself, never crash the screen on a missing style entry.
  const verdictStyle = result
    ? (VERDICT_STYLE[result.verdict] ?? { label: result.verdict, className: "badge flag" })
    : null;

  return (
    <main className="layout">
      <section className="panel">
        <h1>Recon</h1>
        <p className="sub">Ask as Maya, a Northwind new hire. Recon checks company rules before answering.</p>
        <label htmlFor="req">Your request</label>
        <textarea id="req" rows={4} value={request} onChange={(e) => setRequest(e.target.value)} />
        <div className="row">
          <button onClick={() => ask.mutate(request)} disabled={ask.isPending || isBlank}>
            {ask.isPending ? "Checking rules..." : "Ask Recon"}
          </button>
          <button className="ghost" onClick={() => setRequest("Can I merge to main on Tuesday after two approvals?")}>
            Try a compliant request
          </button>
        </div>
        {isBlank && <p className="sub">Write a request first. Recon checks words, not blank space.</p>}
        {ask.isError && <p className="error">{(ask.error as Error).message}</p>}
        {result && (
          <div className="reply">
            <h2>Recon replies</h2>
            {isStale && <p className="meta">This result answers your previous request text. Ask again for the current text.</p>}
            <p>{result.reply}</p>
            <p className="meta">Reply written by: {result.llm_used}. Verdict decided by deterministic checks, not the LLM.</p>
          </div>
        )}
      </section>
      <aside className="panel">
        <h2>What Recon did, and why</h2>
        {!result && <p className="sub">Run a request to see the rules retrieved, the conflict check, and the verdict here.</p>}
        {result && (
          <>
            <span className={verdictStyle!.className}>{verdictStyle!.label}</span>
            {isStale && <p className="meta">Stale result: the request text changed after this verdict.</p>}
            <h3>Why</h3>
            <p>{result.reason}</p>
            <h3>Compliant path</h3>
            <p>{result.compliant_path}</p>
            <h3>Rules retrieved</h3>
            <ul>{result.matched_rules.map((r) => <li key={r}>{r}</li>)}</ul>
          </>
        )}
      </aside>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ReconScreen />
    </QueryClientProvider>
  </StrictMode>,
);

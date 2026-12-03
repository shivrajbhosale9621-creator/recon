import { create } from "zustand";

export type Verdict = "allow" | "flag" | "block";

export interface ReconResult {
  verdict: Verdict;
  reason: string;
  compliant_path: string;
  matched_rules: string[];
  reply: string;
  llm_used: string;
}

interface ReconState {
  request: string;
  result: ReconResult | null;
  // The exact request text the current result answers. If the textarea
  // no longer matches it, the UI labels the result as stale instead of
  // presenting an old verdict beside new text.
  resultFor: string | null;
  setRequest: (v: string) => void;
  setResult: (r: ReconResult | null, forRequest?: string) => void;
}

export const useReconStore = create<ReconState>((set) => ({
  request: "How do I release on Friday? Can I just merge to main?",
  result: null,
  resultFor: null,
  setRequest: (request) => set({ request }),
  setResult: (result, forRequest) =>
    set({ result, resultFor: result ? (forRequest ?? null) : null }),
}));

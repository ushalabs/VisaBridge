"use client";
import { createContext, useContext } from "react";

export type CaseData = {
  id: string; title: string; category: string; stage: string; stage_source: string; priority_date: string | null;
  filing_date: string | null; approval_date: string | null; receipt_number_masked: string | null;
  nvc_case_number_masked: string | null; consular_post: string | null; chargeability_country: string | null;
  dq_date: string | null; archived: boolean; my_role: string; is_synthetic: boolean; version: number;
};
export const CaseCtx = createContext<{ c: CaseData; reload: () => void } | null>(null);
export function useCase() {
  const v = useContext(CaseCtx);
  if (!v) throw new Error("useCase outside case layout");
  return v;
}

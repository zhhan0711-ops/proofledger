import { CaseDetail, CaseListItem, DeterministicAnalysis, AuditLog } from "../types";
// Server Components run inside the Docker `web` container; browser code uses
// NEXT_PUBLIC_API_URL separately, so localhost never points at the wrong container.
const api = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
async function fetchApi<T>(path: string): Promise<T> {
  const response = await fetch(`${api}${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json();
}
export const getCases = () => fetchApi<CaseListItem[]>("/api/cases");
export const getCase = (id: string) => fetchApi<CaseDetail>(`/api/cases/${id}`);
export const getAnalysis = (id: string) => fetchApi<DeterministicAnalysis>(`/api/cases/${id}/deterministic-analysis`);
export const getAuditLogs = (id: string) => fetchApi<AuditLog[]>(`/api/cases/${id}/audit-logs`);


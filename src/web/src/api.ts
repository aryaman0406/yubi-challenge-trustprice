import type {
  BatchResponse,
  BondsListResponse,
  HealthResponse,
  ModelHealthResponse,
  StressResponse,
  ValuationPassport,
} from "./types";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const text = await res.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = null;
  }

  if (!res.ok) {
    const detail =
      parsed && typeof parsed === "object" && "detail" in parsed
        ? String((parsed as { detail: unknown }).detail)
        : `HTTP ${res.status} ${res.statusText}`;
    throw new Error(detail);
  }
  return parsed as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health");
}

export function fetchBonds(): Promise<BondsListResponse> {
  return requestJson<BondsListResponse>("/api/bonds");
}

export function valuateBond(payload: Record<string, unknown>): Promise<ValuationPassport> {
  return requestJson<ValuationPassport>("/api/valuate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function runStress(payload: Record<string, unknown>): Promise<StressResponse> {
  return requestJson<StressResponse>("/api/stress", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchModelHealth(): Promise<ModelHealthResponse> {
  return requestJson<ModelHealthResponse>("/api/health/model");
}

export function uploadBatchCsv(file: File): Promise<BatchResponse> {
  const form = new FormData();
  form.append("file", file);
  return requestJson<BatchResponse>("/api/batch", {
    method: "POST",
    body: form,
  });
}

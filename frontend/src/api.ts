// Typed client for the KramaGrid REST API.
import type {
  Dataset,
  FeasibilityReport,
  GenerateResponse,
  MetaResponse,
  MoveResponse,
  ScheduleSummary,
  SubstituteResponse,
  Timetable,
  VerifyResponse,
  VersionSummary,
  WhereCanThisGoResponse,
} from './types';

const BASE = '/api';
const TOKEN_KEY = 'kramagrid_api_token';
export const AUTH_REQUIRED_EVENT = 'kramagrid:auth-required';

export function getApiToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setApiToken(token: string | null): void {
  try {
    if (token) window.sessionStorage.setItem(TOKEN_KEY, token);
    else window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable: token will not persist across requests */
  }
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = { ...extra };
  const token = getApiToken();
  if (token) headers['X-API-Key'] = token;
  return headers;
}

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  let detail: unknown = res.statusText;
  try {
    const data = await res.json();
    detail = data.detail ?? data;
  } catch {
    /* keep statusText */
  }
  const message =
    typeof detail === 'string'
      ? detail
      : (detail as { message?: string })?.message ?? JSON.stringify(detail);
  if (res.status === 401 && typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AUTH_REQUIRED_EVENT));
  }
  return new ApiError(res.status, message, detail);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = authHeaders(init?.body ? { 'Content-Type': 'application/json' } : {});
  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

export const getMeta = () => request<MetaResponse>('/meta');

export const getDataset = () => request<Dataset>('/dataset');

export const validateDataset = (dataset?: Dataset) =>
  request<FeasibilityReport>('/validate', {
    method: 'POST',
    body: dataset ? JSON.stringify(dataset) : undefined,
  });

export const resetDataset = () =>
  request<{ dataset: Dataset; feasibility: FeasibilityReport }>('/dataset/reset', {
    method: 'POST',
  });

export interface GenerateOptions {
  profiles?: string[];
  time_limit?: number;
}

export const generateSchedules = (opts: GenerateOptions = {}) =>
  request<GenerateResponse>('/generate', {
    method: 'POST',
    body: JSON.stringify(opts),
  });

export const listSchedules = () =>
  request<{ schedules: ScheduleSummary[] }>('/schedules');

export const getSchedule = (id: string) => request<Timetable>(`/schedules/${id}`);

export const verifySchedule = (id: string) =>
  request<VerifyResponse>(`/schedules/${id}/verify`);

export const publishSchedule = (id: string) =>
  request<Timetable>(`/schedules/${id}/publish`, { method: 'POST' });

export const deleteSchedule = (id: string) =>
  request<{ deleted: boolean }>(`/schedules/${id}`, { method: 'DELETE' });

export interface MovePayload {
  assignment_id: string;
  day: string;
  period: number;
  /** Omit to let the server choose the first valid eligible room. */
  room_id?: string;
  resolve?: boolean;
  time_limit?: number;
}

export const moveAssignment = (scheduleId: string, payload: MovePayload) =>
  request<MoveResponse>(`/schedules/${scheduleId}/move`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });

export const whereCanThisGo = (scheduleId: string, assignmentId: string) =>
  request<WhereCanThisGoResponse>(
    `/schedules/${scheduleId}/where-can-this-go/${encodeURIComponent(assignmentId)}`,
  );

export const listVersions = (scheduleId: string) =>
  request<{ versions: VersionSummary[] }>(`/schedules/${scheduleId}/versions`);

export const rollbackVersion = (scheduleId: string, version: number) =>
  request<Timetable>(`/schedules/${scheduleId}/rollback/${version}`, { method: 'POST' });

export const suggestSubstitutes = (
  scheduleId: string,
  facultyId: string,
  day: string,
  period: number,
) => {
  const qs = new URLSearchParams({
    faculty_id: facultyId,
    day,
    period: String(period),
  });
  return request<SubstituteResponse>(`/schedules/${scheduleId}/substitutes?${qs.toString()}`);
};

export async function fetchExport(scheduleId: string, kind: 'xlsx' | 'csv'): Promise<Blob> {
  const res = await fetch(`${BASE}/schedules/${scheduleId}/export.${kind}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw await toApiError(res);
  return res.blob();
}

export async function downloadExport(scheduleId: string, kind: 'xlsx' | 'csv'): Promise<void> {
  const blob = await fetchExport(scheduleId, kind);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `kramagrid-${scheduleId}.${kind}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Defer revoking so Safari/Firefox can start the download first.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

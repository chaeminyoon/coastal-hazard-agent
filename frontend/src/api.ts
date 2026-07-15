import type { FeatureCollection } from "geojson";

export type Region = { name: string; districts: string[] };
export type ChatHistoryItem = { role: "user" | "assistant"; content: string };
export type AnalysisContext = {
  region: string | null;
  grades: string[];
  comparison_regions: string[];
};

export type AnalysisHistoryEntry = {
  id: string;
  kind: "query" | "comparison" | "mcp" | "report" | "report_edit";
  title: string;
  region: string | null;
  status: "running" | "completed" | "failed";
  summary: string;
  query_count: number;
  job_id: string | null;
  created_at: string;
};

export type ConversationSummary = {
  id: string;
  title: string;
  region: string | null;
  summary: string;
  message_count: number;
  created_at: string;
  updated_at: string;
};

export type ConversationSession = {
  id: string;
  title: string;
  region: string | null;
  messages: any[];
  analysis_context: AnalysisContext;
  materials: ReportMaterial[];
  created_at: string;
  updated_at: string;
};

export type QueryResult = {
  question: string;
  region: string | null;
  answer: string;
  queries: string[];
  results: Array<{ columns: string[]; rows: Array<Array<string | number | null>> }>;
  grounded: boolean;
};

export type McpChart = {
  chart: string;
  columns: string[];
  reason: string;
  chart_url: string;
};

export type McpAnalysisResult = McpChart & {
  analysis_id: string;
  charts?: McpChart[];
  tool_calls: string[];
  tools_available: number;
};

export type ComparisonSummary = {
  region: string;
  grid_count: number;
  avg_grade: number | null;
  high_risk_count: number;
  high_risk_pct: number;
};

export type ComparisonResult = {
  regions: string[];
  summary: ComparisonSummary[];
  distribution: Record<string, Array<{ grade: string; count: number; pct: number }>>;
  queries: string[];
  results: QueryResult["results"];
  answer: string;
  grounded: boolean;
};

export type ReportMaterial = Pick<
  QueryResult,
  "question" | "region" | "answer" | "queries" | "results"
> & { source_id: string; spatial_image?: SpatialImageReference };

export type SpatialImageReference = {
  image_id: string;
  filename: string;
  caption: string;
};

export type SpatialMapExport = SpatialImageReference & {
  region: string;
  metric: string;
  grades: string[];
  feature_count: number;
  image_url: string;
  download_url: string;
};

export type SpatialAnnotationLayer = {
  id: string;
  name: string;
  feature_count: number;
  geometry_type: string;
  source_crs: string;
  display_crs: string;
  columns: string[];
  suggested_label_field: string;
  geojson: FeatureCollection;
};

export type ReportRevision = {
  revision: number;
  section: string;
  mode?: "direct_edit";
  instruction?: string;
  report_md_path?: string;
};

export type ReportJob = {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  stage: string | null;
  progress: number;
  result: Record<string, any>;
  errors: string[];
};

export type EvidenceStat = {
  path: string;
  value: string | number | boolean | null;
};

export type EvidenceQuery = {
  sql: string;
  status?: string;
  row_count?: number;
  columns?: string[];
  rows?: Array<Array<string | number | boolean | null>>;
  error?: string;
};

export type ProvenanceEntry = {
  id: string;
  sentence: string;
  grounded: boolean;
  stats: EvidenceStat[];
  gpkg_fields: string[];
  queries: EvidenceQuery[];
  map_context?: {
    region: string | null;
    adm_names: string[];
    grades: string[];
  };
};

export type SpatialLayer = {
  id: string;
  name: string;
  feature_count: number;
  geometry_type: string;
  source_crs: string;
  grade_counts: Record<string, number>;
  metrics: SpatialGradeMetric[];
};

export type SpatialGradeMetric = {
  id: string;
  label: string;
  group: string;
  grade_column: string;
  grade_counts: Record<string, number>;
};

export type SpatialFeatureCollection = FeatureCollection & {
  metadata: {
    count: number;
    truncated: boolean;
    source_crs?: string;
    display_crs?: string;
    metric?: Omit<SpatialGradeMetric, "grade_counts">;
  };
};

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const multipart = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const response = await fetch(url, {
    headers: multipart ? init?.headers : { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: unknown };
    const detail = body.detail;
    const messages = Array.isArray(detail)
      ? detail.flatMap((item) => (
        typeof item === "string"
          ? [item]
          : item && typeof item === "object" && "msg" in item && typeof item.msg === "string"
            ? [item.msg]
            : []
      ))
      : [];
    const message = typeof detail === "string"
      ? detail
      : messages.length
        ? messages.join(" · ")
        : detail && typeof detail === "object" && "message" in detail && typeof detail.message === "string"
          ? detail.message
          : `요청에 실패했습니다. (${response.status})`;
    throw new Error(message);
  }
  return response.json();
}

export const api = {
  regions: () => request<Region[]>("/api/regions"),
  history: () => request<AnalysisHistoryEntry[]>("/api/history"),
  conversations: () => request<ConversationSummary[]>("/api/conversations"),
  conversation: (id: string) => request<ConversationSession>(`/api/conversations/${id}`),
  deleteConversation: (id: string) => request<{ id: string; deleted: boolean }>(`/api/conversations/${id}`, {
    method: "DELETE",
  }),
  saveConversation: (id: string, payload: {
    title: string;
    region: string | null;
    messages: any[];
    analysis_context: AnalysisContext;
    materials: ReportMaterial[];
  }) => request<ConversationSession>(`/api/conversations/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  }),
  query: (payload: {
    question: string;
    region: string | null;
    scope: string;
    history: ChatHistoryItem[];
    analysis_context: AnalysisContext;
  }) =>
    request<QueryResult>("/api/queries", { method: "POST", body: JSON.stringify(payload) }),
  compare: (regions: string[]) =>
    request<ComparisonResult>("/api/comparisons", {
      method: "POST",
      body: JSON.stringify({ regions }),
    }),
  mcpAnalyze: (payload: {
    question: string;
    columns: string[];
    rows: QueryResult["results"][number]["rows"];
  }) => request<McpAnalysisResult>("/api/mcp/analyze", {
    method: "POST",
    body: JSON.stringify(payload),
  }),
  createReport: (payload: Record<string, unknown>) =>
    request<{ job_id: string; status: string }>("/api/reports", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  report: (jobId: string) => request<ReportJob>(`/api/reports/${jobId}`),
  preview: (jobId: string) =>
    request<{ markdown: string }>(`/api/reports/${jobId}/preview`),
  reportContent: (jobId: string) =>
    request<{ markdown: string }>(`/api/reports/${jobId}/content`),
  provenance: (jobId: string) =>
    request<ProvenanceEntry[]>(`/api/reports/${jobId}/provenance`),
  provenanceDetail: (jobId: string, evidenceId: string) =>
    request<ProvenanceEntry>(`/api/reports/${jobId}/provenance/${evidenceId}`),
  revise: (jobId: string, payload: { section: string; instruction: string }) =>
    request<ReportRevision>(`/api/reports/${jobId}/revisions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  saveReportContent: (jobId: string, markdown: string) =>
    request<ReportRevision>(`/api/reports/${jobId}/content`, {
      method: "PUT",
      body: JSON.stringify({ markdown }),
    }),
  spatialLayer: (region: string) => {
    const params = new URLSearchParams({ region });
    return request<SpatialLayer>(`/api/spatial/layer?${params}`);
  },
  spatialFeatures: (region: string, grades: string[], focusNames: string[] = [], metric = "overall") => {
    const params = new URLSearchParams({ region, limit: "2000", metric });
    if (grades.length) params.set("grades", grades.join(","));
    if (focusNames.length) params.set("focus", focusNames.join(","));
    return request<SpatialFeatureCollection>(`/api/spatial/features?${params}`);
  },
  spatialExport: (payload: {
    region: string;
    metric: string;
    grades: string[];
    focus_names: string[];
  }) => request<SpatialMapExport>("/api/spatial/exports", {
    method: "POST",
    body: JSON.stringify(payload),
  }),
  spatialAnnotation: (files: File[]) => {
    const body = new FormData();
    files.forEach((file) => body.append("files", file));
    return request<SpatialAnnotationLayer>("/api/spatial/annotations", {
      method: "POST",
      body,
    });
  },
};

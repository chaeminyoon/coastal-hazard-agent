import { CSSProperties, FormEvent, isValidElement, KeyboardEvent, lazy, MouseEvent as ReactMouseEvent, PointerEvent as ReactPointerEvent, ReactNode, RefObject, Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import ReactMarkdown from "react-markdown";
import { downloadInBrowser } from "./download";
import {
  ArrowDownToLine,
  ArrowUp,
  BookMarked,
  BookmarkPlus,
  Check,
  ChevronDown,
  CircleAlert,
  CircleHelp,
  Code2,
  Copy,
  Database,
  FileChartColumn,
  FileText,
  FilePenLine,
  GitCompareArrows,
  History,
  Layers3,
  Link2,
  Map,
  MapPinned,
  Maximize2,
  MessageSquare,
  PanelLeft,
  Plus,
  Radar,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Square,
  X,
} from "lucide-react";

import {
  AnalysisContext,
  AdminReportJob,
  AdminUser,
  AuditLog,
  ApiError,
  api,
  AuthUser,
  ChatHistoryItem,
  ComparisonResult,
  ConversationSession,
  ConversationSummary,
  DataQualityReport,
  McpAnalysisResult,
  McpChartSpec,
  QueryResult,
  Region,
  ReportJob,
  ReportMaterial,
  ProvenanceEntry,
  SpatialSelectionAnalysis,
  SpatialOperationResult,
  UserSession,
} from "./api";
import {
  conversationTitle,
  displayRegionName,
  displayRegionText,
  gradesFromPrompt,
  isExplicitReportCommand,
  isRegionSelectionRequest,
  isReportRequest,
  isRevisionRequest,
  resolveRegionFromPrompt,
  resolveRegionsFromPrompt,
  resolveRevisionSection,
  spatialOperationFromPrompt,
} from "./conversation";
import {
  AUDIT_ACTION_LABELS,
  CAPABILITY_LABELS,
  DEMO_STARTERS,
  FIGURE_LABELS,
  formatLocaleDate,
  formatLocaleDateTime,
  formatLocaleNumber,
  type Locale,
  mcpAxisLabel,
  mcpChartLabel,
  STAGES,
  STARTERS,
  UI_TEXT,
} from "./i18n";
import { spatialStateFromOperation, upsertTemporaryLayer } from "./spatial-layers";
import { GRADE_COLORS } from "./theme";
import UsageGuideContent from "./UsageGuide";
import "./styles.css";

const SpatialStudio = lazy(() => import("./SpatialStudio"));

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  kind: "text" | "loading" | "query" | "comparison" | "spatial" | "report" | "error";
  text?: string;
  query?: QueryResult;
  comparison?: ComparisonResult;
  spatial?: SpatialSelectionAnalysis;
  spatialOperations?: SpatialOperationResult[];
  report?: ReportJob;
  preview?: string;
  provenance?: ProvenanceEntry[];
  region?: string | null;
  analysisContext?: AnalysisContext;
  startedAt?: number;
  queryRequest?: {
    question: string;
    region: string | null;
    history: ChatHistoryItem[];
    context: AnalysisContext;
  };
};

type PendingMetricClarification = {
  question: string;
  region: string | null;
  history: ChatHistoryItem[];
  context: AnalysisContext;
};

let messageSequence = 0;
const messageId = () => `message-${++messageSequence}`;
const newConversationId = () => `session-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
const conversationStorageKey = (userId: string) => `coastal:last-conversation:${userId}`;
const regionStorageKey = (userId: string) => `coastal:last-region:${userId}`;
const SPATIAL_WIDTH_STORAGE_KEY = "coastal:spatial-width";
const SPATIAL_MIN_WIDTH = 520;
const DESKTOP_SIDEBAR_WIDTH = 280;
const EVIDENCE_MIN_HEIGHT = 360;
const EVIDENCE_MAX_HEIGHT = 1600;

export function spatialMaxWidth(viewportWidth: number) {
  if (!Number.isFinite(viewportWidth)) return 900;
  return Math.max(SPATIAL_MIN_WIDTH, Math.floor(viewportWidth - DESKTOP_SIDEBAR_WIDTH));
}

export type ChatLayoutDensity = "full" | "compact" | "minimal" | "hidden";

export function chatDensityForLayout(
  viewportWidth: number,
  spatialWidth: number,
): ChatLayoutDensity {
  const remainingWidth = viewportWidth - DESKTOP_SIDEBAR_WIDTH - spatialWidth;
  if (remainingWidth <= 48) return "hidden";
  if (remainingWidth < 420) return "minimal";
  if (remainingWidth < 720) return "compact";
  return "full";
}

function clampSpatialWidth(width: number, viewportWidth: number) {
  return Math.min(spatialMaxWidth(viewportWidth), Math.max(SPATIAL_MIN_WIDTH, width));
}

function readStorage(key: string) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // The workspace remains usable when browser storage is unavailable.
  }
}

function removeStorage(key: string) {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // The server-side conversation remains authoritative.
  }
}

function useDialogKeyboard(onClose: () => void, active = true) {
  const dialogRef = useRef<HTMLElement | null>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    if (!active) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const focusable = () => Array.from(dialogRef.current?.querySelectorAll<HTMLElement>(
      'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href]',
    ) || []);
    focusable()[0]?.focus();
    const handleKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeRef.current();
        return;
      }
      if (event.key !== "Tab") return;
      const items = focusable();
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previouslyFocused?.focus();
    };
  }, [active]);

  return dialogRef;
}

type DialogDragState = {
  pointerId: number;
  startX: number;
  startY: number;
  originX: number;
  originY: number;
  minDeltaX: number;
  maxDeltaX: number;
  minDeltaY: number;
  maxDeltaY: number;
};

const DIALOG_VIEWPORT_MARGIN = 8;

function useDraggableDialog(dialogRef: RefObject<HTMLElement | null>) {
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragState = useRef<DialogDragState | null>(null);

  useEffect(() => {
    const move = (event: globalThis.PointerEvent) => {
      const drag = dragState.current;
      if (!drag || event.pointerId !== drag.pointerId) return;
      const deltaX = Math.min(
        drag.maxDeltaX,
        Math.max(drag.minDeltaX, event.clientX - drag.startX),
      );
      const deltaY = Math.min(
        drag.maxDeltaY,
        Math.max(drag.minDeltaY, event.clientY - drag.startY),
      );
      setOffset({ x: drag.originX + deltaX, y: drag.originY + deltaY });
    };
    const stop = (event: globalThis.PointerEvent) => {
      if (!dragState.current || event.pointerId !== dragState.current.pointerId) return;
      dragState.current = null;
      setDragging(false);
    };

    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop);
    window.addEventListener("pointercancel", stop);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
    };
  }, []);

  const start = (event: ReactPointerEvent<HTMLElement>) => {
    if (event.button !== 0) return;
    if ((event.target as Element).closest("button, input, select, textarea, a")) return;
    const rect = dialogRef.current?.getBoundingClientRect();
    if (!rect) return;

    event.preventDefault();
    dragState.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      originX: offset.x,
      originY: offset.y,
      minDeltaX: DIALOG_VIEWPORT_MARGIN - rect.left,
      maxDeltaX: window.innerWidth - DIALOG_VIEWPORT_MARGIN - rect.right,
      minDeltaY: DIALOG_VIEWPORT_MARGIN - rect.top,
      maxDeltaY: window.innerHeight - DIALOG_VIEWPORT_MARGIN - rect.bottom,
    };
    setDragging(true);
  };

  return { dragging, offset, start };
}

function storedSpatialWidth() {
  const stored = readStorage(SPATIAL_WIDTH_STORAGE_KEY);
  if (stored === null) return 640;
  const value = Number(stored);
  return Number.isFinite(value) ? clampSpatialWidth(value, window.innerWidth) : 640;
}

function isSpatialDisplayRequest(prompt: string) {
  return /(지도|공간분석|공간\s*분석|위치|시각화|격자.{0,8}(보여|표시)|분포.{0,8}(보여|표시))/.test(prompt)
    || /\b(?:map|spatial|location|visualiz\w*|distribution|layer)\b|\b(?:show|display|open|plot)\b.{0,12}\bgrid\b/i.test(prompt);
}

function metricDefinitionFromPrompt(prompt: string) {
  const compact = prompt.replace(/\s+/g, "");
  const hasHighRisk = compact.includes("고위험") || /\bhigh[- ]?risk\b/i.test(prompt);
  if (!hasHighRisk) return null;
  if (/(구성비|차지하는비중|전체고위험중)/.test(compact) || /\b(?:share|proportion of total)\b/i.test(prompt)) {
    return "high_risk_share" as const;
  }
  if (/(전체격자대비|자체대비|해당지역전체)/.test(compact) || /\b(?:within each|own grid|own total)\b/i.test(prompt)) {
    return "high_risk_ratio" as const;
  }
  if (
    (compact.includes("비율") && /(읍면동|동별|지역별|시군구별)/.test(compact))
    || (/\b(?:ratio|rate)\b/i.test(prompt) && /\b(?:neighborhoods?|districts?|subregions?)\b/i.test(prompt))
  ) {
    return "ambiguous" as const;
  }
  return null;
}

function isChatMessage(value: unknown): value is ChatMessage {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<ChatMessage>;
  return typeof candidate.id === "string"
    && ["user", "assistant"].includes(candidate.role || "")
    && ["text", "loading", "query", "comparison", "spatial", "report", "error"].includes(candidate.kind || "");
}

function queryContextPayload(context: AnalysisContext): AnalysisContext {
  if (!context.selection?.ftr_ids) return context;
  const { ftr_ids: _ftrIds, ...selection } = context.selection;
  return { ...context, selection };
}

function queryMapSelection(result: QueryResult, fallbackGrades: string[]) {
  const focusNames: string[] = [];
  const resultGrades: string[] = [];
  for (const table of result.results) {
    const placeIndexes = table.columns.flatMap((column, index) => (
      /^(ADM_NM|읍면동|읍·면·동|행정동|지역|지역명|region|neighborhood|subregion|district)$/i.test(column)
        ? [index]
        : []
    ));
    const gradeIndexes = table.columns.flatMap((column, index) => (
      /(위험성지수.*등급|종합.*등급|risk.*grade|^등급$|^grade$)/i.test(column) ? [index] : []
    ));
    for (const row of table.rows) {
      for (const index of placeIndexes) {
        const value = row[index];
        if (typeof value !== "string") continue;
        const name = value.trim();
        const column = table.columns[index] || "";
        const isEnglishOrSubregionCol = !/[가-힣]/.test(name)
          || /^(ADM_NM|읍면동|읍·면·동|행정동|neighborhood|subregion)$/i.test(column);
        if (name && (isEnglishOrSubregionCol || /(동|읍|면)$/.test(name)) && !focusNames.includes(name)) {
          focusNames.push(name);
        }
      }
      for (const index of gradeIndexes) {
        const grade = String(row[index] ?? "");
        if (/^[1-5]$/.test(grade) && !resultGrades.includes(grade)) resultGrades.push(grade);
      }
    }
  }
  return {
    focusNames: focusNames.slice(0, 30),
    grades: fallbackGrades.length ? fallbackGrades : resultGrades.sort(),
  };
}

function mcpChartTable(table: QueryResult["results"][number]) {
  const populatedIndexes = table.columns.flatMap((_, index) => (
    table.rows.some((row) => row[index] !== null && row[index] !== undefined && row[index] !== "")
      ? [index]
      : []
  ));
  const numericIndexes = table.columns.flatMap((column, index) => (
    table.rows.some((row) => typeof row[index] === "number" && Number.isFinite(row[index]))
      ? [index]
      : []
  ));
  const priority = (index: number) => {
    const column = table.columns[index];
    if (/^(ADM_NM|읍면동|읍·면·동|행정동|지역|지역명|region)$/i.test(column)) return 4;
    if (/(위험성지수.*등급|risk.*grade|비율|pct|ratio|지수|등급|score|grade)/i.test(column)) {
      return 3;
    }
    if (!numericIndexes.includes(index) && !/(^|_)(id|idn)($|_)/i.test(column)) return 2;
    return numericIndexes.includes(index) ? 1 : 0;
  };
  const selectedIndexes = populatedIndexes
    .sort((left, right) => priority(right) - priority(left) || left - right)
    .slice(0, 50)
    .sort((left, right) => left - right);
  const indexes = selectedIndexes.length ? selectedIndexes : [0];
  return {
    columns: indexes.map((index) => table.columns[index]),
    rows: table.rows.map((row) => indexes.map((index) => row[index])),
  };
}

type ReportOptions = {
  use_llm: boolean;
  use_judge: boolean;
  make_hwpx: boolean;
};

function mcpCustomTable(
  table: QueryResult["results"][number],
  spec: McpChartSpec,
) {
  const selected = [
    spec.x_column,
    spec.y_column,
    spec.group_column,
    spec.stack_column,
    ...(spec.columns || []),
  ].filter((column, index, items): column is string => (
    Boolean(column) && items.indexOf(column) === index
  ));
  const indexes = selected.map((column) => table.columns.indexOf(column));
  return {
    columns: selected,
    rows: table.rows.map((row) => indexes.map((index) => row[index])),
  };
}

function App() {
  const [authRequired, setAuthRequired] = useState(false);
  const [authUser, setAuthUser] = useState<AuthUser | null>(api.authState());
  const [accountOpen, setAccountOpen] = useState(false);
  const [accountSettingsOpen, setAccountSettingsOpen] = useState(false);
  const [adminOpen, setAdminOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [metricClarification, setMetricClarification] = useState<PendingMetricClarification | null>(null);
  const [regions, setRegions] = useState<Region[]>([]);
  const [sido, setSido] = useState("");
  const [district, setDistrict] = useState("");
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sending, setSending] = useState(false);
  const [demoMode, setDemoMode] = useState(false);
  const [locale, setLocale] = useState<Locale>("ko");
  const [healthSettled, setHealthSettled] = useState(false);
  const t = UI_TEXT[locale];
  const localeRef = useRef<Locale>("ko");
  localeRef.current = locale;
  const [loadError, setLoadError] = useState("");
  const [toast, setToast] = useState<{
    message: string;
    tone: "success" | "error" | "info";
  } | null>(null);
  const [spatialOpen, setSpatialOpen] = useState(false);
  const [spatialRegion, setSpatialRegion] = useState<string | null>(null);
  const [spatialContext, setSpatialContext] = useState("");
  const [spatialGrades, setSpatialGrades] = useState<string[]>([]);
  const [spatialFocusNames, setSpatialFocusNames] = useState<string[]>([]);
  const [spatialMetric, setSpatialMetric] = useState("overall");
  const [activeSpatialOperations, setActiveSpatialOperations] = useState<SpatialOperationResult[]>([]);
  const [temporarySpatialLayers, setTemporarySpatialLayers] = useState<SpatialOperationResult[]>([]);
  const [analysisContext, setAnalysisContext] = useState<AnalysisContext>({
    region: null,
    grades: [],
    comparison_regions: [],
  });
  const [materials, setMaterials] = useState<ReportMaterial[]>([]);
  const [reportSetupOpen, setReportSetupOpen] = useState(false);
  const [reportSetupRegion, setReportSetupRegion] = useState<string | null>(null);
  const [reportOptions, setReportOptions] = useState<ReportOptions>({
    use_llm: true,
    use_judge: true,
    make_hwpx: true,
  });
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyEntries, setHistoryEntries] = useState<ConversationSummary[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [conversationId, setConversationId] = useState(newConversationId);
  const [spatialWidth, setSpatialWidth] = useState(storedSpatialWidth);
  const [viewportWidth, setViewportWidth] = useState(() => window.innerWidth);
  const streamEnd = useRef<HTMLDivElement | null>(null);
  const eventSources = useRef<EventSource[]>([]);
  const reportPollers = useRef<globalThis.Map<string, number>>(new globalThis.Map());
  const activeQueries = useRef<globalThis.Map<string, AbortController>>(new globalThis.Map());
  const conversationSaveActive = useRef(false);
  const pendingConversationSave = useRef<{
    id: string;
    payload: Parameters<typeof api.saveConversation>[1];
  } | null>(null);
  const resumeAttemptedForUser = useRef<string | null>(null);
  const previousRegion = useRef<string | null>(null);

  const notify = (
    message: string,
    tone: "success" | "error" | "info" = "info",
  ) => setToast({ message, tone });

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 4000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const loadRegions = async () => {
    try {
      const items = await api.regions();
      setRegions(items);
      const authenticated = api.authState();
      setAuthUser(authenticated);
      setAuthRequired(false);
      setLoadError("");
      if (!items.length) return;
      const savedRegion = authenticated
        ? readStorage(regionStorageKey(authenticated.id))
        : null;
      if (authenticated && !savedRegion) {
        setSido("");
        setDistrict("");
        return;
      }
      const [savedSido, ...savedDistrictParts] = savedRegion?.split(" ") || [];
      const savedDistrict = savedDistrictParts.join(" ");
      const initial = items.find((item) => (
        item.name === savedSido && item.districts.includes(savedDistrict)
      )) || items.find((item) => item.name === "부산광역시") || items[0];
      setSido(initial.name);
      setDistrict(
        initial.name === savedSido && initial.districts.includes(savedDistrict)
          ? savedDistrict
          : initial.districts.includes("수영구") ? "수영구" : (initial.districts[0] || ""),
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setAuthRequired(true);
        return;
      }
      setLoadError(error instanceof Error ? error.message : UI_TEXT[localeRef.current].regionsLoadFailed);
    }
  };

  useEffect(() => {
    loadRegions();
  }, []);

  useEffect(() => {
    let cancelled = false;
    void api.healthReady().then((health) => {
      if (cancelled) return;
      const isDemo = health?.checks?.demo_mode === true;
      const resolvedLocale: Locale = health?.locale === "en" || isDemo
        ? "en"
        : health?.locale === "ko"
          ? "ko"
          : "ko";
      api.setLocale(resolvedLocale);
      setLocale(resolvedLocale);
      if (isDemo) {
        setDemoMode(true);
        setReportOptions((current) => ({ ...current, make_hwpx: false }));
      }
    }).finally(() => {
      if (!cancelled) setHealthSettled(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!healthSettled) return;
    document.documentElement.lang = locale;
    document.title = t.appTitle;
  }, [healthSettled, locale, t.appTitle]);

  useEffect(() => {
    const requireLogin = () => setAuthRequired(true);
    window.addEventListener("coastal:unauthorized", requireLogin);
    return () => window.removeEventListener("coastal:unauthorized", requireLogin);
  }, []);

  useEffect(() => {
    streamEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);

  useEffect(() => () => {
    eventSources.current.forEach((source) => source.close());
    reportPollers.current.forEach((timer) => window.clearTimeout(timer));
    reportPollers.current.clear();
  }, []);

  const selected = regions.find((item) => item.name === sido);
  const region = [sido, district].filter(Boolean).join(" ") || null;

  const queueConversationSave = (
    id: string,
    payload: Parameters<typeof api.saveConversation>[1],
  ) => {
    pendingConversationSave.current = { id, payload };
    if (conversationSaveActive.current) return;
    conversationSaveActive.current = true;

    void (async () => {
      try {
        while (pendingConversationSave.current) {
          const pending = pendingConversationSave.current;
          pendingConversationSave.current = null;
          try {
            await api.saveConversation(pending.id, pending.payload);
            setLoadError((current) => (
              current.startsWith(t.autosaveFailedPrefix) || current.startsWith("대화 자동 저장 실패:")
                ? ""
                : current
            ));
          } catch (error) {
            const message = `${t.autosaveFailedPrefix}${error instanceof Error ? error.message : t.unknownError}`;
            setLoadError(message);
            notify(message, "error");
          }
        }
      } finally {
        conversationSaveActive.current = false;
      }
    })();
  };

  useEffect(() => {
    setAnalysisContext((current) => ({
      ...current,
      region,
      selection: current.region && current.region !== region ? null : current.selection,
    }));
    if (authUser && region) writeStorage(regionStorageKey(authUser.id), region);
  }, [authUser, region]);

  useEffect(() => {
    const changed = previousRegion.current !== null && previousRegion.current !== region;
    previousRegion.current = region;
    if (!changed || !spatialOpen) return;
    setSpatialRegion(region);
    setSpatialContext(region ? t.spatialContextRegion(region) : t.spatialContextNational);
    setSpatialGrades([]);
    setSpatialFocusNames([]);
    setSpatialMetric("overall");
    setActiveSpatialOperations([]);
  }, [region, spatialOpen]);

  useEffect(() => {
    writeStorage(SPATIAL_WIDTH_STORAGE_KEY, String(spatialWidth));
  }, [spatialWidth]);

  useEffect(() => {
    const resize = () => {
      const nextViewportWidth = window.innerWidth;
      setViewportWidth(nextViewportWidth);
      setSpatialWidth((width) => clampSpatialWidth(width, nextViewportWidth));
    };
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);

  useEffect(() => {
    const savedMessages = messages.filter((message) => message.kind !== "loading");
    const firstQuestion = savedMessages.find((message) => message.role === "user" && message.text)?.text;
    if (!firstQuestion) return;
    if (authUser) writeStorage(conversationStorageKey(authUser.id), conversationId);
    const timer = window.setTimeout(() => {
      queueConversationSave(conversationId, {
        title: conversationTitle(displayRegionText(firstQuestion, region ? [region] : [])),
        region,
        messages: savedMessages,
        analysis_context: analysisContext,
        materials,
      });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [analysisContext, authUser, conversationId, materials, messages, region]);

  const patchMessage = (id: string, patch: Partial<ChatMessage>) => {
    setMessages((current) => current.map((message) => (
      message.id === id ? { ...message, ...patch } : message
    )));
  };

  const openSpatial = (
    targetRegion: string | null,
    context = "",
    grades: string[] = [],
    focusNames: string[] = [],
    metricId = "overall",
  ) => {
    setSpatialRegion(targetRegion);
    setSpatialContext(context);
    setSpatialGrades(grades);
    setSpatialFocusNames(focusNames);
    setSpatialMetric(metricId);
    setSpatialOpen(true);
  };

  const openHistory = async () => {
    setHistoryOpen(true);
    setHistoryLoading(true);
    setHistoryError("");
    try {
      setHistoryEntries(await api.conversations());
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : (locale === "en" ? "Failed to load analysis history." : "작업 이력을 불러오지 못했습니다."));
    } finally {
      setHistoryLoading(false);
    }
  };

  const deleteConversation = async (id: string) => {
    setHistoryError("");
    try {
      await api.deleteConversation(id);
      setHistoryEntries((current) => current.filter((entry) => entry.id !== id));
      if (id === conversationId) {
        if (authUser) removeStorage(conversationStorageKey(authUser.id));
        setConversationId(newConversationId());
        setMessages([]);
        setMaterials([]);
        setAnalysisContext({ region, grades: [], comparison_regions: [] });
        setSpatialOpen(false);
      }
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : (locale === "en" ? "Failed to delete conversation." : "대화 세션을 삭제하지 못했습니다."));
      throw error;
    }
  };

  const refreshReport = async (jobId: string, id: string) => {
    const report = await api.report(jobId);
    let preview = "";
    let provenance: ProvenanceEntry[] = [];
    if (report.status === "completed") {
      const [previewResult, provenanceResult] = await Promise.all([
        api.preview(jobId).catch(() => ({ markdown: "" })),
        api.provenance(jobId).catch(() => []),
      ]);
      preview = previewResult.markdown;
      provenance = provenanceResult;
    }
    patchMessage(id, { kind: "report", report, preview, provenance });
    return report;
  };

  const subscribeReport = (jobId: string, id: string) => {
    const source = new EventSource(`/api/reports/${jobId}/events`);
    eventSources.current.push(source);
    const stopPolling = () => {
      const timer = reportPollers.current.get(jobId);
      if (timer !== undefined) window.clearTimeout(timer);
      reportPollers.current.delete(jobId);
    };
    const poll = async () => {
      try {
        const report = await refreshReport(jobId, id);
        if (["completed", "failed", "cancelled"].includes(report.status)) {
          stopPolling();
          source.close();
          return;
        }
      } catch {
        // Keep the report card recoverable through the next bounded poll.
      }
      const timer = window.setTimeout(poll, 3000);
      reportPollers.current.set(jobId, timer);
    };
    const startPolling = () => {
      if (reportPollers.current.has(jobId)) return;
      void poll();
    };
    const finish = (
      message: string,
      tone: "success" | "error" | "info",
    ) => {
      stopPolling();
      void refreshReport(jobId, id);
      source.close();
      notify(message, tone);
    };
    source.addEventListener("stage_completed", () => void refreshReport(jobId, id));
    source.addEventListener(
      "job_completed",
      () => finish(UI_TEXT[localeRef.current].reportCompletedToast, "success"),
    );
    source.addEventListener(
      "job_failed",
      () => finish(UI_TEXT[localeRef.current].reportFailedToast, "error"),
    );
    source.addEventListener(
      "job_cancelled",
      () => finish(UI_TEXT[localeRef.current].reportCancelledToast, "info"),
    );
    source.addEventListener("error", startPolling);
  };

  const restoreConversation = async (id: string, automatic = false) => {
    setHistoryLoading(true);
    setHistoryError("");
    try {
      const session: ConversationSession = await api.conversation(id);
      const restoredMessages = session.messages.filter(isChatMessage);
      setConversationId(session.id);
      setMessages(restoredMessages);
      setAnalysisContext(session.analysis_context);
      setMaterials(session.materials.filter((material) => material.grounded === true));
      if (session.region) {
        const [restoredSido, ...districtParts] = session.region.split(" ");
        setSido(restoredSido);
        setDistrict(districtParts.join(" "));
      } else {
        setSido("");
        setDistrict("");
      }
      setSpatialOpen(false);
      setHistoryOpen(false);

      for (const message of restoredMessages) {
        if (message.kind !== "report" || !message.report?.job_id) continue;
        try {
          const report = await refreshReport(message.report.job_id, message.id);
          if (["queued", "running", "cancel_requested"].includes(report.status)) {
            subscribeReport(report.job_id, message.id);
          }
        } catch {
          patchMessage(message.id, {
            kind: "error",
            text: t.historyRestoreErr,
          });
        }
      }
    } catch (error) {
      if (automatic && authUser) {
        removeStorage(conversationStorageKey(authUser.id));
        setLoadError(locale === "en"
          ? `Failed to restore last conversation: ${error instanceof Error ? error.message : t.unknownError}`
          : `마지막 대화를 불러오지 못했습니다: ${error instanceof Error ? error.message : "알 수 없는 오류"}`);
      } else {
        setHistoryError(error instanceof Error ? error.message : (locale === "en" ? "Failed to restore conversation." : "대화 세션을 불러오지 못했습니다."));
      }
    } finally {
      setHistoryLoading(false);
    }
  };

  useEffect(() => {
    if (!authUser || resumeAttemptedForUser.current === authUser.id) return;
    resumeAttemptedForUser.current = authUser.id;
    const savedConversationId = readStorage(conversationStorageKey(authUser.id));
    if (savedConversationId) void restoreConversation(savedConversationId, true);
  }, [authUser?.id]);

  const cancelReport = async (message: ChatMessage) => {
    if (!message.report) return;
    await api.cancelReport(message.report.job_id);
    await refreshReport(message.report.job_id, message.id);
  };

  const retryReport = async (message: ChatMessage) => {
    if (!message.report) return;
    const retried = await api.retryReport(message.report.job_id);
    await refreshReport(retried.job_id, message.id);
    subscribeReport(retried.job_id, message.id);
  };

  const startReport = async (
    reportRegion: string | null,
    options: ReportOptions = reportOptions,
  ) => {
    const id = messageId();
    const effectiveOptions = demoMode ? { ...options, make_hwpx: false } : options;
    setMessages((current) => [...current, {
      id,
      role: "assistant",
      kind: "loading",
      text: t.loadingReport,
      region: reportRegion,
    }]);
    try {
      const created = await api.createReport({
        region: reportRegion,
        ...effectiveOptions,
        ...(materials.length ? { materials } : {}),
      });
      await refreshReport(created.job_id, id);
      subscribeReport(created.job_id, id);
    } catch (error) {
      patchMessage(id, {
        kind: "error",
        text: error instanceof Error ? error.message : t.reportStartFailed,
      });
    }
  };

  const askData = async (
    question: string,
    queryRegion: string | null,
    history: ChatHistoryItem[],
    queryContext: AnalysisContext,
  ) => {
    const id = messageId();
    const queryRequest = {
      question,
      region: queryRegion,
      history,
      context: queryContext,
    };
    setMessages((current) => [...current, {
      id,
      role: "assistant",
      kind: "loading",
      text: t.loadingDataQuery,
      analysisContext: queryContext,
      startedAt: Date.now(),
      queryRequest,
    }]);
    await executeDataQuery(id, queryRequest);
  };

  const executeDataQuery = async (
    id: string,
    queryRequest: NonNullable<ChatMessage["queryRequest"]>,
  ) => {
    const controller = new AbortController();
    activeQueries.current.set(id, controller);
    patchMessage(id, {
      kind: "loading",
      text: t.loadingDataQuery,
      startedAt: Date.now(),
      queryRequest,
    });
    const spatialIntent = spatialOperationFromPrompt(queryRequest.question);
    const primarySpatialRequest: Promise<SpatialOperationResult | null> = (() => {
      if (!queryRequest.region || !spatialIntent) return Promise.resolve(null);
      if (spatialIntent.kind === "filter") {
        return api.spatialFilter({
          region: queryRequest.region,
          question: queryRequest.question,
        });
      }
      if (spatialIntent.kind === "neighborhood") {
        return api.spatialNeighborhood({
          region: queryRequest.region,
          ftr_id: spatialIntent.ftrId,
          distance_m: spatialIntent.distanceM,
          metric: spatialMetric,
          grades: queryRequest.context.grades,
        });
      }
      return api.spatialHotspots({
        region: queryRequest.region,
        metric: spatialMetric,
        grades: queryRequest.context.grades.length ? queryRequest.context.grades : ["4", "5"],
        min_cluster_size: 2,
      });
    })().catch(() => null);
    try {
      const query = await api.query({
        question: queryRequest.question,
        region: queryRequest.region,
        scope: queryRequest.region ? "selected_region" : "national",
        history: queryRequest.history,
        analysis_context: queryContextPayload(queryRequest.context),
      }, {
        signal: controller.signal,
        onStatus: (message) => patchMessage(id, { text: message }),
      });
      const spatialRequests: Array<Promise<SpatialOperationResult>> = [];
      const primarySpatialOperation = await primarySpatialRequest;
      if (primarySpatialOperation) spatialRequests.push(Promise.resolve(primarySpatialOperation));
      if (
        queryRequest.region
        && query.queries.length
        && (spatialIntent || isSpatialDisplayRequest(queryRequest.question))
      ) {
        spatialRequests.push(api.spatialQueryScope({
          region: queryRequest.region,
          queries: query.queries,
        }));
      }
      const spatialSettled = await Promise.allSettled(spatialRequests);
      const spatialOperations = spatialSettled.flatMap((item) => (
        item.status === "fulfilled" ? [item.value] : []
      ));
      patchMessage(id, { kind: "query", query, spatialOperations });
      const mapSelection = queryMapSelection(query, queryRequest.context.grades);
      const shouldSyncMap = spatialOpen
        || isSpatialDisplayRequest(queryRequest.question)
        || spatialOperations.length > 0;
      if (shouldSyncMap) {
        const operationState = primarySpatialOperation
          ? spatialStateFromOperation(primarySpatialOperation)
          : null;
        setSpatialRegion(operationState?.region || query.region || queryRequest.region);
        setSpatialContext(operationState?.context || queryRequest.question);
        setSpatialGrades(operationState?.grades.length ? operationState.grades : mapSelection.grades);
        setSpatialFocusNames(operationState?.focusNames || mapSelection.focusNames);
        setSpatialMetric(operationState?.metric || "overall");
        setActiveSpatialOperations(spatialOperations);
        setSpatialOpen(true);
      }
    } catch (error) {
      const aborted = error instanceof DOMException && error.name === "AbortError";
      const fallbackOperation = aborted ? null : await primarySpatialRequest;
      if (fallbackOperation) {
        const query = {
          question: queryRequest.question,
          region: queryRequest.region,
          answer: fallbackOperation.summary,
          queries: fallbackOperation.evidence.queries,
          results: fallbackOperation.report_material.results,
          grounded: true,
        };
        patchMessage(id, { kind: "query", query, spatialOperations: [fallbackOperation] });
        const operationState = spatialStateFromOperation(fallbackOperation);
        setSpatialRegion(operationState.region);
        setSpatialContext(operationState.context);
        setSpatialGrades(operationState.grades);
        setSpatialFocusNames(operationState.focusNames);
        setSpatialMetric(operationState.metric);
        setActiveSpatialOperations([fallbackOperation]);
        setSpatialOpen(true);
        return;
      }
      patchMessage(id, {
        kind: "error",
        text: aborted
          ? t.queryAborted
          : error instanceof Error ? error.message : t.queryFailed,
      });
      if (!aborted) notify(
        error instanceof Error ? error.message : t.queryFailed,
        "error",
      );
    } finally {
      activeQueries.current.delete(id);
    }
  };

  const cancelDataQuery = (message: ChatMessage) => {
    activeQueries.current.get(message.id)?.abort();
  };

  const retryDataQuery = async (message: ChatMessage) => {
    if (!message.queryRequest) return;
    await executeDataQuery(message.id, message.queryRequest);
  };

  const copyQuery = async (message: ChatMessage) => {
    if (!message.query) return;
    const sql = message.query.queries.length
      ? `\n\nSQL\n${message.query.queries.join("\n\n")}`
      : "";
    try {
      await navigator.clipboard.writeText(`${message.query.answer}${sql}`);
      notify(t.copySuccess, "success");
    } catch {
      notify(t.copyFailed, "error");
    }
  };

  const compareData = async (question: string, comparisonRegions: string[]) => {
    const id = messageId();
    setMessages((current) => [...current, {
      id,
      role: "assistant",
      kind: "loading",
      text: t.loadingComparison,
    }]);
    try {
      const comparison = await api.compare(comparisonRegions);
      patchMessage(id, { kind: "comparison", comparison, text: question });
    } catch (error) {
      patchMessage(id, {
        kind: "error",
        text: error instanceof Error ? error.message : t.comparisonFailed,
      });
    }
  };

  const toggleMaterial = (message: ChatMessage) => {
    if (!message.query && !message.comparison && !message.spatial) return;
    if (message.query && !message.query.grounded) return;
    setMaterials((current) => {
      if (current.some((item) => item.source_id === message.id)) {
        return current.filter((item) => item.source_id !== message.id);
      }
      if (message.comparison) {
        return [...current, {
          source_id: message.id,
          question: message.text || t.comparisonTitle,
          answer: message.comparison.answer,
          region: message.comparison.regions.join(" ↔ "),
          queries: message.comparison.queries,
          results: message.comparison.results,
          grounded: true,
        }];
      }
      if (message.spatial) {
        return [...current, {
          source_id: message.id,
          ...message.spatial.report_material,
        }];
      }
      return [...current, {
        source_id: message.id,
        question: message.query!.question,
        answer: message.query!.answer,
        region: message.query!.region,
        queries: message.query!.queries,
        results: message.query!.results,
        grounded: true,
        scope: message.query!.scope,
      }];
    });
  };

  const addSpatialMaterial = (material: ReportMaterial) => {
    setMaterials((current) => [
      ...current.filter((item) => item.source_id !== material.source_id),
      material,
    ]);
  };

  const keepTemporarySpatialLayer = (layer: SpatialOperationResult) => {
    setTemporarySpatialLayers((current) => upsertTemporaryLayer(current, layer));
    notify(t.layerKept(layer.name), "success");
  };

  const removeTemporarySpatialLayer = (operationId: string) => {
    setTemporarySpatialLayers((current) => current.filter((item) => item.operation_id !== operationId));
    setActiveSpatialOperations((current) => current.filter((item) => item.operation_id !== operationId));
  };

  const receiveSpatialOperation = (operation: SpatialOperationResult) => {
    const state = spatialStateFromOperation(operation);
    setActiveSpatialOperations([operation]);
    setSpatialRegion(state.region);
    setSpatialContext(state.context);
    setSpatialMetric(state.metric);
    setSpatialGrades(state.grades);
    setSpatialFocusNames(state.focusNames);
    setSpatialOpen(true);
  };

  const toggleMcpMaterial = (material: ReportMaterial) => {
    setMaterials((current) => (
      current.some((item) => item.source_id === material.source_id)
        ? current.filter((item) => item.source_id !== material.source_id)
        : [...current, material]
    ));
  };

  const shareSpatialSelection = (analysis: SpatialSelectionAnalysis) => {
    const id = `selection:${analysis.selection_id}`;
    setAnalysisContext((current) => ({
      ...current,
      region: analysis.region,
      selection: {
        id: analysis.selection_id,
        metric: analysis.metric.id,
        grades: analysis.grades || [],
        geometry: analysis.geometry,
      },
    }));
    setMessages((current) => [
      ...current.filter((message) => message.id !== id),
      {
        id,
        role: "assistant",
        kind: "spatial",
        text: t.selectionMessageTitle,
        spatial: analysis,
        region: analysis.region,
      },
    ]);
  };

  const removeSpatialMaterial = (sourceId: string) => {
    setMaterials((current) => current.filter((item) => item.source_id !== sourceId));
  };

  const reviseReport = async (
    reportMessage: ChatMessage,
    section: string,
    instruction: string,
  ) => {
    if (!reportMessage.report) return;
    const id = messageId();
    setMessages((current) => [...current, {
      id,
      role: "assistant",
      kind: "loading",
      text: t.revisingSection(section),
    }]);
    try {
      const revision = await api.revise(reportMessage.report.job_id, { section, instruction });
      if (!("revision" in revision)) {
        const report = await refreshReport(reportMessage.report.job_id, reportMessage.id);
        if (["queued", "running"].includes(report.status)) {
          subscribeReport(report.job_id, reportMessage.id);
        }
        patchMessage(id, {
          kind: "text",
          text: t.revisionQueued,
        });
        return;
      }
      const report = await api.report(reportMessage.report.job_id);
      const preview = (await api.preview(reportMessage.report.job_id)).markdown;
      const provenance = await api.provenance(reportMessage.report.job_id).catch(() => []);
      patchMessage(reportMessage.id, { report, preview, provenance });
      patchMessage(id, {
        kind: "text",
        text: t.revisionSaved(revision.section),
      });
    } catch (error) {
      patchMessage(id, {
        kind: "error",
        text: error instanceof Error ? error.message : t.revisionFailed,
      });
    }
  };

  const saveDirectReport = async (reportMessage: ChatMessage, markdown: string) => {
    if (!reportMessage.report) return;
    const jobId = reportMessage.report.job_id;
    const saved = await api.saveReportContent(jobId, markdown);
    if (!("revision" in saved)) {
      const report = await refreshReport(jobId, reportMessage.id);
      if (["queued", "running"].includes(report.status)) {
        subscribeReport(jobId, reportMessage.id);
      }
      return;
    }
    const [report, previewResult, provenance] = await Promise.all([
      api.report(jobId),
      api.preview(jobId),
      api.provenance(jobId).catch(() => []),
    ]);
    patchMessage(reportMessage.id, {
      report,
      preview: previewResult.markdown,
      provenance,
    });
  };

  const submitPrompt = async (rawPrompt: string) => {
    const prompt = rawPrompt.trim();
    if (!prompt || sending) return;
    const history = messages.flatMap<ChatHistoryItem>((message) => {
      if (message.role === "user" && message.text) {
        return [{ role: "user", content: message.text }];
      }
      if (message.role === "assistant" && message.kind === "query" && message.query?.answer) {
        return [{ role: "assistant", content: message.query.answer }];
      }
      if (message.role === "assistant" && message.kind === "text" && message.text) {
        return [{ role: "assistant", content: message.text }];
      }
      return [];
    }).map((item) => ({ ...item, content: item.content.slice(0, 2000) })).slice(-6);
    const resolvedRegion = resolveRegionFromPrompt(prompt, regions, sido);
    const comparisonRequest = /(비교|대비|\bcompare\b|\bcomparison\b|\bversus\b|\bvs\.?\b)/i.test(prompt);
    const mentionedRegions = resolveRegionsFromPrompt(prompt, regions);
    const comparisonTargets = comparisonRequest
      ? mentionedRegions.length >= 2
        ? mentionedRegions.map((item) => item.label)
        : mentionedRegions.length === 1 && mentionedRegions[0].label !== region
          ? [region, mentionedRegions[0].label].filter((item): item is string => Boolean(item))
          : []
      : [];
    const changesPrimaryRegion = Boolean(resolvedRegion && !comparisonRequest);
    const targetRegion = changesPrimaryRegion ? resolvedRegion!.label : region;
    const regionChanged = Boolean(changesPrimaryRegion && resolvedRegion!.label !== region);
    const nextComparisonRegions = comparisonTargets.length >= 2
      ? comparisonTargets.filter((item) => item !== targetRegion)
      : changesPrimaryRegion
        ? []
        : analysisContext.comparison_regions;
    const nextAnalysisContext: AnalysisContext = {
      region: targetRegion,
      grades: gradesFromPrompt(prompt, analysisContext.grades),
      comparison_regions: nextComparisonRegions,
      selection: changesPrimaryRegion ? null : analysisContext.selection,
    };
    const latestReport = [...messages].reverse().find((message) => (
      message.kind === "report" && message.report?.status === "completed" && message.preview
    ));
    const revisionSection = latestReport
      ? resolveRevisionSection(prompt, latestReport.preview || "")
      : null;
    setSending(true);
    setInput("");
    setMessages((current) => [...current, {
      id: messageId(),
      role: "user",
      kind: "text",
      text: prompt,
    }]);
    setAnalysisContext(nextAnalysisContext);
    if (changesPrimaryRegion && resolvedRegion) {
      setSido(resolvedRegion.sido);
      setDistrict(resolvedRegion.district);
      if (regionChanged) {
        setMessages((current) => [...current, {
          id: messageId(),
          role: "assistant",
          kind: "text",
          text: t.regionChanged(resolvedRegion.label),
        }]);
      }
    }
    if (latestReport && revisionSection) {
      await reviseReport(latestReport, revisionSection, prompt);
    } else if (latestReport && isRevisionRequest(prompt)) {
      setMessages((current) => [...current, {
        id: messageId(),
        role: "assistant",
        kind: "error",
        text: t.revisionSectionMissing,
      }]);
    } else if (isReportRequest(prompt)) {
      if (isExplicitReportCommand(prompt)) {
        await startReport(targetRegion);
      } else {
        setReportSetupRegion(targetRegion || region);
        setReportSetupOpen(true);
      }
    } else if (comparisonRequest && comparisonTargets.length >= 2) {
      await compareData(prompt, comparisonTargets);
    } else if (resolvedRegion && isRegionSelectionRequest(prompt)) {
      if (!regionChanged) {
        setMessages((current) => [...current, {
          id: messageId(),
          role: "assistant",
          kind: "text",
          text: t.regionAlreadySet(resolvedRegion.label),
        }]);
      }
    } else if (
      prompt.startsWith("/공간분석")
      || prompt.startsWith("/공간 작업실")
      || /^\/(?:spatial|map)\b/i.test(prompt)
    ) {
      setSpatialContext(t.spatialContextSelected);
      setSpatialOpen(true);
      setMessages((current) => [...current, {
        id: messageId(),
        role: "assistant",
        kind: "text",
        text: t.spatialOpenedText,
      }]);
    } else {
      const metricDefinition = metricDefinitionFromPrompt(prompt);
      if (metricDefinition === "ambiguous") {
        setMetricClarification({
          question: prompt,
          region: targetRegion,
          history,
          context: nextAnalysisContext,
        });
        setSending(false);
        return;
      }
      const resolvedContext: AnalysisContext = metricDefinition
        ? { ...nextAnalysisContext, metric_definition: metricDefinition }
        : nextAnalysisContext;
      setAnalysisContext(resolvedContext);
      await askData(prompt, targetRegion, history, resolvedContext);
    }
    setSending(false);
  };

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    await submitPrompt(input);
  };

  const onComposerKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  const changeSido = (value: string) => {
    setSido(value);
    setDistrict("");
  };

  const resolveMetricClarification = async (
    metricDefinition: "high_risk_ratio" | "high_risk_share",
  ) => {
    const pending = metricClarification;
    if (!pending) return;
    const context = { ...pending.context, metric_definition: metricDefinition };
    setMetricClarification(null);
    setAnalysisContext(context);
    setSending(true);
    await askData(pending.question, pending.region, pending.history, context);
    setSending(false);
  };

  const startSpatialResize = (event: ReactMouseEvent<HTMLElement>) => {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = spatialWidth;
    const move = (moveEvent: MouseEvent) => {
      setSpatialWidth(clampSpatialWidth(
        startWidth + startX - moveEvent.clientX,
        window.innerWidth,
      ));
    };
    const stop = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", stop);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", stop);
  };

  const handleAuthenticated = async (user: AuthUser) => {
    setAuthUser(user);
    await loadRegions();
  };

  const chatDensity = spatialOpen
    ? chatDensityForLayout(viewportWidth, spatialWidth)
    : "full";

  if (!healthSettled) {
    return <div className="app-boot-shell" aria-busy="true" />;
  }

  if (authRequired && !authUser) {
    return <LoginScreen locale={locale} onAuthenticated={async (user) => {
      await handleAuthenticated(user);
    }} />;
  }

  return (
    <div
      className="chat-app"
      style={{
        "--spatial-width": `${spatialWidth}px`,
      } as CSSProperties}
    >
      <aside className={`chat-sidebar ${sidebarOpen ? "mobile-open" : ""}`} aria-label={t.navAria}>
        <a className="product-mark" href="/" aria-label={t.refreshAria}>
          <span>{t.agentName}</span>
        </a>
        {sidebarOpen && <button
          className="sidebar-close"
          type="button"
          aria-label={t.closeNavAria}
          onClick={() => setSidebarOpen(false)}
        >{t.closeNav}</button>}
        <button className="new-chat" onClick={() => {
          setConversationId(newConversationId());
          setMessages([]);
          setMaterials([]);
          setAnalysisContext({ region, grades: [], comparison_regions: [] });
          setSidebarOpen(false);
        }}>
          <Plus size={17} /> {t.newChat}
        </button>
        <div className="sidebar-section">
          <small>{t.currentChat}</small>
          <div className="thread-item active"><MessageSquare size={16} /> {t.agentName}</div>
          <button className="spatial-launch" aria-label={t.openSpatialAria} onClick={() => {
            openSpatial(region);
            setSidebarOpen(false);
          }}>
            <Map size={16} /><span><strong>{t.spatialAnalysis}</strong><small>{t.spatialSubtitle}</small></span>
          </button>
          <button className="history-launch" aria-label={t.openHistoryAria} onClick={() => {
            openHistory();
            setSidebarOpen(false);
          }}>
            <History size={16} /><span><strong>{t.historyTitle}</strong><small>{t.historySubtitle}</small></span>
          </button>
          <button className="history-launch" aria-label={t.openUsageGuideAria} onClick={() => {
            setHelpOpen(true);
            setSidebarOpen(false);
          }}>
            <CircleHelp size={16} /><span><strong>{t.usageGuideTitle}</strong><small>{t.usageGuideSubtitle}</small></span>
          </button>
        </div>
        <div className="source-card">
          <div><Database size={16} /><strong>{t.sourceConnected}</strong></div>
          <p>{t.duckdbTable}</p>
          <p>{t.gpkgLayer}</p>
        </div>
        <div className="sidebar-foot"><ShieldCheck size={15} /> {t.sidebarFoot}</div>
      </aside>
      {sidebarOpen && <button
        className="sidebar-scrim"
        type="button"
        aria-label={t.closeNavScrimAria}
        onClick={() => setSidebarOpen(false)}
      />}

      <main
        className={`chat-main ${spatialOpen ? "spatial-active" : ""} chat-density-${chatDensity}`}
        data-chat-density={chatDensity}
      >
        <header className="chat-header">
          <button
            className="mobile-menu"
            aria-label={sidebarOpen ? t.closeMenuAria : t.openMenuAria}
            aria-expanded={sidebarOpen}
            onClick={() => setSidebarOpen((current) => !current)}
          >
            {sidebarOpen ? t.menuClose : t.menuOpen}
          </button>
          <div className="chat-title">
            <div><h1>{t.agentName}</h1></div>
          </div>
          <button className="header-map-button header-control" aria-label={t.showSpatialAria} onClick={() => openSpatial(region)}>
            <Layers3 size={15} /> {t.spatialAnalysis}
          </button>
          <div className={`region-picker header-control ${sido ? "equal-columns" : "national"}`}>
            <label>
              <span className="sr-only">{t.regionLevelLabel}</span>
              <select className="region-select" value={sido} onChange={(event) => changeSido(event.target.value)}>
                <option value="">{t.allRegions}</option>
                {regions.map((item) => <option key={item.name}>{item.name}</option>)}
              </select>
              <ChevronDown size={13} />
            </label>
            {sido && <label>
              <span className="sr-only">{t.districtLevelLabel}</span>
              <select className="region-select" value={district} onChange={(event) => setDistrict(event.target.value)}>
                <option value="">{t.allDistricts}</option>
                {(selected?.districts || []).map((name) => <option value={name} key={name}>{displayRegionName(name)}</option>)}
              </select>
              <ChevronDown size={13} />
            </label>}
          </div>
          {authUser && <div className="account-menu">
            <button className="account-summary header-control" type="button" aria-label={t.accountMenuAria} onClick={() => setAccountOpen((current) => !current)}>
              <span>{authUser.username.slice(0, 1).toUpperCase()}</span>
              <div><strong>{authUser.username}</strong><small>{authUser.role === "admin" ? t.roleAdmin : t.roleUser}</small></div>
              <ChevronDown size={13} />
            </button>
            {accountOpen && <div className="account-popover">
              <button type="button" onClick={() => {
                setAccountSettingsOpen(true);
                setAccountOpen(false);
              }}>{t.accountSettings}</button>
              {authUser.role === "admin" && <button type="button" onClick={() => {
                setAdminOpen(true);
                setAccountOpen(false);
              }}>{t.adminUsers}</button>}
              <button type="button" onClick={async () => {
                await api.logout();
                setAccountOpen(false);
                setAuthUser(null);
                setAuthRequired(true);
              }}>{t.logout}</button>
            </div>}
          </div>}
        </header>

        <div className="chat-minimized-summary" aria-hidden="true">
          <strong>{t.minimizedChat}</strong>
          <span>{messages.length}</span>
          <small>{t.minimizedSpatial}</small>
        </div>

        <section className="chat-scroll" aria-label={t.chatContentAria}>
          <div className="chat-column">
            {demoMode && (
              <div className="demo-banner" role="status" aria-label={t.demoBannerAria}>
                <div className="demo-banner-badge">
                  <Sparkles size={14} />
                  <strong>{t.demoBannerTitle}</strong>
                </div>
                <p className="demo-banner-note">{t.demoBannerNote}</p>
                <div className="demo-starter-row" aria-label={t.demoStartersAria}>
                  {DEMO_STARTERS[locale].map((starter) => (
                    <button
                      key={starter}
                      type="button"
                      className="demo-starter-button"
                      disabled={sending}
                      onClick={() => {
                        setInput(starter);
                        void submitPrompt(starter);
                      }}
                    >
                      {starter}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {loadError && <div className="notice error"><CircleAlert size={16} /> {loadError}</div>}
            {messages.length === 0 && <Welcome locale={locale} region={region ? displayRegionName(region) : null} onSelect={setInput} />}
            {messages.map((message) => (
              <ChatTurn
                key={message.id}
                message={message}
                locale={locale}
                demoMode={demoMode}
                region={message.region ?? region}
                materialSelected={materials.some((item) => item.source_id === message.id)}
                selectedMaterialIds={materials.map((item) => item.source_id)}
                onToggleMaterial={() => toggleMaterial(message)}
                onToggleMcpMaterial={toggleMcpMaterial}
                onOpenMap={openSpatial}
                onSaveReport={(markdown) => saveDirectReport(message, markdown)}
                onCancelReport={() => cancelReport(message)}
                onRetryReport={() => retryReport(message)}
                onCancelQuery={() => cancelDataQuery(message)}
                onRetryQuery={() => retryDataQuery(message)}
                onCopyQuery={() => copyQuery(message)}
                onOpenSpatialOperation={(operation) => {
                  setActiveSpatialOperations([operation]);
                  setSpatialRegion(operation.region);
                  setSpatialOpen(true);
                }}
                onKeepSpatialLayer={keepTemporarySpatialLayer}
              />
            ))}
            <div ref={streamEnd} />
          </div>
        </section>

        <div className={`composer-dock ${spatialOpen ? "spatial-active" : ""}`}>
          <div className="chat-column">
            <div className="command-strip">
              <span>{t.quickCommands}</span>
              {STARTERS[locale].map((starter) => (
                <button key={starter} onClick={() => setInput(starter)}>{starter}</button>
              ))}
            </div>
            {(analysisContext.grades.length > 0
              || analysisContext.comparison_regions.length > 0
              || materials.length > 0) && <div className="analysis-memory">
              <span><Radar size={12} /> {t.analysisMemory}</span>
              {analysisContext.grades.length > 0 && <b>{locale === "en" ? `Grades ${analysisContext.grades.join("·")}` : `${analysisContext.grades.join("·")}${t.gradeSuffix}`}</b>}
              {analysisContext.comparison_regions.map((name) => <b key={name}>{t.comparePrefix}{displayRegionName(name)}</b>)}
              {materials.length > 0 && <button
                type="button"
                className="material-memory"
                aria-label={t.openMaterialsAria}
                onClick={() => {
                  setReportSetupRegion(region);
                  setReportSetupOpen(true);
                }}
              ><BookMarked size={11} /> {t.materialsCount(materials.length)}</button>}
            </div>}
            <form className="chat-composer" onSubmit={submit}>
              <textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={onComposerKeyDown}
                placeholder={t.composerPlaceholder}
                rows={1}
              />
              <div className="composer-line">
                <div className="composer-sources">
                  <span><Database size={13} /> DuckDB</span>
                  <span><Layers3 size={13} /> GPKG</span>
                  <span className="current-region">{region ? displayRegionName(region) : t.allRegions}</span>
                </div>
                <button className="send-button" aria-label={t.sendAria} disabled={!input.trim() || sending}>
                  {t.send}
                </button>
              </div>
            </form>
            <p className="composer-note">{t.composerNote}</p>
          </div>
        </div>
      </main>
      {spatialOpen && <>
        <div
          className="pane-resizer spatial-resizer"
          role="separator"
          aria-label={t.resizeSpatialAria}
          aria-orientation="vertical"
          aria-valuemin={SPATIAL_MIN_WIDTH}
          aria-valuemax={spatialMaxWidth(window.innerWidth)}
          aria-valuenow={spatialWidth}
          tabIndex={0}
          onMouseDown={startSpatialResize}
          onKeyDown={(event) => {
            if (event.key === "ArrowLeft") setSpatialWidth((width) => clampSpatialWidth(
              width - 16,
              window.innerWidth,
            ));
            if (event.key === "ArrowRight") setSpatialWidth((width) => clampSpatialWidth(
              width + 16,
              window.innerWidth,
            ));
          }}
        />
        <Suspense fallback={<div className="spatial-loading-shell">{t.spatialLoadingFallback}</div>}>
          <SpatialStudio
            region={spatialRegion || region}
            context={spatialContext}
            focusGrades={spatialGrades}
            focusNames={spatialFocusNames}
            focusMetric={spatialMetric}
            locale={locale}
            demoMode={demoMode}
            reportMaterialIds={materials.map((item) => item.source_id)}
            onClose={() => {
              setSpatialOpen(false);
              setSpatialRegion(null);
              setSpatialFocusNames([]);
            }}
            onAsk={(question) => setInput(question)}
            onShareSelection={shareSpatialSelection}
            onAddReportMaterial={addSpatialMaterial}
            onRemoveReportMaterial={removeSpatialMaterial}
            operationLayers={[
              ...temporarySpatialLayers,
              ...activeSpatialOperations.filter((item) => !temporarySpatialLayers.some(
                (saved) => saved.operation_id === item.operation_id,
              )),
            ]}
            temporaryLayerIds={temporarySpatialLayers.map((item) => item.operation_id)}
            onKeepOperationLayer={keepTemporarySpatialLayer}
            onRemoveOperationLayer={removeTemporarySpatialLayer}
            onSpatialOperation={receiveSpatialOperation}
            onRegionChange={(scenarioRegion) => {
              const [scenarioSido, ...scenarioDistrictParts] = scenarioRegion.split(" ");
              setSido(scenarioSido);
              setDistrict(scenarioDistrictParts.join(" "));
              setSpatialRegion(scenarioRegion);
              setAnalysisContext((current) => ({
                ...current,
                region: scenarioRegion,
                comparison_regions: [],
                selection: null,
              }));
            }}
          />
        </Suspense>
      </>}
      {historyOpen && <AnalysisHistoryPanel
        locale={locale}
        entries={historyEntries}
        loading={historyLoading}
        error={historyError}
        onClose={() => setHistoryOpen(false)}
        onRestore={restoreConversation}
        onDelete={deleteConversation}
      />}
      {helpOpen && <UsageGuideDialog locale={locale} onClose={() => setHelpOpen(false)} />}
      {metricClarification && <MetricClarificationDialog
        locale={locale}
        onClose={() => setMetricClarification(null)}
        onSelect={(metricDefinition) => void resolveMetricClarification(metricDefinition)}
      />}
      {adminOpen && <AdminUserPanel locale={locale} region={region} onClose={() => setAdminOpen(false)} />}
      {accountSettingsOpen && authUser && <AccountSettingsPanel
        locale={locale}
        user={authUser}
        onClose={() => setAccountSettingsOpen(false)}
        onNotify={notify}
      />}
      {reportSetupOpen && <ReportSetupDialog
        locale={locale}
        demoMode={demoMode}
        region={reportSetupRegion}
        materials={materials}
        options={reportOptions}
        onMaterialsChange={setMaterials}
        onOptionsChange={setReportOptions}
        onClose={() => setReportSetupOpen(false)}
        onGenerate={() => {
          setReportSetupOpen(false);
          startReport(reportSetupRegion, reportOptions);
        }}
      />}
      {authRequired && authUser && <LoginScreen locale={locale} reauth onAuthenticated={handleAuthenticated} />}
      {toast && <div className={`toast ${toast.tone}`} role="status" aria-live="polite">
        {toast.tone === "error" ? <CircleAlert size={17} /> : <Check size={17} />}
        <span>{toast.message}</span>
        <button type="button" aria-label={t.closeToastAria} onClick={() => setToast(null)}><X size={14} /></button>
      </div>}
    </div>
  );
}

function ReportSetupDialog({
  locale = "ko",
  demoMode = false,
  region,
  materials,
  options,
  onMaterialsChange,
  onOptionsChange,
  onClose,
  onGenerate,
}: {
  locale?: Locale;
  demoMode?: boolean;
  region: string | null;
  materials: ReportMaterial[];
  options: ReportOptions;
  onMaterialsChange: (materials: ReportMaterial[]) => void;
  onOptionsChange: (options: ReportOptions) => void;
  onClose: () => void;
  onGenerate: () => void;
}) {
  const t = UI_TEXT[locale];
  const dialogRef = useDialogKeyboard(onClose);
  const dialogDrag = useDraggableDialog(dialogRef);

  const move = (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= materials.length) return;
    const next = [...materials];
    [next[index], next[target]] = [next[target], next[index]];
    onMaterialsChange(next);
  };
  const toggleOption = (key: keyof ReportOptions) => {
    onOptionsChange({ ...options, [key]: !options[key] });
  };

  return <div className="report-setup-overlay" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <section
      ref={dialogRef}
      className={`report-setup-dialog${dialogDrag.dragging ? " is-dragging" : ""}`}
      style={{ transform: `translate3d(${dialogDrag.offset.x}px, ${dialogDrag.offset.y}px, 0)` }}
      role="dialog"
      aria-modal="true"
      aria-label={t.reportSetupAria}
    >
      <header onPointerDown={dialogDrag.start}>
        <div>
          <small>REPORT COMPOSER</small>
          <h2>{t.reportSetupTitle}</h2>
          <p>{t.reportSetupSubtitle(region ? displayRegionName(region) : t.allRegions, materials.length)}</p>
        </div>
        <button type="button" aria-label={t.reportSetupCloseAria} onClick={onClose}><X size={17} /></button>
      </header>
      <div className="report-setup-content">
        <section className="report-material-basket" aria-label={t.reportMaterialsAria}>
          <div className="report-setup-section-title">
            <strong>{t.reportMaterialsTitle}</strong>
            <span>{materials.length}/10</span>
          </div>
          {materials.length === 0
            ? <p className="report-material-empty">{t.reportMaterialsEmpty}</p>
            : materials.map((material, index) => <article key={material.source_id}>
              <span>{String(index + 1).padStart(2, "0")}</span>
              <div><strong>{material.question}</strong><p>{material.answer}</p></div>
              <div className="report-material-actions">
                <button
                  type="button"
                  aria-label={locale === "en" ? `Move ${material.question} up` : `${material.question} 위로 이동`}
                  disabled={index === 0}
                  onClick={() => move(index, -1)}
                ><ArrowUp size={14} /></button>
                <button
                  type="button"
                  aria-label={locale === "en" ? `Move ${material.question} down` : `${material.question} 아래로 이동`}
                  disabled={index === materials.length - 1}
                  onClick={() => move(index, 1)}
                ><ChevronDown size={14} /></button>
                <button
                  type="button"
                  aria-label={locale === "en" ? `Remove ${material.question}` : `${material.question} 삭제`}
                  onClick={() => onMaterialsChange(materials.filter((_, itemIndex) => itemIndex !== index))}
                ><X size={14} /></button>
              </div>
            </article>)}
        </section>
        <fieldset className="report-options">
          <legend>{t.reportOptionsLegend}</legend>
          <label>
            <input type="checkbox" checked={options.use_llm} onChange={() => toggleOption("use_llm")} />
            <span><strong>{t.reportOptLlmTitle}</strong><small>{t.reportOptLlmDesc}</small></span>
          </label>
          <label>
            <input type="checkbox" checked={options.use_judge} onChange={() => toggleOption("use_judge")} />
            <span><strong>{t.reportOptJudgeTitle}</strong><small>{t.reportOptJudgeDesc}</small></span>
          </label>
          {!demoMode && <label>
            <input aria-label={t.reportOptHwpxTitle} type="checkbox" checked={options.make_hwpx} onChange={() => toggleOption("make_hwpx")} />
            <span><strong>{t.reportOptHwpxTitle}</strong><small>{t.reportOptHwpxDesc}</small></span>
          </label>}
        </fieldset>
      </div>
      <footer>
        <button type="button" onClick={onClose}>{t.reportSetupCancel}</button>
        <button type="button" className="primary" onClick={onGenerate}>{t.reportSetupConfirm}</button>
      </footer>
    </section>
  </div>;
}

function LoginScreen({
  locale = "ko",
  onAuthenticated,
  reauth = false,
}: {
  locale?: Locale;
  onAuthenticated: (user: AuthUser) => Promise<void>;
  reauth?: boolean;
}) {
  const isEn = locale === "en";
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const authenticated = await api.login(username, password);
      await onAuthenticated(authenticated.user);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : (isEn ? "Sign in failed." : "로그인에 실패했습니다."));
    } finally {
      setSubmitting(false);
    }
  };

  const form = <form onSubmit={submit}>
    <div className="login-kicker">{reauth ? "SESSION EXPIRED" : "SECURE WORKSPACE"}</div>
    <h2>{reauth ? (isEn ? "Reconnect your session" : "세션을 다시 연결해 주세요") : (isEn ? "Sign In" : "관리자 로그인")}</h2>
    <p>{reauth
      ? (isEn ? "Your unsaved work is preserved. Sign in again to continue." : "작성 중인 내용은 그대로 유지됩니다. 다시 로그인하면 현재 작업을 이어갈 수 있습니다.")
      : (isEn ? "Sign in with an authorized account to access Coastal Hazard Agent." : "승인된 계정으로 연안재해 에이전트에 접속하세요.")}</p>
    <label>
      <span>{isEn ? "Username" : "아이디"}</span>
      <input value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" required />
    </label>
    <label>
      <span>{isEn ? "Password" : "비밀번호"}</span>
      <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required />
    </label>
    {error && <div className="login-error" role="alert">{error}</div>}
    <button type="submit" disabled={submitting}>{submitting ? (isEn ? "Verifying…" : "확인 중…") : reauth ? (isEn ? "Sign In Again" : "다시 로그인") : (isEn ? "Sign In" : "로그인")}</button>
    <small>{reauth
      ? (isEn ? "Your current conversation and map workspace remain open." : "재인증하는 동안 현재 대화와 분석 화면은 닫히지 않습니다.")
      : (isEn ? "Access logs and analysis sessions are securely isolated per account." : "접속 기록과 분석 작업은 계정별로 안전하게 분리·저장됩니다.")}</small>
  </form>;

  if (reauth) {
    return <div className="reauth-overlay">
      <section className="login-panel reauth-dialog" role="dialog" aria-modal="true" aria-label={isEn ? "Session Re-authentication" : "세션 재인증"}>
        {form}
      </section>
    </div>;
  }

  return <main className="login-shell">
    <section className="login-brand" aria-label={isEn ? "Service Overview" : "서비스 소개"}>
      <div>
        <p>COASTAL RISK INTELLIGENCE</p>
        <h1>{isEn ? <>Data-Grounded<br />Coastal Decisions</> : <>데이터에 근거한<br />연안재해 의사결정</>}</h1>
        <span>{isEn
          ? "Query spatial datasets, verify metrics, and generate evidence-backed reports in one unified workspace."
          : "공간자료 조회부터 분석, 검증, 보고서 작성까지 하나의 작업 공간에서 수행합니다."}</span>
      </div>
    </section>
    <section className="login-panel">
      {form}
    </section>
  </main>;
}

function auditActionLabel(action: string, locale: Locale = "ko") {
  return AUDIT_ACTION_LABELS[locale][action] || action;
}

function AccountSettingsPanel({
  locale = "ko",
  user,
  onClose,
  onNotify,
}: {
  locale?: Locale;
  user: AuthUser;
  onClose: () => void;
  onNotify: (message: string, tone?: "success" | "error" | "info") => void;
}) {
  const isEn = locale === "en";
  const [sessions, setSessions] = useState<UserSession[]>([]);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const dialogRef = useDialogKeyboard(onClose);

  useEffect(() => {
    api.sessions()
      .then(setSessions)
      .catch((caught) => setError(
        caught instanceof Error ? caught.message : (isEn ? "Failed to load sessions." : "세션 목록을 불러오지 못했습니다."),
      ));
  }, [isEn]);

  const changePassword = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      onNotify(isEn ? "Password updated." : "비밀번호를 변경했습니다.", "success");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : (isEn ? "Failed to update password." : "비밀번호를 변경하지 못했습니다."));
    } finally {
      setSubmitting(false);
    }
  };

  const revoke = async (session: UserSession) => {
    setError("");
    try {
      await api.revokeSession(session.id);
      setSessions((current) => current.filter((item) => item.id !== session.id));
      onNotify(isEn ? "Session revoked." : "선택한 세션을 종료했습니다.", "success");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : (isEn ? "Failed to revoke session." : "세션을 종료하지 못했습니다."));
    }
  };

  return <div className="account-settings-overlay" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <section ref={dialogRef} className="account-settings-dialog" role="dialog" aria-modal="true" aria-label={isEn ? "Account Settings" : "계정 설정"}>
      <header>
        <div><small>ACCOUNT SECURITY</small><h2>{isEn ? "Account Settings" : "계정 설정"}</h2><p>{user.username}</p></div>
        <button type="button" onClick={onClose}>{isEn ? "Close" : "닫기"}</button>
      </header>
      <form onSubmit={changePassword}>
        <h3>{isEn ? "Change Password" : "비밀번호 변경"}</h3>
        <label><span>{isEn ? "Current Password" : "현재 비밀번호"}</span><input aria-label={isEn ? "Current Password" : "현재 비밀번호"} type="password" minLength={8} value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required /></label>
        <label><span>{isEn ? "New Password" : "새 비밀번호"}</span><input aria-label={isEn ? "New Password" : "새 비밀번호"} type="password" minLength={8} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required /></label>
        <button type="submit" disabled={submitting}>{submitting ? (isEn ? "Updating…" : "변경 중") : (isEn ? "Change Password" : "비밀번호 변경")}</button>
      </form>
      <section className="account-sessions" aria-label={isEn ? "Active Sessions" : "로그인 세션"}>
        <h3>{isEn ? "Active Sessions" : "로그인 세션"}</h3>
        {sessions.map((session) => <article key={session.id}>
          <div>
            <strong>{session.created_ip || (isEn ? "Internal Network" : "내부 네트워크")} {session.current && <b>{isEn ? "Current" : "현재"}</b>}</strong>
            <small>{isEn
              ? `Signed in ${formatHistoryTime(session.created_at, locale)} · Expires ${formatHistoryTime(session.expires_at, locale)}`
              : `${formatHistoryTime(session.created_at, locale)} 접속 · ${formatHistoryTime(session.expires_at, locale)} 만료`}</small>
          </div>
          {!session.current && <button type="button" aria-label={isEn ? `Revoke session ${session.created_ip || "unknown"}` : `${session.created_ip || "알 수 없는 위치"} 세션 종료`} onClick={() => revoke(session)}>{isEn ? "Revoke" : "종료"}</button>}
        </article>)}
      </section>
      {error && <div className="admin-error" role="alert">{error}</div>}
    </section>
  </div>;
}

function MetricClarificationDialog({
  locale = "ko",
  onClose,
  onSelect,
}: {
  locale?: Locale;
  onClose: () => void;
  onSelect: (metric: "high_risk_ratio" | "high_risk_share") => void;
}) {
  const t = UI_TEXT[locale];
  const dialogRef = useDialogKeyboard(onClose);
  return <div className="metric-overlay" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <section ref={dialogRef} className="metric-clarification" role="dialog" aria-modal="true" aria-label={t.metricClarificationAria}>
      <header><div><small>METRIC CHECK</small><h2>{t.metricClarificationTitle}</h2></div><button type="button" onClick={onClose}>{t.closeNav}</button></header>
      <p>{t.metricClarificationDesc}</p>
      <div className="metric-choice-grid">
        <button type="button" onClick={() => onSelect("high_risk_ratio")}>
          <span>{t.metricRatioBadge}</span><strong>{t.metricRatioTitle}</strong>
          <small>{t.metricRatioDesc}</small>
          <code>{t.metricUnitCode}</code>
        </button>
        <button type="button" onClick={() => onSelect("high_risk_share")}>
          <span>{t.metricShareBadge}</span><strong>{t.metricShareTitle}</strong>
          <small>{t.metricShareDesc}</small>
          <code>{t.metricUnitCode}</code>
        </button>
      </div>
    </section>
  </div>;
}

function UsageGuideDialog({ locale = "ko", onClose }: { locale?: Locale; onClose: () => void }) {
  const t = UI_TEXT[locale];
  const dialogRef = useDialogKeyboard(onClose);
  return <div className="metric-overlay" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <section ref={dialogRef} className="metric-catalog usage-guide detailed" role="dialog" aria-modal="true" aria-label={t.usageGuideAria}>
      <UsageGuideContent locale={locale} onClose={onClose} />
    </section>
  </div>;
}

function AdminUserPanel({ locale = "ko", region, onClose }: { locale?: Locale; region: string | null; onClose: () => void }) {
  const isEn = locale === "en";
  const t = UI_TEXT[locale];
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [reportJobs, setReportJobs] = useState<AdminReportJob[]>([]);
  const [dataQuality, setDataQuality] = useState<DataQualityReport | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"admin" | "user">("user");
  const [resetUserId, setResetUserId] = useState("");
  const [resetPassword, setResetPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const dialogRef = useDialogKeyboard(onClose);

  const refreshAuditLogs = () => api.adminAuditLogs()
    .then(setAuditLogs)
    .catch(() => undefined);

  useEffect(() => {
    api.adminUsers()
      .then(setUsers)
      .catch((caught) => setError(caught instanceof Error ? caught.message : (isEn ? "Failed to load users." : "사용자 목록을 불러오지 못했습니다.")))
      .finally(() => setLoading(false));
    void refreshAuditLogs();
    api.adminReportJobs().then(setReportJobs).catch(() => undefined);
    api.dataQuality(region).then(setDataQuality).catch(() => undefined);
  }, [region, isEn]);

  const createUser = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      const created = await api.createUser({ username, password, role });
      setUsers((current) => [...current, {
        ...created,
        is_active: true,
        created_at: new Date().toISOString(),
      }]);
      setUsername("");
      setPassword("");
      setRole("user");
      void refreshAuditLogs();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : (isEn ? "Failed to create user." : "계정을 추가하지 못했습니다."));
    }
  };

  const toggleUser = async (user: AdminUser) => {
    setError("");
    try {
      const updated = await api.setUserActive(user.id, !user.is_active);
      setUsers((current) => current.map((item) => item.id === user.id ? updated : item));
      void refreshAuditLogs();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : (isEn ? "Failed to update user status." : "계정 상태를 변경하지 못했습니다."));
    }
  };

  const resetSelectedPassword = async (event: FormEvent) => {
    event.preventDefault();
    if (!resetUserId) return;
    setError("");
    try {
      await api.resetUserPassword(resetUserId, resetPassword);
      setResetUserId("");
      setResetPassword("");
      void refreshAuditLogs();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : (isEn ? "Failed to reset password." : "비밀번호를 재설정하지 못했습니다."));
    }
  };

  const latestDataSource = dataQuality?.sources.reduce((latest, source) => (
    !latest || new Date(source.modified_at) > new Date(latest.modified_at) ? source : latest
  ), null as DataQualityReport["sources"][number] | null) || null;

  return <div className="admin-overlay" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <section ref={dialogRef} className="admin-panel" role="dialog" aria-modal="true" aria-label={isEn ? "User Management" : "사용자 관리"}>
      <header><div><small>ACCESS CONTROL</small><h2>{isEn ? "User Management" : "사용자 관리"}</h2></div><button type="button" onClick={onClose}>{t.closeNav}</button></header>
      <form className="admin-create" onSubmit={createUser}>
        <label><span>{isEn ? "New Username" : "새 사용자 아이디"}</span><input value={username} onChange={(event) => setUsername(event.target.value)} minLength={3} required /></label>
        <label><span>{isEn ? "Temporary Password" : "임시 비밀번호"}</span><input type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required /></label>
        <label><span>{isEn ? "Role" : "권한"}</span><select value={role} onChange={(event) => setRole(event.target.value as "admin" | "user")}><option value="user">{t.roleUser}</option><option value="admin">{t.roleAdmin}</option></select></label>
        <button type="submit">{isEn ? "Create Account" : "계정 추가"}</button>
      </form>
      {error && <div className="admin-error" role="alert">{error}</div>}
      <div className="admin-users">
        {loading && <p>{isEn ? "Loading users…" : "사용자 목록을 불러오는 중입니다."}</p>}
        {!loading && users.map((user) => <article key={user.id}>
          <span className="admin-user-avatar">{user.username.slice(0, 1).toUpperCase()}</span>
          <div><strong>{user.username}</strong><small>{user.role === "admin" ? t.roleAdmin : t.roleUser}</small></div>
          <b className={`admin-user-status ${user.is_active ? "active" : "inactive"}`}>{user.is_active ? (isEn ? "Active" : "활성") : (isEn ? "Disabled" : "비활성")}</b>
          <button type="button" onClick={() => setResetUserId(user.id)}>{isEn ? "Reset Password" : "비밀번호 재설정"}</button>
          <button type="button" aria-label={isEn ? `${user.is_active ? "Disable" : "Enable"} ${user.username}` : `${user.username} 계정 ${user.is_active ? "비활성화" : "활성화"}`} onClick={() => toggleUser(user)}>{user.is_active ? (isEn ? "Disable" : "비활성화") : (isEn ? "Enable" : "활성화")}</button>
        </article>)}
      </div>
      {resetUserId && <form className="admin-password-reset" onSubmit={resetSelectedPassword}>
        <label><span>{isEn ? "New Temporary Password" : "새 임시 비밀번호"}</span><input type="password" minLength={8} value={resetPassword} onChange={(event) => setResetPassword(event.target.value)} required /></label>
        <button type="submit">{isEn ? "Apply Reset" : "재설정 적용"}</button>
        <button type="button" onClick={() => setResetUserId("")}>{t.reportEditorCancel}</button>
      </form>}
      {dataQuality && <section className="admin-quality" aria-label={isEn ? "Data Quality Diagnostics" : "데이터 품질 진단"}>
        <header><div><small>DATA QUALITY</small><h3>{isEn ? "Data Quality Diagnostics" : "데이터 품질 진단"}</h3></div><b>{dataQuality.dataset_version || (isEn ? "Unknown version" : "버전 미확인")}</b></header>
        <div className="quality-summary-grid">
          <article><span>{isEn ? "Grids" : "조회 격자"}</span><strong>{formatLocaleNumber(dataQuality.row_count, locale)}</strong><small>{isEn ? "cells" : "개"}</small></article>
          <article><span>{isEn ? "Schema" : "스키마"}</span><strong>{dataQuality.schema_column_count}</strong><small>{isEn ? "cols" : "개 컬럼"}</small></article>
          <article><span>{isEn ? "Out-of-Range" : "범위 오류"}</span><strong>{formatLocaleNumber(dataQuality.summary.invalid_grade_cells, locale)}</strong><small>{isEn ? "cells" : "건"}</small></article>
          <article className="quality-source-update"><span>{isEn ? "Last Updated" : "최근 자료 갱신"}</span><strong>{latestDataSource
            ? formatLocaleDate(latestDataSource.modified_at, locale)
            : (isEn ? "Unknown" : "미확인")}</strong><small>{latestDataSource?.name || (isEn ? "No source metadata" : "원본 파일 정보 없음")}</small></article>
        </div>
        <div className="quality-missing-list">
          <h4>{isEn ? "Top Missingness Columns" : "결측률 상위 항목"}</h4>
          {dataQuality.columns.filter((item) => item.missing_count > 0).sort((a, b) => b.missing_pct - a.missing_pct).slice(0, 6).map((item) => <div key={item.name}>
            <span>{item.name.replace("_원자료", "")}</span><i><b style={{ width: `${Math.min(100, item.missing_pct)}%` }} /></i><strong>{item.missing_pct}%</strong><small>{isEn ? `${formatLocaleNumber(item.missing_count, locale)}` : `${item.missing_count.toLocaleString()}건`}</small>
          </div>)}
          {dataQuality.columns.every((item) => item.missing_count === 0) && <p>{isEn ? "No missing values in key checked columns." : "확인한 핵심 컬럼에는 결측값이 없습니다."}</p>}
        </div>
        <div className="quality-capabilities">
          {Object.entries(dataQuality.capabilities).map(([key, capability]) => <article className={capability.supported ? "ready" : "blocked"} key={key}>
            <span>{capability.supported ? (isEn ? "Available" : "사용 가능") : (isEn ? "Data Needed" : "데이터 필요")}</span>
            <strong>{CAPABILITY_LABELS[locale][key] || key}</strong>
            <p>{capability.reason}</p>
          </article>)}
        </div>
      </section>}
      <section className="admin-jobs" aria-label={isEn ? "Report Job Queue" : "보고서 작업 현황"}>
        <header><div><small>REPORT QUEUE</small><h3>{isEn ? "Report Job Queue" : "보고서 작업 현황"}</h3></div><b>{isEn ? `Latest ${reportJobs.length}` : `최근 ${reportJobs.length}건`}</b></header>
        {reportJobs.length === 0 && <p>{isEn ? "No report jobs recorded." : "표시할 보고서 작업이 없습니다."}</p>}
        {reportJobs.map((job) => <article key={job.job_id}>
          <code>{job.job_id}</code>
          <div><strong>{job.username}</strong><small>{job.region ? displayRegionName(job.region) : t.allRegions}</small></div>
          <span>{job.stage || job.status} · {job.progress}/7</span>
        </article>)}
      </section>
      <section className="admin-audit" aria-label={isEn ? "Access & Account Audit Log" : "접속 및 계정 변경 이력"}>
        <header><div><small>AUDIT TRAIL</small><h3>{isEn ? "Audit Trail" : "접속·변경 이력"}</h3></div><b>{isEn ? `Latest ${auditLogs.length}` : `최근 ${auditLogs.length}건`}</b></header>
        {auditLogs.length === 0 && <p>{isEn ? "No admin activity recorded." : "기록된 관리자 활동이 없습니다."}</p>}
        {auditLogs.map((entry) => <article key={entry.id}>
          <span className={`audit-mark ${entry.action.endsWith("failed") ? "failed" : ""}`} />
          <div><strong>{auditActionLabel(entry.action, locale)}</strong><small>{entry.ip_address || (isEn ? "Internal" : "내부 시스템")}</small></div>
          <time>{formatHistoryTime(entry.created_at, locale)}</time>
        </article>)}
      </section>
    </section>
  </div>;
}

function AnalysisHistoryPanel({
  locale = "ko",
  entries,
  loading,
  error,
  onClose,
  onRestore,
  onDelete,
}: {
  locale?: Locale;
  entries: ConversationSummary[];
  loading: boolean;
  error: string;
  onClose: () => void;
  onRestore: (id: string) => void;
  onDelete: (id: string) => Promise<void>;
}) {
  const t = UI_TEXT[locale];
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const dialogRef = useDialogKeyboard(onClose);

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    try {
      await onDelete(id);
      setConfirmDeleteId(null);
    } finally {
      setDeletingId(null);
    }
  };

  return <div className="history-overlay" role="presentation" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <aside ref={dialogRef} className="history-panel left-drawer" role="dialog" aria-label={t.historyPanelAria} aria-modal="true">
      <header>
        <div><span><History size={18} /></span><div><small>ANALYSIS LEDGER</small><h2>{t.historyTitle}</h2></div></div>
        <button type="button" aria-label={t.historyCloseAria} onClick={onClose}>{t.closeNav}</button>
      </header>
      <div className="history-summary"><strong>{entries.length}</strong><span>{t.historyCountSuffix}</span></div>
      <div className="history-list">
        {loading && <div className="history-state"><span className="status-spinner" /> {t.historyLoading}</div>}
        {error && <div className="history-state error"><CircleAlert size={15} /> {error}</div>}
        {!loading && !error && entries.length === 0 && <div className="history-state">{t.historyEmpty}</div>}
        {!loading && entries.map((entry) => <article className="history-entry conversation" key={entry.id}>
          <div className="history-entry-top">
            <time>{formatHistoryTime(entry.updated_at, locale)}</time>
          </div>
          <h3>{displayRegionText(entry.title, entry.region ? [entry.region] : [])}</h3>
          {entry.region && <p className="history-region"><MapPinned size={12} /> {displayRegionName(entry.region)}</p>}
          {entry.summary && <p className="history-copy">{entry.summary}</p>}
          <footer>
            <span>{t.historyMsgCount(entry.message_count)}</span>
            {confirmDeleteId === entry.id ? <>
              <button type="button" className="history-cancel" onClick={() => setConfirmDeleteId(null)}>{t.reportEditorCancel}</button>
              <button
                type="button"
                className="history-delete confirm"
                aria-label={locale === "en" ? "Confirm delete conversation" : "대화 삭제 확인"}
                disabled={deletingId === entry.id}
                onClick={() => handleDelete(entry.id)}
              >{deletingId === entry.id ? t.historyDeleting : t.historyDeleteConfirm}</button>
            </> : <button
              type="button"
              className="history-delete"
              aria-label={locale === "en" ? "Delete conversation" : "대화 삭제"}
              onClick={() => setConfirmDeleteId(entry.id)}
            >{t.historyDelete}</button>}
            <button type="button" className="history-continue" aria-label={locale === "en" ? "Resume conversation" : "대화 이어서 열기"} onClick={() => onRestore(entry.id)}>{t.historyResume}</button>
          </footer>
        </article>)}
      </div>
    </aside>
  </div>;
}

function formatHistoryTime(value: string, locale: Locale = "ko") {
  return formatLocaleDateTime(value, locale);
}

function Welcome({
  locale = "ko",
  region,
  onSelect,
}: {
  locale?: Locale;
  region: string | null;
  onSelect: (value: string) => void;
}) {
  const t = UI_TEXT[locale];
  const starters = STARTERS[locale];
  return <div className="welcome">
    <div className="welcome-status">
      <span><i /> ANALYSIS READY</span>
      <b><MapPinned size={12} /> {region || t.allRegions}</b>
      <em>DuckDB + GPKG</em>
    </div>
    <div className="welcome-hero">
      <div className="welcome-copy">
        <span className="welcome-kicker">COASTAL ANALYSIS COPILOT</span>
        <h2>{t.welcomeHeadlineTop}<br />{t.welcomeHeadlineBottom}</h2>
        <p>{t.welcomeBodyPrefix}<strong>{region || t.allRegions}</strong>{t.welcomeBodySuffix}</p>
      </div>
    </div>
    <div className="starter-grid">
      <button onClick={() => onSelect(starters[0])}><span className="starter-number">01</span><Database size={19} /><span><strong>{t.starterCards[0].title}</strong><small>{t.starterCards[0].desc}</small></span><ArrowUp size={14} /></button>
      <button onClick={() => onSelect(starters[1])}><span className="starter-number">02</span><FileChartColumn size={19} /><span><strong>{t.starterCards[1].title}</strong><small>{t.starterCards[1].desc}</small></span><ArrowUp size={14} /></button>
      <button onClick={() => onSelect(starters[2])}><span className="starter-number">03</span><Sparkles size={19} /><span><strong>{t.starterCards[2].title}</strong><small>{t.starterCards[2].desc}</small></span><ArrowUp size={14} /></button>
    </div>
  </div>;
}

function ChatTurn({
  message,
  locale = "ko",
  demoMode = false,
  region,
  materialSelected,
  selectedMaterialIds,
  onToggleMaterial,
  onToggleMcpMaterial,
  onOpenMap,
  onSaveReport,
  onCancelReport,
  onRetryReport,
  onCancelQuery,
  onRetryQuery,
  onCopyQuery,
  onOpenSpatialOperation,
  onKeepSpatialLayer,
}: {
  message: ChatMessage;
  locale?: Locale;
  demoMode?: boolean;
  region: string | null;
  materialSelected: boolean;
  selectedMaterialIds: string[];
  onToggleMaterial: () => void;
  onToggleMcpMaterial: (material: ReportMaterial) => void;
  onOpenMap: (
    region: string | null,
    context?: string,
    grades?: string[],
    focusNames?: string[],
    metricId?: string,
  ) => void;
  onSaveReport: (markdown: string) => Promise<void>;
  onCancelReport: () => Promise<void>;
  onRetryReport: () => Promise<void>;
  onCancelQuery: () => void;
  onRetryQuery: () => Promise<void>;
  onCopyQuery: () => Promise<void>;
  onOpenSpatialOperation: (operation: SpatialOperationResult) => void;
  onKeepSpatialLayer: (operation: SpatialOperationResult) => void;
}) {
  const t = UI_TEXT[locale];
  const user = message.role === "user";
  return <article className={`chat-turn ${user ? "user-turn" : "assistant-turn"}`}>
    <div className="turn-body">
      <div className="turn-meta"><strong>{user ? t.userLabel : t.agentName}</strong></div>
      {message.kind === "text" && <p className="plain-message">{message.text}</p>}
      {message.kind === "loading" && <LoadingMessage
        locale={locale}
        text={message.text || t.loadingDefault}
        startedAt={message.startedAt}
        onCancel={message.queryRequest ? onCancelQuery : undefined}
      />}
      {message.kind === "error" && <div className="message-error">
        <CircleAlert size={17} /> <span>{message.text}</span>
        {message.queryRequest && <button type="button" onClick={() => void onRetryQuery()}>
          <RotateCcw size={14} /> {t.retryQuery}
        </button>}
      </div>}
      {message.kind === "query" && message.query && <QueryMessage
        locale={locale}
        result={message.query}
        analysisContext={message.analysisContext}
        materialSelected={materialSelected}
        onToggleMaterial={onToggleMaterial}
        selectedMaterialIds={selectedMaterialIds}
        onToggleMcpMaterial={onToggleMcpMaterial}
        onRetry={() => void onRetryQuery()}
        onCopy={() => void onCopyQuery()}
        spatialOperations={message.spatialOperations || []}
        onOpenSpatialOperation={onOpenSpatialOperation}
        onKeepSpatialLayer={onKeepSpatialLayer}
      />}
      {message.kind === "comparison" && message.comparison && <ComparisonMessage
        locale={locale}
        result={message.comparison}
        materialSelected={materialSelected}
        onToggleMaterial={onToggleMaterial}
        onOpenMap={onOpenMap}
      />}
      {message.kind === "spatial" && message.spatial && <SpatialSelectionMessage
        locale={locale}
        result={message.spatial}
        materialSelected={materialSelected}
        onToggleMaterial={onToggleMaterial}
        onOpenMap={onOpenMap}
      />}
      {message.kind === "report" && message.report && (
        <ReportMessage
          locale={locale}
          demoMode={demoMode}
          job={message.report}
          preview={message.preview || ""}
          provenance={message.provenance || []}
          region={region}
          onOpenMap={onOpenMap}
          onSave={onSaveReport}
          onCancel={onCancelReport}
          onRetry={onRetryReport}
        />
      )}
    </div>
  </article>;
}

function LoadingMessage({
  locale = "ko",
  text,
  startedAt,
  onCancel,
}: {
  locale?: Locale;
  text: string;
  startedAt?: number;
  onCancel?: () => void;
}) {
  const t = UI_TEXT[locale];
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!startedAt) return;
    const update = () => setElapsed(Math.max(0, Math.floor((Date.now() - startedAt) / 1000)));
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [startedAt]);
  return <div className="thinking">
    <span><i /><i /><i /></span>
    <p>{text}{startedAt ? ` · ${elapsed}${t.elapsedUnit}` : ""}</p>
    {onCancel && <button type="button" aria-label={t.cancelQueryAria} onClick={onCancel}>
      <Square size={12} /> {t.cancelQuery}
    </button>}
  </div>;
}

export function SpatialSelectionMessage({
  locale = "ko",
  result,
  materialSelected,
  onToggleMaterial,
  onOpenMap,
}: {
  locale?: Locale;
  result: SpatialSelectionAnalysis;
  materialSelected: boolean;
  onToggleMaterial: () => void;
  onOpenMap: (region: string | null, context?: string, grades?: string[], focusNames?: string[], metricId?: string) => void;
}) {
  const t = UI_TEXT[locale];
  const numLocale = locale === "en" ? "en-US" : "ko-KR";
  const mcpCharts = result.mcp
    ? (result.mcp.charts?.length ? result.mcp.charts : [result.mcp])
    : [];
  const [selectionChart, setSelectionChart] = useState(0);
  const activeChart = mcpCharts[selectionChart] || mcpCharts[0];
  return <div className="spatial-selection-message">
    <div className="grounding-line"><Check size={14} /> {t.selectionCardBadge}</div>
    <h3>{t.selectionCardTitle}</h3>
    <p>{result.summary}</p>
    {result.analysis?.narrative && <p className="selection-analysis-copy">{result.analysis.narrative}</p>}
    <div className="spatial-selection-stats">
      <div><span>{t.selectionSelectedGrids}</span><strong>{locale === "en" ? result.stats.selected_count.toLocaleString(numLocale) : `${result.stats.selected_count.toLocaleString(numLocale)}개`}</strong></div>
      <div><span>{t.selectionAvgGrade}</span><strong>{result.stats.average_grade ?? "-"}</strong></div>
      <div><span>{t.selectionHighRisk}</span><strong>{locale === "en" ? `${result.stats.high_risk_count.toLocaleString(numLocale)} · ${result.stats.high_risk_pct}%` : `${result.stats.high_risk_count.toLocaleString(numLocale)}개 · ${result.stats.high_risk_pct}%`}</strong></div>
    </div>
    {result.overlaps.length > 0 && <div className="spatial-selection-overlaps">
      {result.overlaps.slice(0, 5).map((item) => <span key={item.metric_id}>{item.label} <b>{item.high_risk_pct}%</b></span>)}
    </div>}
    {result.analysis?.drivers.length > 0 && <div className="selection-driver-table">
      <div><span>{t.selectionMainDrivers}</span><span>{t.selectionSelectedMean}</span><span>{t.selectionCompareBaseline}</span><span>{t.selectionGap}</span></div>
      {result.analysis.drivers.map((driver) => <div key={driver.factor}>
        <strong>{driver.factor}<small>{driver.group}</small></strong>
        <b>{driver.selected_mean}{driver.unit}</b>
        <span>{t.selectionRegionMean(`${driver.region_mean}${driver.unit}`)}</span>
        <em>{driver.difference_pct_point >= 0 ? "+" : ""}{driver.difference_pct_point}%p</em>
      </div>)}
    </div>}
    {result.mcp && <div className="selection-mcp-result">
      <small className="mcp-dataset-scope">
        <Sparkles size={12} /> {t.selectionMcpScope(
          result.mcp.dataset?.selection?.selected_count ?? result.stats.selected_count,
        )}
      </small>
      {mcpCharts.length > 1 && <div className="mcp-chart-tabs" role="tablist" aria-label={t.selectionMcpTabAria}>
        {mcpCharts.map((chart, index) => <button
          key={`${chart.chart}-${chart.chart_url}`}
          type="button"
          role="tab"
          aria-selected={selectionChart === index}
          onClick={() => setSelectionChart(index)}
        >{mcpChartLabel(chart.chart, locale)}</button>)}
      </div>}
      {activeChart && <img src={activeChart.chart_url} alt={`MCP ${mcpChartLabel(activeChart.chart, locale)}`} />}
      {activeChart?.reason && <p className="mcp-chart-reason">{activeChart.reason}</p>}
    </div>}
    <div className="message-actions">
      <button onClick={() => onOpenMap(result.region, t.selectionMapContext, [], [], result.metric.id)}><MapPinned size={14} /> {t.selectionOpenSpatial}</button>
      <button className={materialSelected ? "selected" : ""} onClick={onToggleMaterial}>
        {materialSelected ? <BookMarked size={14} /> : <BookmarkPlus size={14} />}
        {materialSelected ? t.selectionExcludeReport : t.selectionAddReport}
      </button>
    </div>
  </div>;
}

function QueryMessage({
  locale = "ko",
  result,
  analysisContext,
  materialSelected,
  onToggleMaterial,
  selectedMaterialIds,
  onToggleMcpMaterial,
  onRetry,
  onCopy,
  spatialOperations,
  onOpenSpatialOperation,
  onKeepSpatialLayer,
}: {
  locale?: Locale;
  result: QueryResult;
  analysisContext?: AnalysisContext;
  materialSelected: boolean;
  onToggleMaterial: () => void;
  selectedMaterialIds: string[];
  onToggleMcpMaterial: (material: ReportMaterial) => void;
  onRetry: () => void;
  onCopy: () => void;
  spatialOperations: SpatialOperationResult[];
  onOpenSpatialOperation: (operation: SpatialOperationResult) => void;
  onKeepSpatialLayer: (operation: SpatialOperationResult) => void;
}) {
  const t = UI_TEXT[locale];
  const isEn = locale === "en";
  const numLocale = isEn ? "en-US" : "ko-KR";
  const table = result.results.find((item) => item.columns.length && item.rows.length);
  const [mcpAnalysis, setMcpAnalysis] = useState<McpAnalysisResult | null>(null);
  const [selectedMcpChart, setSelectedMcpChart] = useState(0);
  const [mcpLoading, setMcpLoading] = useState(false);
  const [mcpError, setMcpError] = useState("");
  const [mcpSettingsOpen, setMcpSettingsOpen] = useState(false);
  const tableColumns = table?.columns || [];
  const numericColumns = table
    ? table.columns.filter((_, index) => table.rows.some((row) => (
      typeof row[index] === "number" && Number.isFinite(row[index])
    )))
    : [];
  const categoryColumns = tableColumns.filter((column) => !numericColumns.includes(column));
  const [customChart, setCustomChart] = useState<McpChartSpec["chart"]>("bar");
  const [customX, setCustomX] = useState(categoryColumns[0] || tableColumns[0] || "");
  const [customY, setCustomY] = useState(numericColumns[0] || "");
  const [customGroup, setCustomGroup] = useState("");
  const [customAggregation, setCustomAggregation] = useState<
    NonNullable<McpChartSpec["aggregation"]>
  >("mean");
  const [useGridData, setUseGridData] = useState(false);
  const [gridColumns, setGridColumns] = useState<string[] | null>(null);
  const [gridColumnsError, setGridColumnsError] = useState("");
  const gridNumericColumns = (gridColumns || []).filter((column) => column !== "지역" && column !== "Region");
  const activeColumns = useGridData && gridColumns ? gridColumns : tableColumns;
  const activeNumericColumns = useGridData && gridColumns ? gridNumericColumns : numericColumns;
  const numericXRequired = ["scatter", "histogram", "correlation_heatmap"].includes(
    customChart,
  );
  const customXOptions = numericXRequired ? activeNumericColumns : activeColumns;
  const customGroupRequired = ["stacked_bar", "pivot_heatmap"].includes(customChart);

  const toggleGridData = async () => {
    if (useGridData) {
      setUseGridData(false);
      setCustomX(categoryColumns[0] || tableColumns[0] || "");
      setCustomY(numericColumns[0] || "");
      setCustomGroup("");
      return;
    }
    if (!result.region) return;
    try {
      let columns = gridColumns;
      if (!columns) {
        const payload = await api.mcpGridColumns(result.region);
        columns = payload.columns;
        setGridColumns(columns);
      }
      setGridColumnsError("");
      setUseGridData(true);
      setCustomX(columns[0] || "");
      setCustomY(columns.find((column) => column !== "지역" && column !== "Region") || "");
      setCustomGroup("");
    } catch (error) {
      setGridColumnsError(
        error instanceof Error ? error.message : t.mcpGridColumnsError,
      );
    }
  };

  const runMcpAnalysis = async (chartSpec?: McpChartSpec) => {
    if (!table || mcpLoading) return;
    setMcpLoading(true);
    setMcpError("");
    try {
      const chartTable = chartSpec && !useGridData
        ? mcpCustomTable(table, chartSpec)
        : chartSpec
          ? { columns: table.columns, rows: table.rows }
          : mcpChartTable(table);
      const contextSelection = analysisContext?.selection;
      const scopedSelection = (
        result.scope?.selection_id
        && contextSelection
        && contextSelection.id === result.scope.selection_id
      ) ? {
          id: contextSelection.id,
          metric: contextSelection.metric,
          grades: contextSelection.grades,
          geometry: contextSelection.geometry,
        } : undefined;
      const analysis = await api.mcpAnalyze({
        question: result.question,
        region: result.region || undefined,
        columns: chartTable.columns,
        rows: chartTable.rows,
        ...(chartSpec ? { chart_spec: chartSpec } : {}),
        ...(chartSpec && useGridData ? { use_grid_data: true } : {}),
        ...(scopedSelection ? { selection: scopedSelection } : {}),
      });
      setMcpAnalysis(analysis);
      setSelectedMcpChart(0);
      if (chartSpec) setMcpSettingsOpen(false);
    } catch (error) {
      setMcpError(error instanceof Error ? error.message : t.mcpFailed);
    } finally {
      setMcpLoading(false);
    }
  };

  const runCustomMcpAnalysis = () => {
    const groupColumn = customGroup || undefined;
    const spec: McpChartSpec = {
      chart: customChart,
      aggregation: customAggregation,
      top_n: 20,
      bins: 10,
      normalize: false,
    };
    if (customChart === "correlation_heatmap") {
      spec.columns = [customX, customY].filter(Boolean);
    } else if (customChart === "histogram") {
      spec.x_column = customX;
    } else {
      spec.x_column = customX || undefined;
      spec.y_column = customY || undefined;
      if (customChart === "stacked_bar") spec.stack_column = groupColumn;
      else if (["line", "area", "scatter", "pivot_heatmap"].includes(customChart)) {
        spec.group_column = groupColumn;
      }
    }
    spec.x_label = mcpAxisLabel(spec.x_column, locale);
    spec.y_label = mcpAxisLabel(spec.y_column, locale);
    void runMcpAnalysis(spec);
  };

  const mcpCharts = mcpAnalysis
    ? mcpAnalysis.charts?.length ? mcpAnalysis.charts : [mcpAnalysis]
    : [];
  const activeMcpChart = mcpCharts[selectedMcpChart] || mcpCharts[0];
  const activeMcpSourceId = activeMcpChart?.asset_name && mcpAnalysis
    ? `mcp:${mcpAnalysis.analysis_id}:${activeMcpChart.asset_name}`
    : "";
  const activeMcpSelected = selectedMaterialIds.includes(activeMcpSourceId);

  const toggleActiveMcpMaterial = () => {
    if (
      !mcpAnalysis
      || !activeMcpChart?.asset_name
      || !activeMcpChart.analysis
      || !activeMcpChart.evidence
      || activeMcpChart.grounded !== true
    ) return;
    const chartLabel = mcpChartLabel(activeMcpChart.chart, locale);
    onToggleMcpMaterial({
      source_id: activeMcpSourceId,
      question: result.question,
      answer: activeMcpChart.analysis,
      region: result.region,
      grounded: true,
      scope: result.scope,
      queries: mcpAnalysis.dataset?.query
        ? [mcpAnalysis.dataset.query]
        : result.queries.slice(0, 1),
      results: [activeMcpChart.evidence],
      mcp_chart: {
        analysis_id: mcpAnalysis.analysis_id,
        asset_name: activeMcpChart.asset_name,
        caption: `${result.region ? `${result.region} ` : ""}${chartLabel}`,
        chart: activeMcpChart.chart as McpChartSpec["chart"],
      },
    });
  };

  return <div className="query-message">
    <div className="grounding-line">
      {result.grounded ? <Check size={14} /> : <CircleAlert size={14} />}
      {result.grounded ? t.groundedBadge : t.ungroundedBadge}
    </div>
    <p className="answer-copy">{displayRegionText(result.answer, result.region ? [result.region] : [])}</p>
    <InlineQueryAnalysis locale={locale} results={result.results} />
    {spatialOperations.length > 0 && <section className="query-spatial-results" aria-label={t.linkedSpatialTitle}>
      <header><MapPinned size={14} /><strong>{t.linkedSpatialTitle}</strong></header>
      {spatialOperations.map((operation) => <article key={operation.operation_id}>
        <div><strong>{operation.name}</strong><small>{t.gridCountUnit(operation.stats.feature_count)}</small></div>
        <button type="button" onClick={() => onOpenSpatialOperation(operation)}>{t.viewOnMap}</button>
        <button type="button" onClick={() => onKeepSpatialLayer(operation)}>{t.saveTempLayer}</button>
      </article>)}
    </section>}
    <div className="query-actions">
      <button type="button" aria-label={t.copySqlAria} onClick={onCopy}>
        <Copy size={14} /> {t.copy}
      </button>
      <button type="button" aria-label={t.rerunAria} onClick={onRetry}>
        <RotateCcw size={14} /> {t.rerun}
      </button>
      <button
        className={`material-toggle ${materialSelected ? "selected" : ""}`}
        aria-label={
          !result.grounded
            ? t.unverifiedReportAria
            : materialSelected ? t.removeReportAria : t.addReportAria
        }
        disabled={!result.grounded}
        onClick={onToggleMaterial}
      >
        {materialSelected ? <BookMarked size={14} /> : <BookmarkPlus size={14} />}
        {!result.grounded
          ? t.unverifiedLabel
          : materialSelected ? t.addedToReport : t.addToReport}
      </button>
      {table && <button
        className="mcp-analysis-trigger"
        aria-label={t.mcpTrigger}
        disabled={mcpLoading}
        onClick={() => void runMcpAnalysis()}
      >
        <Sparkles size={14} />
        {mcpLoading ? t.mcpRunning : t.mcpTrigger}
      </button>}
      {table && <button
        className={`mcp-settings-trigger ${mcpSettingsOpen ? "active" : ""}`}
        aria-label={t.mcpCustomAria}
        disabled={mcpLoading}
        onClick={() => setMcpSettingsOpen((open) => !open)}
      >
        <FileChartColumn size={14} />
        {t.mcpCustomTrigger}
      </button>}
    </div>
    {table && mcpSettingsOpen && <section
      className="mcp-chart-builder"
      role="group"
      aria-label={t.mcpSettingsGroupAria}
    >
      <header>
        <div>
          <small>CUSTOM VISUALIZATION</small>
          <strong>{t.mcpBuilderTitle}</strong>
        </div>
        <button
          type="button"
          aria-label={t.mcpCloseAria}
          onClick={() => setMcpSettingsOpen(false)}
        ><X size={16} /></button>
      </header>
      {result.region && <label className="mcp-grid-toggle">
        <input
          type="checkbox"
          aria-label={t.mcpGridToggleAria}
          checked={useGridData}
          onChange={() => void toggleGridData()}
        />
        <span>{t.mcpGridToggleLabel}</span>
      </label>}
      {gridColumnsError && <p className="mcp-analysis-error">{gridColumnsError}</p>}
      <div className="mcp-chart-fields">
        <label>
          <span>{t.mcpChartType}</span>
          <select
            aria-label={t.mcpChartType}
            value={customChart}
            onChange={(event) => {
              const nextChart = event.target.value as McpChartSpec["chart"];
              setCustomChart(nextChart);
              if (
                ["scatter", "histogram", "correlation_heatmap"].includes(nextChart)
                && !activeNumericColumns.includes(customX)
              ) {
                setCustomX(activeNumericColumns[0] || "");
              }
            }}
          >
            <option value="bar">{isEn ? "Bar" : "막대"}</option>
            <option value="stacked_bar">{isEn ? "Stacked Bar" : "누적 막대"}</option>
            <option value="line">{isEn ? "Line" : "선"}</option>
            <option value="area">{isEn ? "Area" : "영역"}</option>
            <option value="scatter">{isEn ? "Scatter" : "산점도"}</option>
            <option value="histogram">{isEn ? "Histogram" : "히스토그램"}</option>
            <option value="boxplot">{isEn ? "Box Plot" : "상자수염"}</option>
            <option value="violin">{isEn ? "Violin" : "바이올린"}</option>
            <option value="correlation_heatmap">{isEn ? "Correlation Heatmap" : "상관관계 히트맵"}</option>
            <option value="pivot_heatmap">{isEn ? "Pivot Heatmap" : "피벗 히트맵"}</option>
          </select>
        </label>
        <label>
          <span>{t.mcpXAxis}</span>
          <select
            aria-label={t.mcpXAxis}
            value={customX}
            onChange={(event) => setCustomX(event.target.value)}
          >
            {customXOptions.map((column) => (
              <option key={column} value={column}>{column}</option>
            ))}
          </select>
        </label>
        {customChart !== "histogram" && <label>
          <span>{t.mcpYAxis}</span>
          <select
            aria-label={t.mcpYAxis}
            value={customY}
            onChange={(event) => setCustomY(event.target.value)}
          >
            {activeNumericColumns.map((column) => <option key={column} value={column}>{column}</option>)}
          </select>
        </label>}
        {["stacked_bar", "line", "area", "scatter", "pivot_heatmap"].includes(customChart) && <label>
          <span>{t.mcpGroup}</span>
          <select
            aria-label={t.mcpGroup}
            value={customGroup}
            onChange={(event) => setCustomGroup(event.target.value)}
          >
            <option value="">{t.mcpNone}</option>
            {activeColumns.map((column) => <option key={column} value={column}>{column}</option>)}
          </select>
        </label>}
        {["bar", "stacked_bar", "line", "area", "pivot_heatmap"].includes(customChart) && <label>
          <span>{t.mcpAggregation}</span>
          <select
            aria-label={t.mcpAggregation}
            value={customAggregation}
            onChange={(event) => setCustomAggregation(
              event.target.value as NonNullable<McpChartSpec["aggregation"]>,
            )}
          >
            <option value="mean">{isEn ? "Mean" : "평균"}</option>
            <option value="sum">{isEn ? "Sum" : "합계"}</option>
            <option value="count">{isEn ? "Count" : "개수"}</option>
            <option value="min">{isEn ? "Min" : "최솟값"}</option>
            <option value="max">{isEn ? "Max" : "최댓값"}</option>
            <option value="median">{isEn ? "Median" : "중앙값"}</option>
          </select>
        </label>}
      </div>
      <footer>
        <p>{t.mcpUnitsNote}</p>
        <button
          type="button"
          disabled={mcpLoading || !customX || (
            customChart !== "histogram" && customChart !== "correlation_heatmap" && !customY
          ) || (customGroupRequired && !customGroup)}
          onClick={runCustomMcpAnalysis}
        >
          <Sparkles size={14} />
          {t.mcpCreateChart}
        </button>
      </footer>
    </section>}
    {mcpError && <p className="mcp-analysis-error">{mcpError}</p>}
    {mcpAnalysis && <section className="mcp-analysis-result">
      <header>
        <span><Sparkles size={15} /></span>
        <div><small>DATA-ANALYZE MCP · {mcpAnalysis.tools_available} TOOLS</small><strong>{t.mcpRecommendedTitle}</strong></div>
      </header>
      {mcpAnalysis.dataset && <p className="mcp-dataset-scope">
        <Database size={12} /> {mcpAnalysis.dataset.source === "duckdb_selected_grid"
          ? t.mcpScopeSelected(mcpAnalysis.dataset.selection?.selected_count ?? mcpAnalysis.dataset.row_count)
          : mcpAnalysis.dataset.source === "duckdb_grid_raw"
            ? t.mcpScopeGrid(result.region ? `${result.region} ` : "", mcpAnalysis.dataset.row_count)
            : t.mcpScopeTable(mcpAnalysis.dataset.row_count)}
      </p>}
      {mcpCharts.length > 1 && <div className="mcp-chart-tabs" role="tablist" aria-label={t.mcpSelectTabAria}>
        {mcpCharts.map((chart, index) => <button
          key={`${chart.chart}-${chart.chart_url}`}
          type="button"
          role="tab"
          aria-selected={selectedMcpChart === index}
          onClick={() => setSelectedMcpChart(index)}
        >{mcpChartLabel(chart.chart, locale)}</button>)}
      </div>}
      {activeMcpChart && <>
        <img src={activeMcpChart.chart_url} alt={`MCP ${mcpChartLabel(activeMcpChart.chart, locale)}`} />
        {activeMcpChart.analysis && <div className="mcp-grounded-analysis">
          <small><Check size={13} /> {t.mcpGroundedAnalysis}</small>
          <p>{activeMcpChart.analysis}</p>
        </div>}
        <p className="mcp-chart-reason">{activeMcpChart.reason}</p>
        <div className="mcp-chart-actions">
          <button
            type="button"
            aria-label={t.mcpDownloadPngAria}
            onClick={() => downloadInBrowser(
              activeMcpChart.chart_url,
              activeMcpChart.asset_name || `mcp-${activeMcpChart.chart}.png`,
            )}
          ><ArrowDownToLine size={14} /> {t.mcpDownloadPng}</button>
          {activeMcpChart.grounded === true
          && activeMcpChart.asset_name
          && activeMcpChart.analysis
          && activeMcpChart.evidence
          && <button
            type="button"
            className={`mcp-report-toggle ${activeMcpSelected ? "selected" : ""}`}
            aria-label={activeMcpSelected ? t.mcpRemoveChartAria : t.mcpAddChartAria}
            onClick={toggleActiveMcpMaterial}
          >
            {activeMcpSelected
              ? <BookMarked size={14} />
              : <BookmarkPlus size={14} />}
            {activeMcpSelected ? t.mcpAddedChart : t.mcpAddChart}
          </button>}
        </div>
      </>}
      <footer>
        {mcpAnalysis.dataset?.source === "duckdb_grid_raw" && <span className="mcp-dataset-scope">
          {t.mcpFooterGrid(mcpAnalysis.dataset.row_count, mcpAnalysis.dataset.column_count)}
        </span>}
        {mcpAnalysis.tool_calls.map((tool) => <code key={tool}>{tool}</code>)}
      </footer>
    </section>}
    {result.results.map((table, index) => <div className="inline-table" key={index}>
      <div className="card-title"><Database size={15} /> {t.rawQueryResults}</div>
      <div className="table-scroll"><table><thead><tr>
        {table.columns.map((column) => <th key={column}>{column}</th>)}
      </tr></thead><tbody>
        {table.rows.map((row, rowIndex) => <tr key={rowIndex}>
          {row.map((value, cellIndex) => <td key={cellIndex}>{value ?? "—"}</td>)}
        </tr>)}
      </tbody></table></div>
    </div>)}
    <details className="sql-evidence">
      <summary><Database size={14} /> {t.executedSqlSummary(result.queries.length)} <ChevronDown size={14} /></summary>
      {result.queries.map((sql, index) => <pre key={index}>{sql}</pre>)}
    </details>
  </div>;
}

function InlineQueryAnalysis({ locale = "ko", results }: { locale?: Locale; results: QueryResult["results"] }) {
  const t = UI_TEXT[locale];
  const table = results.find((item) => item.columns.length > 0 && item.rows.length > 0);
  if (!table) return null;

  if (table.rows.length === 1) {
    const metrics = table.columns.flatMap((column, index) => {
      const value = table.rows[0][index];
      return typeof value === "number" && Number.isFinite(value) ? [{ column, value }] : [];
    }).slice(0, 4);
    if (!metrics.length) return null;
    return <section className="inline-analysis inline-metrics" role="group" aria-label={t.inlineKeyMetricsAria}>
      <InlineAnalysisTitle label={t.inlineKeyMetricsTitle} />
      <div>{metrics.map((metric) => <article key={metric.column}>
        <small>{metric.column}</small>
        <strong>{formatQueryNumber(metric.value, locale)}</strong>
      </article>)}</div>
    </section>;
  }

  const numericColumns = table.columns.map((_, index) => index).filter((index) => (
    table.rows.some((row) => typeof row[index] === "number" && Number.isFinite(row[index]))
  ));
  if (!numericColumns.length) return null;
  const labelIndex = table.columns.findIndex((_, index) => (
    table.rows.some((row) => typeof row[index] === "string")
  ));
  const valueIndex = [...numericColumns].reverse().find((index) => index !== labelIndex)
    ?? numericColumns[numericColumns.length - 1];
  const bars = table.rows.flatMap((row, index) => {
    const value = row[valueIndex];
    if (typeof value !== "number" || !Number.isFinite(value)) return [];
    const label = labelIndex >= 0 ? row[labelIndex] : row[0] ?? index + 1;
    return [{ label: String(label), value }];
  }).slice(0, 8);
  if (bars.length < 2) return null;
  const maximum = Math.max(...bars.map((item) => Math.abs(item.value)), 1);
  const measure = table.columns[valueIndex];

  return <section className="inline-analysis inline-bars">
    <InlineAnalysisTitle label={`${measure}${t.inlineComparisonSuffix}`} />
    <div className="inline-bar-chart" role="img" aria-label={t.inlineBarChartAria(measure)}>
      {bars.map((item) => <div className="inline-bar-row" key={`${item.label}-${item.value}`}>
        <span title={item.label}>{item.label}</span>
        <div><i style={{ width: `${Math.abs(item.value) / maximum * 100}%` }} /></div>
        <strong>{formatQueryNumber(item.value, locale)}</strong>
      </div>)}
    </div>
  </section>;
}

function InlineAnalysisTitle({ label }: { label: string }) {
  return <header className="inline-analysis-title">
    <span><FileChartColumn size={14} /></span>
    <div><small>DUCKDB · INLINE VIEW</small><strong>{label}</strong></div>
  </header>;
}

function formatQueryNumber(value: number, locale: Locale = "ko") {
  return formatLocaleNumber(value, locale);
}

function ComparisonMessage({
  locale = "ko",
  result,
  materialSelected,
  onToggleMaterial,
  onOpenMap,
}: {
  locale?: Locale;
  result: ComparisonResult;
  materialSelected: boolean;
  onToggleMaterial: () => void;
  onOpenMap: (region: string, context?: string, grades?: string[]) => void;
}) {
  const t = UI_TEXT[locale];
  const numLocale = locale === "en" ? "en-US" : "ko-KR";
  const maximum = Math.max(...result.summary.map((item) => item.high_risk_pct), 1);
  return <div className="comparison-message">
    <div className="comparison-head">
      <div><span><GitCompareArrows size={18} /></span><div><small>DUCKDB · SAME METRIC</small><h3>{t.comparisonTitle}</h3></div></div>
      <b><ShieldCheck size={12} /> {t.comparisonVerified}</b>
    </div>
    <p className="comparison-answer">{displayRegionText(result.answer, result.regions)}</p>
    <div className="comparison-grid">{result.summary.map((item, index) => {
      const distribution = result.distribution[item.region] || [];
      return <article className={index === 0 ? "primary" : ""} key={item.region}>
        <div className="comparison-region"><span>{String(index + 1).padStart(2, "0")}</span><strong>{displayRegionName(item.region)}</strong></div>
        <div className="comparison-metrics">
          <div><small>{t.comparisonGridCount}</small><strong>{item.grid_count.toLocaleString(numLocale)}</strong></div>
          <div><small>{t.comparisonAvgGrade}</small><strong>{item.avg_grade?.toFixed(2) ?? "—"}</strong></div>
          <div className="risk"><small>{t.comparisonHighRisk}</small><strong>{item.high_risk_pct.toFixed(1)}%</strong><em>{t.comparisonCountUnit(item.high_risk_count)}</em></div>
        </div>
        <div className="risk-compare-track"><i style={{ width: `${item.high_risk_pct / maximum * 100}%` }} /></div>
        <div className="grade-composition" aria-label={t.comparisonDistAria(displayRegionName(item.region))}>
          {distribution.map((grade) => <i
            key={grade.grade}
            title={locale === "en" ? `Grade ${grade.grade}: ${grade.pct}%` : `${grade.grade}등급 ${grade.pct}%`}
            style={{ width: `${grade.pct}%`, background: GRADE_COLORS[grade.grade] }}
          />)}
        </div>
        <button
          className="comparison-map"
          aria-label={t.comparisonMapAria(displayRegionName(item.region))}
          onClick={() => onOpenMap(
            item.region,
            locale === "en" ? `${displayRegionName(item.region)} comparison` : `${displayRegionName(item.region)} 비교 결과`,
            ["4", "5"],
          )}
        ><MapPinned size={13} /> {t.viewOnMap}</button>
      </article>;
    })}</div>
    <div className="comparison-footer">
      <button
        className={`material-toggle ${materialSelected ? "selected" : ""}`}
        aria-label={materialSelected ? t.removeReportAria : t.addReportAria}
        onClick={onToggleMaterial}
      >{materialSelected ? <BookMarked size={14} /> : <BookmarkPlus size={14} />}
        {materialSelected ? t.comparisonIncluded : t.addToReport}
      </button>
      <details className="comparison-sql"><summary><Database size={13} /> {t.comparisonSqlCount(result.queries.length)}</summary>
        {result.queries.map((sql, index) => <pre key={index}>{sql}</pre>)}
      </details>
    </div>
  </div>;
}

function ReportMessage({
  locale = "ko",
  demoMode = false,
  job,
  preview,
  provenance,
  region,
  onOpenMap,
  onSave,
  onCancel,
  onRetry,
}: {
  locale?: Locale;
  demoMode?: boolean;
  job: ReportJob;
  preview: string;
  provenance: ProvenanceEntry[];
  region: string | null;
  onOpenMap: (
    region: string | null,
    context?: string,
    grades?: string[],
    focusNames?: string[],
    metricId?: string,
  ) => void;
  onSave: (markdown: string) => Promise<void>;
  onCancel: () => Promise<void>;
  onRetry: () => Promise<void>;
}) {
  const t = UI_TEXT[locale];
  const result = job.result || {};
  const figures = (result.figures || {}) as Record<string, string>;
  const completed = job.status === "completed";
  const failed = job.status === "failed";
  const cancelled = job.status === "cancelled";
  const cancelling = job.status === "cancel_requested";
  const canCancel = job.status === "queued" || job.status === "running";
  const canRetry = failed || cancelled;
  const [selectedEvidence, setSelectedEvidence] = useState<ProvenanceEntry | null>(null);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [evidenceHeight, setEvidenceHeight] = useState(560);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [editLoading, setEditLoading] = useState(false);
  const [editSaving, setEditSaving] = useState(false);
  const [editError, setEditError] = useState("");
  const markdownPreview = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (!selectedEvidence) return;
    markdownPreview.current
      ?.querySelector<HTMLElement>(`[data-evidence-id="${selectedEvidence.id}"]`)
      ?.scrollIntoView({ block: "center", inline: "nearest" });
  }, [selectedEvidence?.id]);
  const [jobActionLoading, setJobActionLoading] = useState(false);
  const [jobActionError, setJobActionError] = useState("");

  const startEvidenceResize = (event: ReactMouseEvent<HTMLElement>) => {
    event.preventDefault();
    const startY = event.clientY;
    const startHeight = evidenceHeight;
    const move = (moveEvent: MouseEvent) => {
      setEvidenceHeight(Math.min(
        EVIDENCE_MAX_HEIGHT,
        Math.max(EVIDENCE_MIN_HEIGHT, startHeight + moveEvent.clientY - startY),
      ));
    };
    const stop = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", stop);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", stop);
  };

  const runJobAction = async (action: () => Promise<void>) => {
    if (jobActionLoading) return;
    setJobActionLoading(true);
    setJobActionError("");
    try {
      await action();
    } catch (error) {
      setJobActionError(error instanceof Error ? error.message : (locale === "en" ? "Report job action failed." : "보고서 작업 요청에 실패했습니다."));
    } finally {
      setJobActionLoading(false);
    }
  };

  const beginEditing = async () => {
    setEditLoading(true);
    setEditError("");
    try {
      const source = await api.reportContent(job.job_id);
      setDraft(source.markdown);
      setEditing(true);
    } catch (error) {
      setEditError(error instanceof Error ? error.message : (locale === "en" ? "Failed to load report markdown." : "편집 원문을 불러오지 못했습니다."));
    } finally {
      setEditLoading(false);
    }
  };

  const cancelEditing = () => {
    setEditing(false);
    setDraft("");
    setEditError("");
  };

  const saveEditing = async () => {
    if (!draft.trim() || draft === preview || editSaving) return;
    setEditSaving(true);
    setEditError("");
    try {
      await onSave(draft);
      setEditing(false);
    } catch (error) {
      setEditError(error instanceof Error ? error.message : (locale === "en" ? "Failed to save report." : "보고서 저장에 실패했습니다."));
    } finally {
      setEditSaving(false);
    }
  };

  const showEvidence = async (entry: ProvenanceEntry) => {
    setSelectedEvidence(entry);
    if (!entry.grounded) return;
    setEvidenceLoading(true);
    try {
      setSelectedEvidence(await api.provenanceDetail(job.job_id, entry.id));
    } catch {
      setSelectedEvidence(entry);
    } finally {
      setEvidenceLoading(false);
    }
  };

  return <div className="report-message">
    <div className="report-intro">
      <div><span className="report-icon"><FileText size={19} /></span><div><strong>{region ? displayRegionName(region) : t.allRegions}{t.reportTitleSuffix}</strong><p>{completed ? t.reportDescComplete : failed ? t.reportDescFailed : cancelled ? t.reportDescCancelled : cancelling ? t.reportDescCancelling : t.reportDescRunning}</p></div></div>
      <span className={`status-badge ${completed ? "complete" : failed ? "failed" : cancelled ? "cancelled" : "running"}`}>
        {completed ? <Check size={13} /> : failed || cancelled ? <X size={13} /> : <span className="status-spinner" />}
        {completed ? t.reportStatusComplete : failed ? t.reportStatusFailed : cancelled ? t.reportStatusCancelled : cancelling ? t.reportStatusCancelling : t.reportStatusRunning}
      </span>
    </div>
    <div className="stage-track" role="list" aria-label={t.reportStagesAria}>
      {STAGES[locale].map(([key, label], index) => {
        const done = job.progress > index;
        const active = job.stage === key && job.status === "running";
        return <div
          className={`${done ? "done" : ""} ${active ? "active" : ""}`}
          key={key}
          role="listitem"
          aria-current={active ? "step" : undefined}
        >
          <span className="stage-number">{done ? <Check size={14} /> : index + 1}</span>
          <small className="stage-label">{label}</small>
        </div>;
      })}
    </div>
    {result.analysis_trace && <div className="data-trace"><Database size={14} /> {t.reportTraceDuckdb} <strong>{t.reportTraceCount(result.analysis_trace.query_count ?? result.analysis_trace.queries?.length ?? 0)}</strong><span />{t.reportTraceGpkg}</div>}
    {Object.keys(figures).length > 0 && <InlineFigures locale={locale} figures={figures} jobId={job.job_id} />}
    {failed && <div className="message-error"><CircleAlert size={16} /> {job.errors.join(" · ")}</div>}
    {(canCancel || canRetry || jobActionError) && <div className="report-job-controls">
      {canCancel && <button
        type="button"
        aria-label={t.reportCancelAria}
        disabled={jobActionLoading}
        onClick={() => void runJobAction(onCancel)}
      ><X size={16} /> {jobActionLoading ? t.reportCancelling : t.reportCancel}</button>}
      {canRetry && <button
        type="button"
        className="primary"
        aria-label={t.reportRetryAria}
        disabled={jobActionLoading}
        onClick={() => void runJobAction(onRetry)}
      ><Sparkles size={16} /> {jobActionLoading ? t.reportRetrying : t.reportRetry}</button>}
      {jobActionError && <p><CircleAlert size={15} /> {jobActionError}</p>}
    </div>}
    {completed && <>
      <div className="report-actions">
        <div><ShieldCheck size={15} /><span>{t.reportVerifyLabel}</span><strong>{result.verify_trace?.result === "passed" ? t.reportVerifyPassed : t.reportVerifyFallback}</strong></div>
        {preview && <button
          type="button"
          className="report-edit-button"
          aria-label={t.reportEditAria}
          disabled={editing || editLoading}
          onClick={beginEditing}
        ><FilePenLine size={15} /> {editLoading ? t.reportEditLoading : t.reportEdit}</button>}
        <a
          href={`/api/reports/${job.job_id}/download/md`}
          onClick={(event) => {
            event.preventDefault();
            downloadInBrowser(`/api/reports/${job.job_id}/download/md`);
          }}
        ><ArrowDownToLine size={15} /> Markdown</a>
        {!demoMode && result.report_hwpx_path && <a
          href={`/api/reports/${job.job_id}/download/hwpx`}
          onClick={(event) => {
            event.preventDefault();
            downloadInBrowser(`/api/reports/${job.job_id}/download/hwpx`);
          }}
        ><ArrowDownToLine size={15} /> HWPX</a>}
      </div>
      <div className="revision-hint"><FilePenLine size={14} /><span><strong>{t.reportRevisionHintStrong}</strong> {t.reportRevisionHintCopy}</span>{Number(result.revision_count || 0) > 0 && <b>v{Number(result.revision_count) + 1}</b>}</div>
      {editError && !editing && <p className="report-editor-error standalone"><CircleAlert size={13} /> {editError}</p>}
      {editing && <section className="report-editor">
        <header>
          <div><span><FilePenLine size={16} /></span><div><small>MARKDOWN WORKSPACE</small><strong>{t.reportEditorTitle}</strong></div></div>
          <b>{t.reportEditorDraft(Number(result.revision_count || 0) + 2)}</b>
        </header>
        <div className="report-editor-note"><ShieldCheck size={13} /><span>{t.reportEditorNote}</span></div>
        <label className="sr-only" htmlFor={`report-editor-${job.job_id}`}>{t.reportEditorAria}</label>
        <textarea
          id={`report-editor-${job.job_id}`}
          aria-label={t.reportEditorAria}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          spellCheck={false}
        />
        {editError && <p className="report-editor-error"><CircleAlert size={13} /> {editError}</p>}
        <footer>
          <span>{t.reportEditorChars(draft.length)}</span>
          <div>
            <button type="button" aria-label={t.reportEditorCancelAria} onClick={cancelEditing}>{t.reportEditorCancel}</button>
            <button
              type="button"
              className="primary"
              aria-label={t.reportEditorSaveAria}
              disabled={!draft.trim() || draft === preview || editSaving}
              onClick={saveEditing}
            >{editSaving ? t.reportEditorSaving : t.reportEditorSave}</button>
          </div>
        </footer>
      </section>}
      {preview && !editing && <details className="inline-report" open>
        <summary>{t.reportPreviewSummary} <ChevronDown size={15} /></summary>
        <div className="provenance-legend">
          <Link2 size={13} />
          <span>{t.provenanceLegend}</span>
          <strong>{t.provenanceLinked(provenance.filter((entry) => entry.grounded).length)}</strong>
        </div>
        <div
          className={`evidence-layout ${selectedEvidence ? "with-panel" : ""}`}
          style={{ "--evidence-height": `${evidenceHeight}px` } as CSSProperties}
        >
          <div className="markdown-preview" ref={markdownPreview}><ReactMarkdown components={{
            p: ({ children }) => (
              <EvidenceParagraph locale={locale} entries={provenance} onSelect={showEvidence}>
                {children}
              </EvidenceParagraph>
            ),
            li: ({ children }) => (
              <EvidenceParagraph locale={locale} as="li" entries={provenance} onSelect={showEvidence}>
                {children}
              </EvidenceParagraph>
            ),
          }}>{preview}</ReactMarkdown></div>
          {selectedEvidence && <EvidencePanel
            locale={locale}
            entry={selectedEvidence}
            loading={evidenceLoading}
            onClose={() => setSelectedEvidence(null)}
            onOpenMap={onOpenMap}
          />}
        </div>
        <div
          className="evidence-resizer"
          role="separator"
          aria-label={t.evidenceResizeAria}
          aria-orientation="horizontal"
          aria-valuemin={EVIDENCE_MIN_HEIGHT}
          aria-valuemax={EVIDENCE_MAX_HEIGHT}
          aria-valuenow={evidenceHeight}
          tabIndex={0}
          onMouseDown={startEvidenceResize}
          onKeyDown={(event) => {
            if (event.key === "ArrowUp") {
              setEvidenceHeight((height) => Math.max(EVIDENCE_MIN_HEIGHT, height - 32));
            }
            if (event.key === "ArrowDown") {
              setEvidenceHeight((height) => Math.min(EVIDENCE_MAX_HEIGHT, height + 32));
            }
          }}
        ><span aria-hidden="true" /></div>
      </details>}
    </>}
  </div>;
}

function EvidenceParagraph({
  locale = "ko",
  children,
  entries,
  onSelect,
  as = "p",
}: {
  locale?: Locale;
  children: ReactNode;
  entries: ProvenanceEntry[];
  onSelect: (entry: ProvenanceEntry) => void;
  as?: "p" | "li";
}) {
  const t = UI_TEXT[locale];
  const Tag = as;
  const plain = evidenceText(children);

  const parts = plain.split(/(?<=[.!?])\s+/);
  const matches = parts.map((part) => entries.find((candidate) => (
    normalizeEvidenceSentence(candidate.sentence) === normalizeEvidenceSentence(part.trim())
  )));
  if (!matches.some(Boolean)) return <Tag>{children}</Tag>;

  return <Tag>{parts.map((part, index) => {
    const sentence = part.trim();
    const entry = matches[index];
    if (!entry) return <span key={index}>{part}</span>;
    return <span key={entry.id}>
      <button
        type="button"
        className={`evidence-sentence ${entry.grounded ? "grounded" : "general"}`}
        data-evidence-id={entry.id}
        aria-label={`${entry.grounded ? t.evidenceSeeAria : t.evidenceGeneralAria}: ${sentence}`}
        onClick={() => onSelect(entry)}
      >
        {sentence}
      </button>{index < parts.length - 1 ? " " : ""}
    </span>;
  })}</Tag>;
}

function evidenceText(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(evidenceText).join("");
  if (isValidElement<{ children?: ReactNode }>(node)) return evidenceText(node.props.children);
  return "";
}

function normalizeEvidenceSentence(value: string) {
  return value
    .replace(/^\s*(?:[-*+]|\d+[.)])\s+/, "")
    .replace(/\s+/g, " ")
    .trim();
}

function EvidencePanel({
  locale = "ko",
  entry,
  loading,
  onClose,
  onOpenMap,
}: {
  locale?: Locale;
  entry: ProvenanceEntry;
  loading: boolean;
  onClose: () => void;
  onOpenMap: (
    region: string | null,
    context?: string,
    grades?: string[],
    focusNames?: string[],
    metricId?: string,
  ) => void;
}) {
  const t = UI_TEXT[locale];
  return <aside className="evidence-panel" aria-live="polite">
    <header>
      <div><Link2 size={15} /><h3>{t.evidencePanelTitle}</h3></div>
      <button type="button" aria-label={t.evidenceCloseAria} onClick={onClose}>{t.evidenceClose}</button>
    </header>
    <p className="evidence-quote">{entry.sentence}</p>
    <span className={`evidence-status ${entry.grounded ? "grounded" : "general"}`}>
      {entry.grounded ? <><ShieldCheck size={12} /> {t.evidenceConnected}</> : t.evidenceGeneral}
    </span>
    {entry.grounded && entry.map_context?.region && <button
      type="button"
      className="evidence-map-button"
      aria-label={t.viewOnMap}
      onClick={() => onOpenMap(
        entry.map_context!.region,
        entry.sentence,
        entry.map_context!.grades,
        entry.map_context!.adm_names,
        entry.map_context!.metric_id,
      )}
    ><MapPinned size={13} /> {t.viewOnMap}</button>}
    {!entry.grounded && <p className="evidence-note">
      {t.evidenceGeneralNote}
    </p>}
    {entry.stats.length > 0 && <section>
      <h4>{t.evidenceMatchedStats}</h4>
      {entry.stats.map((stat) => <div className="evidence-stat" key={stat.path}>
        <span>{stat.path}</span><strong>{String(stat.value)}</strong>
      </div>)}
    </section>}
    {entry.gpkg_fields.length > 0 && <section>
      <h4>{t.evidenceGpkgFields}</h4>
      <div className="field-chips">{entry.gpkg_fields.map((field) => <code key={field}>{field}</code>)}</div>
    </section>}
    {loading && <div className="evidence-loading"><span className="status-spinner" /> {t.evidenceLoadingRows}</div>}
    {!loading && entry.queries.map((query, index) => <section className="evidence-query" key={`${query.sql}-${index}`}>
      <h4><Code2 size={13} /> {t.evidenceExecutedSql}</h4>
      <pre>{query.sql}</pre>
      {query.error && <p className="evidence-error">{t.evidenceQueryError(query.error)}</p>}
      {query.columns && <div className="evidence-result"><table><thead><tr>
        {query.columns.map((column) => <th key={column}>{column}</th>)}
      </tr></thead><tbody>
        {(query.rows || []).map((row, rowIndex) => <tr key={rowIndex}>
          {row.map((value, cellIndex) => <td key={cellIndex}>{String(value ?? "—")}</td>)}
        </tr>)}
      </tbody></table></div>}
    </section>)}
  </aside>;
}

function InlineFigures({
  locale = "ko",
  figures,
  jobId,
}: {
  locale?: Locale;
  figures: Record<string, string>;
  jobId: string;
}) {
  const t = UI_TEXT[locale];
  const labels = FIGURE_LABELS[locale];
  const entries = Object.entries(figures);
  const riskMap = entries.find(([key]) => key === "risk_map");
  const charts = entries.filter(([key]) => key !== "risk_map");
  const assetUrl = (path: string) => `/api/reports/${jobId}/assets/${path.replaceAll("\\", "/").split("/").pop()}`;
  const [expanded, setExpanded] = useState<{ label: string; url: string } | null>(null);
  const dialogRef = useDialogKeyboard(() => setExpanded(null), Boolean(expanded));

  return <>
    <div className="inline-visuals">
      {riskMap && <figure className="spatial-figure">
        <img src={assetUrl(riskMap[1])} alt={t.figureRiskAlt} />
        <figcaption><span><Layers3 size={14} /> GPKG SPATIAL LAYER</span><strong>{t.figureRiskCaption}</strong></figcaption>
      </figure>}
      {charts.length > 0 && <div className="chart-strip">{charts.map(([key, path]) => {
        const label = labels[key] || key.replaceAll("_", " ");
        const url = assetUrl(path);
        return <figure key={key}>
          <button
            type="button"
            className="chart-preview"
            aria-label={t.figureZoomAria(label)}
            onClick={() => setExpanded({ label, url })}
          >
            <img src={url} alt={t.figurePreviewAlt(label)} />
            <span className="chart-zoom-hint" aria-hidden="true"><Maximize2 size={14} /> {t.figureZoomHint}</span>
          </button>
          <figcaption>{label}</figcaption>
        </figure>;
      })}</div>}
    </div>
    {expanded && createPortal(<div
      className="figure-lightbox"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) setExpanded(null);
      }}
    >
      <section ref={dialogRef} className="figure-dialog" role="dialog" aria-modal="true" aria-label={expanded.label}>
        <header>
          <div><small>REPORT VISUAL</small><strong>{expanded.label}</strong></div>
          <button type="button" autoFocus aria-label={t.figureCloseAria} onClick={() => setExpanded(null)}>
            {t.closeNav}
          </button>
        </header>
        <div className="figure-dialog-canvas">
          <img src={expanded.url} alt={t.figureZoomAlt(expanded.label)} />
        </div>
        <footer><Maximize2 size={15} /> {t.figureZoomFooter}</footer>
      </section>
    </div>, document.body)}
  </>;
}

export default App;

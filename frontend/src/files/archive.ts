import type { MessageKey } from "../shared/i18n";

// One quiz run of the archive (see GET /api/admin/archive and webquiz/archive.py)
export interface ArchiveRun {
  name: string;
  quiz?: string | null;
  title?: string | null;
  started_at?: string | null;
  total_questions?: number;
  users?: number;
  answers?: number;
  correct_percent?: number | null;
  avg_time_per_question?: number | null;
  current: boolean;
  files: { name: string; size: number }[];
}

// Runs without users (a restart nobody used) are hidden unless asked for; the current run always shows.
export function visibleRuns(runs: ArchiveRun[], showEmpty: boolean): ArchiveRun[] {
  return showEmpty ? runs : runs.filter((run) => run.current || (run.users ?? 0) > 0);
}

// "2026-10-15-143005-math" -> 2026-10-15T14:30:05 (when summary.json has no start time)
export function runStart(run: ArchiveRun): Date | null {
  if (run.started_at) return new Date(run.started_at);
  const match = run.name.match(/^(\d{4})-(\d{2})-(\d{2})-(\d{2})(\d{2})(\d{2})/);
  if (!match) return null;
  const [, year, month, day, hours, minutes, seconds] = match.map(Number);
  return new Date(year, month - 1, day, hours, minutes, seconds);
}

// CSV files open as a table, the rest (the log) as text
export const viewMode = (filename: string): "table" | "text" => (filename.toLowerCase().endsWith(".csv") ? "table" : "text");

// download: the file as it is, or a CSV file converted to an Excel workbook
export const archiveFileUrl = (run: string, filename: string, download?: "file" | "xlsx") =>
  `/api/admin/archive/${encodeURIComponent(run)}/${encodeURIComponent(filename)}` +
  (download === "xlsx" ? "?download=1&format=xlsx" : download ? "?download=1" : "");

// Filters of the CSV table view: a question text and a user's name
export interface CsvFilters {
  question?: string;
  user?: string;
}

// The table view of a CSV file as a page of its own; the filters are kept in its address
const CSV_PAGE = "/admin/csv/";

export function csvPageUrl(run: string, filename: string, filters: CsvFilters = {}): string {
  const params = new URLSearchParams();
  if (filters.question) params.set("question", filters.question);
  if (filters.user) params.set("user", filters.user);
  const query = params.toString();
  return `${CSV_PAGE}${encodeURIComponent(run)}/${encodeURIComponent(filename)}${query ? `?${query}` : ""}`;
}

export function parseCsvPage(pathname: string, search: string): { run: string; filename: string; filters: CsvFilters } | null {
  if (!pathname.startsWith(CSV_PAGE)) return null;
  const parts = pathname.slice(CSV_PAGE.length).split("/");
  if (parts.length !== 2 || !parts[0] || !parts[1]) return null;
  const params = new URLSearchParams(search);
  try {
    return {
      run: decodeURIComponent(parts[0]),
      filename: decodeURIComponent(parts[1]),
      filters: { question: params.get("question") || undefined, user: params.get("user") || undefined },
    };
  } catch {
    return null; // a broken %-sequence
  }
}

// All files of a run in one zip
export const archiveZipUrl = (run: string) => `/api/admin/archive-zip/${encodeURIComponent(run)}`;

// Readable names of the files a run has; other files are shown by their file name
const FILE_LABELS: Record<string, MessageKey> = {
  "answers.csv": "archive.file_answers",
  "users.csv": "archive.file_users",
  "answers_with_users.csv": "archive.file_answers_with_users",
  "server.log": "archive.file_log",
};

export const fileLabelKey = (filename: string): MessageKey | null => FILE_LABELS[filename] || null;

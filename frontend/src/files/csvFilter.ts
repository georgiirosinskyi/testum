import type { CsvFilters } from "./archive";

// Headers of the archive CSV files: the answers and users files have them in the language of the run
// (CSV_TEXTS in translations.py), answers_with_users.csv always has the lowercase ones
const QUESTION_HEADERS = ["Питання", "Question", "question"];
const USER_HEADERS = ["ПІБ", "Name", "username"];

export interface CsvColumns {
  question: number;
  user: number;
}

// Columns the filters work with, -1 when the file has none.
export function filterColumns(header: string[]): CsvColumns {
  return {
    // Registration fields stand between the name and the question and may have the same header:
    // the last match is the question, the first one is the name
    question: Math.max(...QUESTION_HEADERS.map((name) => header.lastIndexOf(name))),
    user: header.findIndex((name) => USER_HEADERS.includes(name)),
  };
}

// Different non-empty values of a column, sorted for a list.
export function columnValues(rows: string[][], column: number): string[] {
  if (column < 0) return [];
  return [...new Set(rows.map((row) => row[column]).filter(Boolean))].sort((a, b) =>
    a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" }),
  );
}

// Without the filters whose value the file does not have (an old address, another file).
export function knownFilters(filters: CsvFilters, questions: string[], users: string[]): CsvFilters {
  return {
    question: filters.question && questions.includes(filters.question) ? filters.question : undefined,
    user: filters.user && users.includes(filters.user) ? filters.user : undefined,
  };
}

export function filterRows(rows: string[][], columns: CsvColumns, filters: CsvFilters): string[][] {
  return rows.filter(
    (row) =>
      (!filters.question || row[columns.question] === filters.question) && (!filters.user || row[columns.user] === filters.user),
  );
}

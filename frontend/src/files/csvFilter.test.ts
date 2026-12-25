import { describe, expect, it } from "vitest";
import { columnValues, filterColumns, filterRows, knownFilters } from "./csvFilter";

const rows = [
  ["Olena", "Q10", "A"],
  ["Petro", "Q2", "B"],
  ["Olena", "Q2", "A"],
  ["Petro", "", "B"],
];
const columns = { user: 0, question: 1 };

describe("filterColumns", () => {
  it("finds the columns of every archive file", () => {
    expect(filterColumns(["Дата і час", "ПІБ", "Питання", "Відповідь"])).toEqual({ user: 1, question: 2 });
    expect(filterColumns(["user_id", "username", "grade", "question"])).toEqual({ user: 1, question: 3 });
    expect(filterColumns(["Date and time", "Name", "Question", "Answer"])).toEqual({ user: 1, question: 2 });
    expect(filterColumns(["No.", "Name", "Final grade"])).toEqual({ user: 1, question: -1 });
    expect(filterColumns(["№", "ПІБ", "Оцінка"])).toEqual({ user: 1, question: -1 });
  });

  it("takes the question and not a registration field with the same header", () => {
    expect(filterColumns(["user_id", "username", "question", "question"]).question).toBe(3);
  });
});

describe("columnValues", () => {
  it("lists different values, numbers in order, without empty ones", () => {
    expect(columnValues(rows, 1)).toEqual(["Q2", "Q10"]);
    expect(columnValues(rows, -1)).toEqual([]);
  });
});

describe("filterRows", () => {
  it("applies both filters together", () => {
    expect(filterRows(rows, columns, {})).toHaveLength(4);
    expect(filterRows(rows, columns, { user: "Olena" })).toHaveLength(2);
    expect(filterRows(rows, columns, { user: "Olena", question: "Q2" })).toEqual([["Olena", "Q2", "A"]]);
  });
});

describe("knownFilters", () => {
  it("drops values the file does not have", () => {
    expect(knownFilters({ user: "Ivan", question: "Q2" }, ["Q2"], ["Olena"])).toEqual({ user: undefined, question: "Q2" });
  });
});

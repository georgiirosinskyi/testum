import { describe, expect, it } from "vitest";
import type { ClientQuestion } from "./logic";
import { allAnswered, givenAnswer, initialState, optionMark, quizReducer, type QuizAction, type QuizState } from "./quizState";

const QUESTIONS: ClientQuestion[] = [
  { id: 1, options: ["A", "B", "C"], question: "One" },
  { id: 2, options: ["A", "B", "C"], is_multiple_choice: true },
  { id: 3, type: "text", default_value: "def" },
];

const run = (state: QuizState, ...actions: QuizAction[]) => actions.reduce(quizReducer, state);
const started = (index = 0) => run(initialState(QUESTIONS), { type: "testStarted", index });
const accepted = (index: number, answer: number | number[] | string, isCorrect?: boolean): QuizAction => ({
  type: "answerAccepted",
  index,
  answer,
  feedback: isCorrect === undefined ? null : { isCorrect },
});
const next: QuizAction = { type: "continued", target: null };

describe("start", () => {
  it("restores the order, the answers and the text of the opened question", () => {
    const state = run(
      initialState(QUESTIONS),
      { type: "userKnown", username: "Ann", questionOrder: [3, 1, 2] },
      { type: "serverState", allowSkip: true, state: { answered_questions: { "1": 2 }, skipped_questions: [2] } },
      { type: "testStarted", index: 0 },
    );
    expect(state.questions.map((q) => [q.id, q.status])).toEqual([[3, "unseen"], [1, "answered"], [2, "skipped"]]);
    expect(state).toMatchObject({ phase: "test", username: "Ann", allowSkip: true, textAnswer: "def" });
  });

  it("keeps the corrected registration data", () => {
    const state = run(
      initialState(QUESTIONS),
      { type: "waitingForApproval", values: { username: "An" } },
      { type: "registrationUpdated", values: { username: "Ann" } },
    );
    expect(state).toMatchObject({ phase: "waiting", username: "Ann", waitingValues: { username: "Ann" } });
  });
});

describe("answering", () => {
  it("selects one option and clears it with a second click", () => {
    const state = run(started(), { type: "optionClicked", option: 0 }, { type: "optionClicked", option: 1 });
    expect(givenAnswer(state)).toBe(1);
    expect(givenAnswer(run(state, { type: "optionClicked", option: 1 }))).toBeNull();
  });

  it("collects several options in their order", () => {
    const state = run(started(1), { type: "optionClicked", option: 2 }, { type: "optionClicked", option: 0 });
    expect(givenAnswer(state)).toEqual([0, 2]);
    expect(givenAnswer(run(state, { type: "optionClicked", option: 2 }))).toEqual([0]);
  });

  it("takes the text as typed, but not an empty one", () => {
    expect(givenAnswer(run(started(2), { type: "textChanged", text: " x " }))).toBe(" x ");
    expect(givenAnswer(run(started(2), { type: "textChanged", text: "  " }))).toBeNull();
  });

  it("does not change the answer while it is sent or after it", () => {
    const sent = run(started(), { type: "optionClicked", option: 0 }, { type: "answerSent" });
    expect(run(sent, { type: "optionClicked", option: 1 })).toBe(sent);
    const answered = run(sent, accepted(0, 0, true));
    expect(answered).toMatchObject({ mode: "feedback", answerLocked: false });
    expect(run(answered, { type: "optionClicked", option: 1 })).toBe(answered);
  });
});

describe("moving on", () => {
  it("opens the next question ready for an answer", () => {
    const state = run(started(), { type: "optionClicked", option: 0 }, { type: "answerSent" }, accepted(0, 0), next);
    expect(state).toMatchObject({ current: 1, mode: "answering", selected: [], feedback: null, continueBusy: false });
  });

  it("marks a question left without an answer as skipped", () => {
    const state = run(started(), { type: "continued", target: 1 });
    expect(state.questions[0].status).toBe("skipped");
    expect(state.current).toBe(1);
    expect(run(state, { type: "continued", target: 9 }).current).toBe(1);
  });

  it("returns to skipped questions after the last one", () => {
    const state = run(started(), { type: "skipSent" }, { type: "skipAccepted", index: 0 }, next, accepted(1, [0]), next);
    expect(state.current).toBe(2);
    expect(run(state, accepted(2, "x"), next)).toMatchObject({ current: 0, skipBusy: false });
  });

  it("keeps the last question until the results arrive", () => {
    const state = run(started(), accepted(0, 0, true), next, accepted(1, [0, 2], false), next, accepted(2, "x", true), next);
    expect(allAnswered(state)).toBe(true);
    expect(state).toMatchObject({ current: 2, mode: "feedback", continueBusy: true });
    const results = run(state, { type: "clientResults" });
    expect(results.phase).toBe("results");
    expect(results.results?.client?.map((r) => [r.selectedAnswer, r.isCorrect])).toEqual([
      ["A", true],
      ["A | C", false],
      ["x", true],
    ]);
  });
});

describe("optionMark", () => {
  const [single, multiple, text] = initialState(QUESTIONS).questions;

  it("marks a single choice", () => {
    const wrong = { isCorrect: false, correctAnswer: 2 };
    expect([0, 1, 2].map((i) => optionMark(single, [0], wrong, i))).toEqual(["incorrect", null, "correct"]);
    expect([0, 1].map((i) => optionMark(single, [0], { isCorrect: true, correctAnswer: 0 }, i))).toEqual(["correct", null]);
  });

  it("marks several choices, the missed ones too", () => {
    const feedback = { isCorrect: false, correctAnswer: [0, 2] };
    expect([0, 1, 2].map((i) => optionMark(multiple, [0, 1], feedback, i))).toEqual(["correct", "incorrect", "missed"]);
  });

  it("marks nothing without feedback or options", () => {
    expect(optionMark(single, [0], null, 0)).toBeNull();
    expect(optionMark(text, [], { isCorrect: true }, 0)).toBeNull();
  });
});

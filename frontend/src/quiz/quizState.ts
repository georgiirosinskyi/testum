// State of the quiz page as a pure reducer: registration -> waiting -> test -> results.
// The requests and timers around it are in useQuizSession.ts.
import {
  answeredCount,
  applyQuestionOrder,
  applyServerState,
  initialQuestions,
  nextQuestionIndex,
  type Answer,
  type ClientQuestion,
  type QuizQuestion,
  type ServerState,
} from "./logic";
import type { ClientResult, FinalResults } from "./Results";

export type Phase = "loading" | "registration" | "waiting" | "test" | "results";
// answering: the user picks an answer; feedback: the result is shown with Continue;
// advancing: the page moves on by itself (hidden feedback, skip)
export type Mode = "answering" | "feedback" | "advancing";

export interface Feedback {
  isCorrect: boolean;
  correctAnswer?: number | number[] | null;
  checkerError?: string;
  correctValue?: string;
}

export interface QuizState {
  phase: Phase;
  username: string | null;
  // The registration data a waiting user can still change
  waitingValues: Record<string, string>;
  questions: QuizQuestion[];
  current: number;
  allowSkip: boolean;
  mode: Mode;
  // The answer being given to the current question
  selected: number[];
  textAnswer: string;
  answerLocked: boolean; // The answer is on its way to the server
  feedback: Feedback | null;
  skipBusy: boolean;
  continueBusy: boolean;
  // Answers given on this page, shown when the server's results cannot be loaded
  clientResults: ClientResult[];
  results: { final?: FinalResults; client?: ClientResult[] } | null;
}

export type QuizAction =
  | { type: "registrationNeeded" }
  | { type: "userKnown"; username: string; questionOrder?: number[] }
  | { type: "waitingForApproval"; values: Record<string, string> }
  | { type: "registrationUpdated"; values: Record<string, string> }
  | { type: "serverState"; allowSkip: boolean; state: ServerState; questionOrder?: number[] }
  | { type: "testStarted"; index: number }
  | { type: "optionClicked"; option: number }
  | { type: "textChanged"; text: string }
  | { type: "answerSent" }
  | { type: "answerUnlocked" }
  | { type: "answerAccepted"; index: number; answer: Answer; feedback: Feedback | null }
  | { type: "skipSent" }
  | { type: "skipFailed" }
  | { type: "skipAccepted"; index: number }
  | { type: "continued"; target: number | null }
  | { type: "finalResults"; results: FinalResults }
  | { type: "clientResults" };

export function initialState(questions: ClientQuestion[]): QuizState {
  return {
    phase: "loading",
    username: null,
    waitingValues: {},
    questions: initialQuestions(questions),
    current: 0,
    allowSkip: false,
    mode: "answering",
    selected: [],
    textAnswer: "",
    answerLocked: false,
    feedback: null,
    skipBusy: false,
    continueBusy: false,
    clientResults: [],
    results: null,
  };
}

export const allAnswered = (state: QuizState) => answeredCount(state.questions) === state.questions.length;

// The question at the index, ready for an answer. With every question answered nothing opens:
// the last one stays on the screen until the results arrive
function openQuestion(state: QuizState, index: number): QuizState {
  if (allAnswered(state)) return state;
  const question = state.questions[index];
  return {
    ...state,
    current: index,
    mode: "answering",
    selected: [],
    textAnswer: question.type === "text" ? question.default_value || "" : "",
    feedback: null,
    skipBusy: false,
    continueBusy: false,
  };
}

function changeQuestion(state: QuizState, index: number, change: Partial<QuizQuestion>): QuizState {
  return { ...state, questions: state.questions.map((q, i) => (i === index ? { ...q, ...change } : q)) };
}

function toggleOption(state: QuizState, option: number): number[] {
  if (state.questions[state.current].is_multiple_choice) {
    return state.selected.includes(option) ? state.selected.filter((i) => i !== option) : [...state.selected, option];
  }
  // Clicking the selected option again clears the selection
  return state.selected[0] === option ? [] : [option];
}

function clientResult(question: QuizQuestion, answer: Answer, feedback: Feedback | null): ClientResult {
  const options = question.options || [];
  return {
    question: question.question,
    image: question.image,
    file: question.file,
    selectedAnswer:
      typeof answer === "string"
        ? answer
        : Array.isArray(answer)
          ? answer.map((i) => options[i]).join(" | ")
          : options[answer],
    isCorrect: feedback ? feedback.isCorrect : null,
    correctAnswer: null,
    isText: typeof answer === "string",
  };
}

export function quizReducer(state: QuizState, action: QuizAction): QuizState {
  switch (action.type) {
    case "registrationNeeded":
      return { ...state, phase: "registration" };
    case "userKnown":
      return {
        ...state,
        username: action.username,
        questions: applyQuestionOrder(state.questions, action.questionOrder),
      };
    case "waitingForApproval":
      return { ...state, phase: "waiting", waitingValues: action.values };
    case "registrationUpdated":
      return { ...state, waitingValues: action.values, username: action.values.username };
    case "serverState":
      return {
        ...state,
        allowSkip: action.allowSkip,
        questions: applyQuestionOrder(applyServerState(state.questions, action.state), action.questionOrder),
      };
    case "testStarted":
      return openQuestion({ ...state, phase: "test", clientResults: [], current: action.index }, action.index);
    case "optionClicked":
      if (state.answerLocked || state.mode !== "answering" || state.questions[state.current].status === "answered") {
        return state;
      }
      return { ...state, selected: toggleOption(state, action.option) };
    case "textChanged":
      return { ...state, textAnswer: action.text };
    case "answerSent":
      return { ...state, answerLocked: true };
    case "answerUnlocked":
      return { ...state, answerLocked: false };
    case "answerAccepted": {
      const question = state.questions[action.index];
      return {
        ...changeQuestion(state, action.index, { status: "answered", selectedAnswer: action.answer }),
        clientResults: [...state.clientResults, clientResult(question, action.answer, action.feedback)],
        answerLocked: false,
        feedback: action.feedback,
        mode: action.feedback ? "feedback" : "advancing",
      };
    }
    case "skipSent":
      return { ...state, skipBusy: true };
    case "skipFailed":
      return { ...state, skipBusy: false };
    case "skipAccepted":
      return changeQuestion(state, action.index, { status: "skipped" });
    case "continued": {
      // Leaving a question without an answer keeps it reachable from the navigation bar
      const left =
        state.questions[state.current].status === "answered"
          ? state
          : changeQuestion(state, state.current, { status: "skipped" });
      const { target } = action;
      const index =
        target === null
          ? nextQuestionIndex(left.questions, left.current)
          : target >= 0 && target < left.questions.length
            ? target
            : left.current;
      return openQuestion({ ...left, continueBusy: true }, index);
    }
    case "finalResults":
      return { ...state, phase: "results", results: { final: action.results } };
    case "clientResults":
      return { ...state, phase: "results", results: { client: state.clientResults } };
  }
}

// The answer of the current question as the server takes it, or null when nothing is entered
export function givenAnswer(state: QuizState): Answer | null {
  const question = state.questions[state.current];
  if (question.type === "text") return state.textAnswer.trim() ? state.textAnswer : null;
  if (state.selected.length === 0) return null;
  return question.is_multiple_choice ? [...state.selected].sort((a, b) => a - b) : state.selected[0];
}

// How the feedback marks an option of a choice question
export type OptionMark = "correct" | "incorrect" | "missed" | null;

export function optionMark(question: QuizQuestion, selected: number[], feedback: Feedback | null, option: number): OptionMark {
  if (!feedback || question.type === "text") return null;
  if (question.is_multiple_choice) {
    const correct = Array.isArray(feedback.correctAnswer) ? feedback.correctAnswer.includes(option) : false;
    if (selected.includes(option)) return correct ? "correct" : "incorrect";
    return correct ? "missed" : null;
  }
  if (selected[0] === option) return feedback.isCorrect ? "correct" : "incorrect";
  return !feedback.isCorrect && feedback.correctAnswer === option ? "correct" : null;
}

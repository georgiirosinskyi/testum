import { useCallback, useEffect, useRef, useState } from "react";
import { errorFromResponse } from "./connection";
import { useAutoHideError } from "./ErrorMessage";
import {
  deadlineFrom,
  generateRequestToken,
  pickQuestionIndex,
  registrationValues,
  skipNeedsRequest,
  type QuizPageData,
  type ServerState,
} from "./logic";
import { allAnswered, givenAnswer, initialState, quizReducer, type QuizAction, type QuizState } from "./quizState";
import type { FinalResults } from "./Results";
import { getCookie, saveRegistrationData, setCookie } from "./storage";
import type { Connection } from "./useConnection";
import { useTimer } from "./useTimer";

interface VerifyResponse extends ServerState {
  valid?: boolean;
  user_id: string;
  username: string;
  approved?: boolean;
  requires_approval?: boolean;
  question_order?: number[];
  test_completed?: boolean;
  final_results?: FinalResults;
  next_question_index?: number;
  time_limit?: number;
  remaining_seconds?: number;
  allow_skip_questions?: boolean;
  message?: string;
  // While waiting for approval: the stored registration data
  user_data?: Record<string, unknown>;
}

// How often the results page asks whether the correct answers are open (show_answers_on_completion)
const ANSWERS_POLL_MS = 5000;
const APPROVAL_POLL_MS = 1000;

// Like useReducer, but the new state is readable right after dispatch: the async flows below
// outlive a render and must not see the state of the render they started in
function useLiveReducer(initial: () => QuizState) {
  const [state, setState] = useState(initial);
  const live = useRef(state);
  const dispatch = useCallback((action: QuizAction) => {
    live.current = quizReducer(live.current, action);
    setState(live.current);
  }, []);
  return [state, live, dispatch] as const;
}

// The way of a user through the page: registration, approval, questions, results.
// The functions use only refs, `live` and stable callbacks, so timers may keep any render's copy
export function useQuizSession(page: QuizPageData, { fetchWithRetry, sendJson }: Connection) {
  const t = page.translations;
  const [state, live, dispatch] = useLiveReducer(() => initialState(page.questions));
  const timer = useTimer();
  const [waitingError, showWaitingError, hideWaitingError] = useAutoHideError();
  const [testError, showTestError, hideTestError] = useAutoHideError();

  const userIdRef = useRef<string | null>(null);
  const approvalTimerRef = useRef<number | undefined>(undefined);
  const checkingApprovalRef = useRef(false);
  const finishingRef = useRef(false);
  const questionStartRef = useRef<Promise<unknown>>(Promise.resolve());

  // Notify the server when a question is shown (timing and the admin overview).
  // An answer waits for this request, so the server always gets them in order.
  const notifyQuestionStart = () => {
    const { questions, current } = live.current;
    questionStartRef.current = sendJson("api/question-start", {
      user_id: userIdRef.current,
      question_id: questions[current].id,
    }).catch((error) => console.log("Failed to notify question start:", error));
    return questionStartRef.current;
  };

  // ----- Results -----

  const showResults = async () => {
    timer.stop();
    try {
      // The same data as after a page reload, so both screens look the same
      const response = await fetchWithRetry(`api/verify-user/${userIdRef.current}`);
      const data: VerifyResponse = await response.json();
      if (response.ok && data.valid && data.test_completed && data.final_results) {
        dispatch({ type: "finalResults", results: data.final_results });
        return;
      }
    } catch (error) {
      console.error("Error fetching final results from server:", error);
    }
    dispatch({ type: "clientResults" });
  };

  const finishByTimeout = async () => {
    if (finishingRef.current) return;
    finishingRef.current = true;
    timer.stop();
    showTestError(t.time_is_up);
    try {
      await sendJson("api/finish-test", { user_id: userIdRef.current, reason: "timeout" });
    } catch {
      console.warn("Failed to notify server about timeout");
    }
    await showResults();
  };

  // The server already finished the test (an answer came after the time limit)
  const showResultsAfterTimeout = async () => {
    finishingRef.current = true;
    await showResults();
  };

  // ----- Start -----

  const startTest = async (index: number, deadline: number | null) => {
    dispatch({ type: "testStarted", index });
    timer.start(deadline, finishByTimeout);
    if (allAnswered(live.current)) await showResults();
    else await notifyQuestionStart();
  };

  const startFromServerState = async (data: VerifyResponse, index: () => number) => {
    dispatch({
      type: "serverState",
      allowSkip: !!data.allow_skip_questions,
      state: data,
      questionOrder: data.question_order,
    });
    await startTest(index(), deadlineFrom(data.time_limit, data.remaining_seconds, Date.now()));
  };

  const checkApprovalStatus = async () => {
    if (!userIdRef.current || checkingApprovalRef.current) return;
    // One check at a time: while the connection is down, more checks would start the quiz several times
    checkingApprovalRef.current = true;
    hideWaitingError();
    try {
      const response = await fetchWithRetry(`api/verify-user/${userIdRef.current}`);
      const data: VerifyResponse = await response.json();
      if (!response.ok || !data.valid) {
        showWaitingError(data.message || t.status_check_error);
      } else if (data.approved && live.current.phase === "waiting") {
        window.clearInterval(approvalTimerRef.current);
        await startFromServerState(data, () => 0);
      }
    } catch (error) {
      showWaitingError(t.error_prefix + (error as Error).message);
    } finally {
      checkingApprovalRef.current = false;
    }
  };

  const waitForApproval = (values: Record<string, string>) => {
    dispatch({ type: "waitingForApproval", values });
    window.clearInterval(approvalTimerRef.current);
    approvalTimerRef.current = window.setInterval(checkApprovalStatus, APPROVAL_POLL_MS);
  };

  const resume = async () => {
    const storedUserId = getCookie("user_id");
    if (!storedUserId) {
      dispatch({ type: "registrationNeeded" });
      return;
    }
    try {
      // Retries until the server answers instead of falling back to the registration form
      const response = await fetchWithRetry(`api/verify-user/${storedUserId}`);
      const data: VerifyResponse = await response.json();
      if (!response.ok || !data.valid) {
        dispatch({ type: "registrationNeeded" });
        return;
      }
      userIdRef.current = data.user_id;
      dispatch({ type: "userKnown", username: data.username, questionOrder: data.question_order });
      if (data.requires_approval && !data.approved) {
        waitForApproval(registrationValues(page.registrationFields, data.user_data));
      } else if (data.test_completed && data.final_results) {
        dispatch({ type: "finalResults", results: data.final_results });
      } else {
        await startFromServerState(data, () => pickQuestionIndex(live.current.questions, data.next_question_index ?? 0));
      }
    } catch {
      dispatch({ type: "registrationNeeded" });
    }
  };

  // Page load: resume the stored user, or show the registration form
  useEffect(() => {
    resume();
    return () => window.clearInterval(approvalTimerRef.current);
    // Runs once on page load
  }, []);

  // The correct answers open when every user has finished: the results page asks the
  // server until then and shows them without a reload
  const final = state.results?.final;
  const waitingForAnswers = state.phase === "results" && !!final?.show_answers_on_completion && !final.all_completed;
  useEffect(() => {
    if (!waitingForAnswers || !userIdRef.current) return;
    const poll = window.setInterval(async () => {
      try {
        const response = await fetch(`api/verify-user/${userIdRef.current}`, { cache: "no-store" });
        if (!response.ok) return;
        const data: VerifyResponse = await response.json();
        if (data.test_completed && data.final_results?.all_completed) {
          dispatch({ type: "finalResults", results: data.final_results });
        }
      } catch {
        // No connection: the next check tries again
      }
    }, ANSWERS_POLL_MS);
    return () => window.clearInterval(poll);
  }, [waitingForAnswers, dispatch]);

  // ----- Registration: both return the error to show, or null -----

  const register = async (values: Record<string, string>): Promise<string | null> => {
    try {
      const response = await sendJson("api/register", { ...values, registration_token: generateRequestToken() });
      const data = await response.json();
      if (!response.ok) return data.error || t.registration_error;
      userIdRef.current = data.user_id;
      setCookie("user_id", data.user_id);
      saveRegistrationData(values);
      dispatch({ type: "userKnown", username: data.username, questionOrder: data.question_order });
      if (data.requires_approval && !data.approved) waitForApproval(values);
      else await startFromServerState(data, () => 0); // A new user starts from the beginning
      return null;
    } catch (error) {
      return t.error_prefix + (error as Error).message;
    }
  };

  // A user waiting for approval corrects the name or the fields
  const updateRegistration = async (values: Record<string, string>): Promise<string | null> => {
    try {
      const response = await sendJson("api/update-registration", { user_id: userIdRef.current, ...values }, "PUT");
      const data = await response.json();
      if (!response.ok) {
        // Approved meanwhile: the check starts the test and closes the dialog
        checkApprovalStatus();
        return data.error || t.update_error;
      }
      dispatch({ type: "registrationUpdated", values });
      saveRegistrationData(values);
      return null;
    } catch (error) {
      return t.error_prefix + (error as Error).message;
    }
  };

  // ----- Questions -----

  // To the target question, or to the next one without an answer; after the last answer, to the results
  const continueToQuestion = async (target: number | null = null) => {
    dispatch({ type: "continued", target });
    if (allAnswered(live.current)) await showResults();
    else notifyQuestionStart();
  };

  // The server refused the request: the results when the time is up, otherwise the error to show
  const handleRefusal = async (response: Response) => {
    const error = await errorFromResponse(response);
    if (!error.timeIsUp) throw new Error(error.message);
    await showResultsAfterTimeout();
  };

  const skipQuestion = async () => {
    dispatch({ type: "skipSent" });
    try {
      const { questions, current: index } = live.current;
      if (skipNeedsRequest(questions, index)) {
        // Timing for this question starts with the question-start request, send it first
        await questionStartRef.current;
        const response = await sendJson("api/skip-question", {
          user_id: userIdRef.current,
          question_id: questions[index].id,
        });
        if (!response.ok) {
          await handleRefusal(response);
          return;
        }
        // The next question is shown in the same render as the skipped state
        dispatch({ type: "skipAccepted", index });
      }
      await continueToQuestion();
    } catch (error) {
      showTestError(t.skip_error + (error as Error).message);
      dispatch({ type: "skipFailed" });
    }
  };

  const submitAnswer = async () => {
    const index = live.current.current;
    const question = live.current.questions[index];
    const answer = givenAnswer(live.current);
    if (answer === null) {
      showTestError(
        question.type === "text"
          ? t.please_enter_answer
          : question.is_multiple_choice
            ? t.please_select_at_least_one
            : t.please_select_answer,
      );
      return;
    }
    hideTestError();
    // Locked: a retried request sends the same answer, so it must not change
    dispatch({ type: "answerSent" });
    try {
      // Timing for this question starts with the question-start request, send it first
      await questionStartRef.current;
      const response = await sendJson("api/submit-answer", {
        user_id: userIdRef.current,
        question_id: question.id,
        selected_answer: answer,
      });
      if (!response.ok) {
        await handleRefusal(response);
        dispatch({ type: "answerUnlocked" });
        return;
      }
      const text = await response.text();
      let data;
      try {
        data = JSON.parse(text);
      } catch {
        throw new Error(`Invalid JSON response: ${text.substring(0, 100)}`);
      }
      // Without show_right_answer there is no feedback and the page moves on by itself:
      // the answered state and the next question are rendered together, without a pause
      const hidden = data.is_correct === undefined;
      dispatch({
        type: "answerAccepted",
        index,
        answer,
        feedback: hidden
          ? null
          : {
              isCorrect: data.is_correct,
              correctAnswer: data.correct_answer,
              checkerError: data.checker_error,
              correctValue: data.correct_value,
            },
      });
      if (hidden) await continueToQuestion();
    } catch (error) {
      showTestError(t.submit_error + (error as Error).message);
      dispatch({ type: "answerUnlocked" });
    }
  };

  return {
    state,
    remaining: timer.remaining,
    waitingError,
    testError,
    register,
    updateRegistration,
    selectOption: (option: number) => dispatch({ type: "optionClicked", option }),
    changeText: (text: string) => dispatch({ type: "textChanged", text }),
    submitAnswer,
    skipQuestion,
    continueToQuestion,
  };
}

export type QuizSession = ReturnType<typeof useQuizSession>;

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createFetchWithRetry, shouldReloadForNewQuiz, type FetchWithRetry } from "./connection";
import type { QuizPageData } from "./logic";

const QUIZ_VERSION_POLL_MS = 5000;

export interface Connection {
  fetchWithRetry: FetchWithRetry;
  sendJson: (url: string, body: unknown, method?: "POST" | "PUT") => Promise<Response>;
  bannerText: string; // Shown while requests wait for the connection or the page reloads
}

// Requests of the page, and the reload when the server switches to another quiz
export function useConnection(page: QuizPageData): Connection {
  const t = page.translations;
  const [waitingRequests, setWaitingRequests] = useState(0);
  const [quizChangedText, setQuizChangedText] = useState("");
  const reloadingRef = useRef(false);

  const reloadForNewQuiz = useCallback(() => {
    if (reloadingRef.current) return;
    reloadingRef.current = true;
    if (shouldReloadForNewQuiz(page.quizVersion)) {
      setQuizChangedText(t.quiz_changed);
      location.reload();
    } else {
      setQuizChangedText(t.quiz_changed_reload);
    }
  }, [page.quizVersion, t]);

  const fetchWithRetry = useMemo(
    () =>
      createFetchWithRetry({
        quizVersion: page.quizVersion,
        onWaitingChange: (change) => setWaitingRequests((count) => count + change),
        onQuizChanged: reloadForNewQuiz,
      }),
    [page.quizVersion, reloadForNewQuiz],
  );

  const sendJson = useCallback(
    (url: string, body: unknown, method: "POST" | "PUT" = "POST") =>
      fetchWithRetry(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    [fetchWithRetry],
  );

  // Pages that stay open without requests learn about a new quiz by polling its version
  useEffect(() => {
    if (!page.quizVersion) return;
    const poll = window.setInterval(async () => {
      try {
        const response = await fetch("api/quiz-version", { cache: "no-store" });
        if (!response.ok) return;
        const data = await response.json();
        if (data.quiz_version && data.quiz_version !== page.quizVersion) reloadForNewQuiz();
      } catch {
        // No connection: the next poll tries again
      }
    }, QUIZ_VERSION_POLL_MS);
    return () => window.clearInterval(poll);
  }, [page.quizVersion, reloadForNewQuiz]);

  return { fetchWithRetry, sendJson, bannerText: quizChangedText || (waitingRequests > 0 ? t.connection_lost : "") };
}

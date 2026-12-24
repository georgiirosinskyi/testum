// The test: progress and timer, the current question, the buttons and the question bar.
import { Button, Flex, Progress, Tag, Typography } from "antd";
import { ClockCircleOutlined } from "@ant-design/icons";
import { ErrorMessage } from "./ErrorMessage";
import { answeredCount, formatTimer, showNavigation, skipButtonMode, timerLevel, type QuizPageData } from "./logic";
import { QuestionView } from "./QuestionView";
import { givenAnswer } from "./quizState";
import type { QuizSession } from "./useQuizSession";

function Timer({ remaining }: { remaining: number }) {
  const level = timerLevel(remaining);
  return (
    <Tag
      id="timer"
      icon={<ClockCircleOutlined />}
      color={level === "danger" ? "error" : level === "warning" ? "warning" : "default"}
      className={`quiz-timer${level ? ` ${level}` : ""}`}
    >
      <span id="timer-value">{formatTimer(remaining)}</span>
    </Tag>
  );
}

export function TestView({
  page,
  session,
  onZoom,
}: {
  page: QuizPageData;
  session: QuizSession;
  onZoom: (image: string) => void;
}) {
  const t = page.translations;
  const { state, remaining } = session;
  const { questions, current, mode, answerLocked } = state;
  // The elements stay in the page while another section is shown, only without a question
  const question = state.phase === "test" ? questions[current] : undefined;
  const skipMode = question ? skipButtonMode(questions, current, state.allowSkip) : "hidden";
  const submitDisabled = !question || question.status === "answered" || answerLocked || givenAnswer(state) === null;

  return (
    <Flex vertical gap={16}>
      <Flex justify="space-between" align="center" gap={12} className="quiz-status">
        <Flex vertical className="quiz-progress">
          <Typography.Text type="secondary">
            {t.question_n_of_m.replace("{n}", String(current + 1)).replace("{m}", String(questions.length))}
          </Typography.Text>
          <Progress
            percent={questions.length ? Math.round((answeredCount(questions) / questions.length) * 100) : 0}
            showInfo={false}
            size="small"
          />
        </Flex>
        {remaining !== null && <Timer remaining={remaining} />}
      </Flex>

      <ErrorMessage id="test-error" message={session.testError} />

      <div id="current-question-container" onCopy={(event) => event.preventDefault()}>
        {question && (
          <QuestionView
            key={question.id}
            state={state}
            t={t}
            onSelect={session.selectOption}
            onText={session.changeText}
            onZoom={onZoom}
          />
        )}
      </div>

      <Flex justify="space-between" align="center" gap={12} className="button-container">
        <Button
          size="large"
          id="skip-question-btn"
          className={`action${skipMode !== "hidden" && mode === "answering" ? "" : " hidden"}`}
          onClick={session.skipQuestion}
          disabled={state.skipBusy}
        >
          {skipMode === "next" ? t.next_button : t.skip_short}
        </Button>
        <span className="button-spacer" />
        <Button
          type="primary"
          size="large"
          id="submit-answer-btn"
          className={mode === "answering" ? undefined : "hidden"}
          onClick={session.submitAnswer}
          disabled={submitDisabled}
          loading={answerLocked && mode === "answering"}
        >
          {t.submit_answer}
        </Button>
        <Button
          type="primary"
          size="large"
          id="continue-btn"
          className={mode === "feedback" ? undefined : "hidden"}
          onClick={() => session.continueToQuestion()}
          disabled={state.continueBusy}
        >
          {t.continue_button}
        </Button>
      </Flex>

      <Flex wrap gap={8} id="nav">
        {question &&
          showNavigation(state.allowSkip, !!page.questionNavigation) &&
          questions.map((q, index) => {
            const isCurrent = index === current;
            return (
              <Button
                key={q.id}
                className={`q-btn ${isCurrent ? "current" : q.status}`}
                type={isCurrent ? "primary" : "default"}
                ghost={isCurrent}
                disabled={!isCurrent && q.status === "unseen"}
                onClick={() => !isCurrent && q.status !== "unseen" && session.continueToQuestion(index)}
              >
                {index + 1}
              </Button>
            );
          })}
      </Flex>
    </Flex>
  );
}

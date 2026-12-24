// One question: text, image, attachment and the options or the text field with the feedback.
import { Alert, Card, Input, Tag, Typography } from "antd";
import { PaperClipOutlined } from "@ant-design/icons";
import { formatPoints, isImagePath, pointsWord, relativePath } from "./logic";
import { optionMark, type QuizState } from "./quizState";

// Quiz text may contain HTML written by the quiz author
const html = (value: string) => ({ __html: value });

// "feedback-*" classes mark the result of the answer; the tag in the option says the same in words
const MARKS = {
  correct: { className: "feedback-correct", label: "correct_answer_label", color: "success" },
  incorrect: { className: "feedback-incorrect", label: "your_answer_label", color: "error" },
  missed: { className: "feedback-missed", label: "also_correct_label", color: "processing" },
};

interface Props {
  state: QuizState;
  t: Record<string, string>;
  onSelect: (option: number) => void;
  onText: (text: string) => void;
  onZoom: (image: string) => void;
}

function TextAnswer({ state, t, onText }: Props) {
  const { feedback, mode } = state;
  const question = state.questions[state.current];
  const isAnswered = question.status === "answered";
  return (
    <div className="text-input-container">
      <Typography.Text type="secondary">{t.enter_answer_label}</Typography.Text>
      <Input.TextArea
        id="text-answer-input"
        className={`text-answer-input${feedback ? (feedback.isCorrect ? " feedback-correct" : " feedback-incorrect") : ""}`}
        placeholder={t.enter_answer_placeholder}
        autoSize={{ minRows: 4 }}
        value={isAnswered && mode === "answering" ? String(question.selectedAnswer ?? "") : state.textAnswer}
        disabled={isAnswered || state.answerLocked || mode !== "answering"}
        status={feedback ? (feedback.isCorrect ? undefined : "error") : undefined}
        onChange={(event) => onText(event.target.value)}
      />
      <div id="checker-feedback">
        {feedback && !feedback.isCorrect && feedback.checkerError && (
          <Alert className="checker-error" type="warning" showIcon title={feedback.checkerError} />
        )}
        {feedback && !feedback.isCorrect && feedback.correctValue && (
          <Alert
            className="correct-value-display"
            type="success"
            title={t.correct_answer_value}
            description={<pre className="correct-value">{feedback.correctValue}</pre>}
          />
        )}
        {feedback && feedback.isCorrect && (
          <Tag color="success" className="text-feedback-tag">
            {t.correct_answer_label}
          </Tag>
        )}
      </div>
    </div>
  );
}

function Options({ state, t, onSelect }: Props) {
  const question = state.questions[state.current];
  const isAnswered = question.status === "answered";
  const disabled = isAnswered || state.mode !== "answering";
  const chosen = isAnswered ? [question.selectedAnswer].flat() : state.selected;
  return (
    <div className="options">
      {question.is_multiple_choice && (
        <Typography.Paragraph type="secondary" className="multiple-choice-hint">
          {t.multiple_choice_hint}
        </Typography.Paragraph>
      )}
      {(question.options || []).map((option, index) => {
        const markName = optionMark(question, state.selected, state.feedback, index);
        const mark = markName && MARKS[markName];
        const classes = ["option", "quiz-option", question.is_multiple_choice ? "multiple" : "single"];
        if (chosen.includes(index)) classes.push("selected");
        if (mark) classes.push(mark.className);
        if (disabled) classes.push("disabled");
        return (
          <div
            key={index}
            id={`option_${index}`}
            className={classes.join(" ")}
            data-option-index={index}
            onClick={() => onSelect(index)}
          >
            <span className="option-marker" />
            {isImagePath(option) ? (
              <div className="option-content">
                <img src={relativePath(option)} alt={`Option ${index + 1}`} className="option-image" />
              </div>
            ) : (
              <span className="option-text" dangerouslySetInnerHTML={html(option)} />
            )}
            {mark && (
              <Tag color={mark.color} className="option-feedback">
                {t[mark.label]}
              </Tag>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function QuestionView(props: Props) {
  const { state, t, onZoom } = props;
  const question = state.questions[state.current];
  const points = question.points || 1;
  return (
    <Card className="current-question active-question">
      {points !== 1 && (
        <Tag color="gold" className="question-points-badge">
          🏆 {formatPoints(points)} {pointsWord(points, t)}
        </Tag>
      )}
      {question.question && <div className="question-text" dangerouslySetInnerHTML={html(question.question)} />}
      {question.image && (
        <img
          src={relativePath(question.image)}
          alt="Question image"
          className="question-image quiz-question-img"
          onClick={() => onZoom(relativePath(question.image!))}
        />
      )}
      {question.file && (
        <a href={relativePath(question.file)} download className="question-file">
          <PaperClipOutlined className="question-file-icon" />
          <span className="question-file-name">{question.file.split("/").pop()}</span>
        </a>
      )}
      {question.type === "text" ? <TextAnswer {...props} /> : <Options {...props} />}
    </Card>
  );
}

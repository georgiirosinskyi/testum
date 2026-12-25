// The quiz page: every section stays in the page and the phase of the session shows one of them.
import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { Alert, Card, Flex, Image as ImagePreview, Result, Spin, Tag, Typography } from "antd";
import { EditOutlined, UserOutlined } from "@ant-design/icons";
import { pictureUrl } from "../shared/background";
import { getServerData } from "../shared/serverData";
import { ErrorMessage, useAutoHideError } from "./ErrorMessage";
import { isImagePath, relativePath, type ClientQuestion, type QuizPageData } from "./logic";
import { RegistrationEditor, RegistrationForm } from "./Registration";
import { ClientResultsView, FinalResultsView } from "./Results";
import { TestView } from "./TestView";
import { useConnection } from "./useConnection";
import { useQuizSession } from "./useQuizSession";

function Section({ id, visible, children }: { id: string; visible: boolean; children: ReactNode }) {
  return (
    <div id={id} className={`section${visible ? "" : " hidden"}`}>
      {children}
    </div>
  );
}

// The user's name; `onEdit` makes it a button that opens the registration data
function UserTag({ username, title, onEdit }: { username: string; title: string; onEdit?: () => void }) {
  return (
    <Tag
      id="user-info"
      icon={<UserOutlined />}
      className={`user-info${onEdit ? " editable" : ""}`}
      {...(onEdit && {
        role: "button",
        tabIndex: 0,
        title,
        onClick: onEdit,
        onKeyDown: (event: KeyboardEvent) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            onEdit();
          }
        },
      })}
    >
      <span id="username-display">{username}</span>
      {onEdit && <EditOutlined id="edit-registration-icon" className="user-info-edit" />}
    </Tag>
  );
}

// Load every quiz image while the user fills the registration form
function preloadImages(questions: ClientQuestion[]) {
  for (const question of questions) {
    [question.image, ...(question.options || [])].filter(isImagePath).forEach((url) => {
      new Image().src = relativePath(url!);
    });
  }
}

export function QuizApp({ page }: { page: QuizPageData }) {
  const t = page.translations;
  const { version } = getServerData();
  const connection = useConnection(page);
  const session = useQuizSession(page, connection);
  const { phase, username, waitingValues, results, questions } = session.state;
  const [zoomImage, setZoomImage] = useState<string | null>(null);
  const [editOpen, setEditOpen] = useState(false);
  const [updateSaved, showUpdateSaved, hideUpdateSaved] = useAutoHideError();

  useEffect(() => preloadImages(page.questions), [page.questions]);

  // Only until the approval: once the test starts the dialog closes by itself
  const canEditRegistration = phase === "waiting";
  const openRegistrationEditor = () => {
    hideUpdateSaved();
    setEditOpen(true);
  };

  const resultsProps = { showFinalList: page.showFinalList, showRightAnswer: page.showRightAnswer, t };

  return (
    <>
      {page.logos?.left && <img src={pictureUrl(page.logos.left)} className="corner-image top-left" alt="" />}
      {page.logos?.right && <img src={pictureUrl(page.logos.right)} className="corner-image top-right" alt="" />}
      <div id="connection-banner" className={`connection-banner${connection.bannerText ? "" : " hidden"}`} role="status">
        {connection.bannerText && <Alert type="warning" banner title={connection.bannerText} />}
      </div>
      {/* The question image opens over the page, where it can be zoomed (wheel, buttons) and dragged */}
      <div className="hidden">
        <ImagePreview
          src={zoomImage || undefined}
          alt=""
          preview={{ open: !!zoomImage, onOpenChange: (open) => !open && setZoomImage(null) }}
        />
      </div>
      <RegistrationEditor
        page={page}
        open={editOpen && canEditRegistration}
        initialValues={waitingValues}
        onSave={session.updateRegistration}
        onSaved={() => {
          setEditOpen(false);
          showUpdateSaved(t.data_updated);
        }}
        onClose={() => setEditOpen(false)}
      />
      <main className="quiz-page">
        <Card className="container">
          <Flex vertical gap={8} className="quiz-header">
            {username && (
              <UserTag
                username={username}
                title={t.edit_registration_button}
                onEdit={canEditRegistration ? openRegistrationEditor : undefined}
              />
            )}
            <Typography.Title level={3} className="quiz-title">
              {page.title}
            </Typography.Title>
          </Flex>

          <Section id="loading" visible={phase === "loading"}>
            <Flex vertical align="center" gap={12}>
              <Spin size="large" />
              <Typography.Text strong>{t.loading}</Typography.Text>
              <Typography.Text type="secondary">{t.checking_data}</Typography.Text>
            </Flex>
          </Section>

          <Section id="registration" visible={phase === "registration"}>
            <RegistrationForm page={page} onRegister={session.register} />
          </Section>

          <Section id="waiting-approval" visible={phase === "waiting"}>
            <Result icon={<Spin size="large" />} title={t.waiting_title} subTitle={t.waiting_description} />
            <ErrorMessage id="waiting-error" message={session.waitingError} />
            <ErrorMessage id="registration-update-saved" type="success" message={updateSaved} />
            <Typography.Paragraph type="secondary" className="edit-registration-hint">
              {t.edit_registration_hint}
            </Typography.Paragraph>
          </Section>

          <Section id="test-section" visible={phase === "test"}>
            <TestView page={page} session={session} onZoom={setZoomImage} />
          </Section>

          <Section id="results" visible={phase === "results"}>
            <div id="results-content">
              {results?.final && (
                <FinalResultsView results={results.final} totalQuestions={questions.length} {...resultsProps} />
              )}
              {results?.client && <ClientResultsView results={results.client} {...resultsProps} />}
            </div>
          </Section>
        </Card>
        <div className="page-footer">Testum v{version}</div>
      </main>
    </>
  );
}

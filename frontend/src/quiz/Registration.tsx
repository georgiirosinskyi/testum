// The registration form, and the dialog where a user waiting for approval corrects it.
import { useEffect, useMemo, useRef, useState } from "react";
import { Button, Form, Input, Modal, Select, Typography } from "antd";
import { ErrorMessage, useAutoHideError } from "./ErrorMessage";
import { registrationProblem, type QuizPageData } from "./logic";
import { loadRegistrationData } from "./storage";

// Sends the values; returns the error to show, or null
type Send = (values: Record<string, string>) => Promise<string | null>;

// A registration field with a fixed list of values (registration.field_options): a choice in their order
function FieldSelect({
  field,
  id,
  className,
  value,
  placeholder,
  onChange,
}: {
  field: QuizPageData["registrationFields"][number];
  id: string;
  className: string;
  value: string;
  placeholder: string;
  onChange: (value: string) => void;
}) {
  return (
    <Select
      id={id}
      className={className}
      data-field-name={field.name}
      value={value || undefined}
      placeholder={placeholder}
      showSearch
      options={(field.options || []).map((option) => ({ value: option, label: option }))}
      onChange={onChange}
    />
  );
}

export function RegistrationForm({ page, onRegister }: { page: QuizPageData; onRegister: Send }) {
  const t = page.translations;
  const [error, showError, hideError] = useAutoHideError();
  const [registering, setRegistering] = useState(false);
  const saved = useMemo(loadRegistrationData, []);
  const inputs = useRef<Record<string, HTMLInputElement | null>>({});
  // Values chosen in the fields with a list (the text fields are read from the inputs)
  const [chosen, setChosen] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      page.registrationFields
        .filter((field) => field.options?.includes(saved[field.name]))
        .map((field) => [field.name, saved[field.name]]),
    ),
  );

  const submit = async () => {
    const values: Record<string, string> = { username: (inputs.current.username?.value || "").trim() };
    for (const field of page.registrationFields) {
      const value = field.options?.length ? chosen[field.name] : inputs.current[field.name]?.value;
      values[field.name] = (value || "").trim();
    }
    const problem = registrationProblem(values, page.registrationFields, t);
    if (problem) {
      showError(problem);
      return;
    }
    hideError();
    // Disabled so a slow or retried request is not sent twice
    setRegistering(true);
    const refusal = await onRegister(values);
    if (refusal) showError(refusal);
    setRegistering(false);
  };

  return (
    <>
      <Typography.Paragraph type="secondary">{t.register_title}</Typography.Paragraph>
      <ErrorMessage id="registration-error" message={error} />
      <Form layout="vertical" size="large" requiredMark={false} onFinish={submit} className="registration-form">
        <Form.Item label={page.usernameLabel} htmlFor="username">
          <Input
            id="username"
            defaultValue={saved.username || ""}
            autoComplete="off"
            ref={(element) => {
              inputs.current.username = element?.input || null;
            }}
          />
        </Form.Item>
        {page.registrationFields.map((field) => (
          <Form.Item key={field.name} label={field.label} htmlFor={`field-${field.name}`}>
            {field.options?.length ? (
              <FieldSelect
                field={field}
                id={`field-${field.name}`}
                className="registration-field registration-select"
                value={chosen[field.name] || ""}
                placeholder={t.choose_from_list}
                onChange={(value) => setChosen((values) => ({ ...values, [field.name]: value }))}
              />
            ) : (
              <Input
                id={`field-${field.name}`}
                className="registration-field"
                data-field-name={field.name}
                defaultValue={saved[field.name] || ""}
                autoComplete="off"
                ref={(element) => {
                  inputs.current[field.name] = element?.input || null;
                }}
              />
            )}
          </Form.Item>
        ))}
        <Button type="primary" htmlType="submit" block className="register-btn" disabled={registering} loading={registering}>
          {t.register_button}
        </Button>
      </Form>
    </>
  );
}

export function RegistrationEditor({
  page,
  open,
  initialValues,
  onSave,
  onSaved,
  onClose,
}: {
  page: QuizPageData;
  open: boolean;
  initialValues: Record<string, string>;
  onSave: Send;
  onSaved: () => void;
  onClose: () => void;
}) {
  const t = page.translations;
  const [values, setValues] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, showError, hideError] = useAutoHideError();

  // Every opening starts from the stored data (set during the render, so old values never flash)
  const [wasOpen, setWasOpen] = useState(false);
  if (open !== wasOpen) {
    setWasOpen(open);
    if (open) setValues(initialValues);
  }
  useEffect(() => {
    if (!open) hideError();
  }, [open, hideError]);

  const change = (name: string, value: string) => setValues((current) => ({ ...current, [name]: value }));

  const save = async () => {
    const trimmed = Object.fromEntries(Object.entries(values).map(([name, value]) => [name, value.trim()]));
    const problem = registrationProblem(trimmed, page.registrationFields, t);
    if (problem) {
      showError(problem);
      return;
    }
    hideError();
    setSaving(true);
    const refusal = await onSave(trimmed);
    setSaving(false);
    if (refusal) showError(refusal);
    else onSaved();
  };

  return (
    <Modal
      open={open}
      title={t.edit_registration_title}
      onCancel={onClose}
      destroyOnHidden
      footer={[
        <Button key="cancel" onClick={onClose}>
          {t.cancel}
        </Button>,
        <Button
          key="save"
          type="primary"
          htmlType="submit"
          form="edit-registration-form"
          id="save-registration-btn"
          disabled={saving}
          loading={saving}
        >
          {t.save_changes}
        </Button>,
      ]}
    >
      <Form id="edit-registration-form" layout="vertical" requiredMark={false} onFinish={save}>
        <ErrorMessage id="registration-update-error" message={error} />
        <Form.Item label={page.usernameLabel} htmlFor="waiting-username">
          <Input
            id="waiting-username"
            value={values.username ?? ""}
            autoComplete="off"
            onChange={(event) => change("username", event.target.value)}
          />
        </Form.Item>
        {page.registrationFields.map((field) => {
          const id = `waiting-field-${field.name}`;
          return (
            <Form.Item key={field.name} label={field.label} htmlFor={id}>
              {field.options?.length ? (
                <FieldSelect
                  field={field}
                  id={id}
                  className="waiting-field registration-select"
                  value={values[field.name] ?? ""}
                  placeholder={t.choose_from_list}
                  onChange={(value) => change(field.name, value)}
                />
              ) : (
                <Input
                  id={id}
                  className="waiting-field"
                  data-field-name={field.name}
                  value={values[field.name] ?? ""}
                  autoComplete="off"
                  onChange={(event) => change(field.name, event.target.value)}
                />
              )}
            </Form.Item>
          );
        })}
      </Form>
    </Modal>
  );
}

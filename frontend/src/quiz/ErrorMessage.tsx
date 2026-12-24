import { useCallback, useRef, useState } from "react";
import { Alert } from "antd";

const ERROR_HIDE_MS = 5000;

// Error text that hides itself after a few seconds
export function useAutoHideError(): [string, (message: string) => void, () => void] {
  const [message, setMessage] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((text: string) => {
    window.clearTimeout(timer.current);
    setMessage(text);
    timer.current = window.setTimeout(() => setMessage(""), ERROR_HIDE_MS);
  }, []);
  const hide = useCallback(() => {
    window.clearTimeout(timer.current);
    setMessage("");
  }, []);
  return [message, show, hide];
}

export function ErrorMessage({ id, message, type = "error" }: { id: string; message: string; type?: "error" | "success" }) {
  return (
    <div id={id} className={`error-message${message ? "" : " hidden"}`}>
      {message && <Alert type={type} showIcon title={message} />}
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { Alert, Spin, Typography } from "antd";
import { apiText } from "../shared/api";
import { t } from "../shared/i18n";
import { archiveFileUrl, csvPageUrl, fileLabelKey, type CsvFilters } from "./archive";
import { CsvTable } from "./CsvTable";

// One archive CSV in its own window (/admin/csv/{run}/{file}). The filters are kept in the
// address, so a refresh or a bookmark keeps them.
export function CsvPage({
  run,
  filename,
  filters,
  leftColumns,
}: {
  run: string;
  filename: string;
  filters: CsvFilters;
  leftColumns?: string[];
}) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const label = fileLabelKey(filename);
  const title = `${label ? t(label) : filename} · ${run}`;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await apiText(archiveFileUrl(run, filename));
      if (result.ok) setText(result.text);
      setError(result.ok ? "" : t("files.view_error", { error: result.error || "" }));
    } catch (e) {
      setError(t("files.view_load_error", { error: (e as Error).message }));
    } finally {
      setLoading(false);
    }
  }, [run, filename]);

  useEffect(() => {
    document.title = `${title} · WebQuiz`;
    load();
  }, [title, load]);

  return (
    <div className="csv-page" data-testid="csv-page">
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        {title}
      </Typography.Title>
      {error && <Alert type="error" title={error} style={{ marginBottom: 12 }} />}
      {text === null ? (
        !error && <Spin style={{ display: "block", padding: 40 }} />
      ) : (
        <CsvTable
          text={text}
          leftColumns={leftColumns}
          height="100vh - 90px"
          run={run}
          filename={filename}
          initialFilters={filters}
          onFilters={(next) => window.history.replaceState(null, "", csvPageUrl(run, filename, next))}
          reloading={loading}
          onReload={load}
        />
      )}
    </div>
  );
}

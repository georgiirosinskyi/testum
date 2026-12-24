import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button, Empty, Flex, Select, Table, Typography } from "antd";
import { ExportOutlined, ReloadOutlined } from "@ant-design/icons";
import { t } from "../shared/i18n";
import { csvColumnWidths, parseCsv } from "../shared/format";
import { csvPageUrl, type CsvFilters } from "./archive";
import { columnValues, filterColumns, filterRows, knownFilters } from "./csvFilter";

const TABLE_HEADER_HEIGHT = 40;

function FilterSelect({
  values,
  value,
  placeholder,
  onChange,
  testId,
}: {
  values: string[];
  value?: string;
  placeholder: string;
  onChange: (value?: string) => void;
  testId: string;
}) {
  return (
    <Select
      data-testid={testId}
      aria-label={placeholder}
      allowClear
      showSearch={{ optionFilterProp: "label" }}
      placeholder={placeholder}
      value={value}
      onChange={(next?: string) => onChange(next || undefined)}
      options={values.map((item) => ({ value: item, label: item.replace(/\s+/g, " "), title: item }))}
    />
  );
}

// A CSV file as a table with filters by question and by user, in the viewer and on its own page.
export function CsvTable({
  text,
  leftColumns = [],
  height,
  run,
  filename,
  initialFilters = {},
  onFilters,
  reloading,
  onReload,
}: {
  text: string;
  // Headers of free-text columns: left-aligned, the rest centered
  leftColumns?: string[];
  // CSS height of the filters and the table together, the inside of a calc()
  height: string;
  // The archive file; with both given there is a link to the page of the table
  run?: string;
  filename?: string;
  initialFilters?: CsvFilters;
  onFilters?: (filters: CsvFilters) => void;
  reloading: boolean;
  onReload: () => void;
}) {
  const [chosen, setChosen] = useState<CsvFilters>(initialFilters);
  const bar = useRef<HTMLDivElement>(null);
  const [barHeight, setBarHeight] = useState(44);

  // The filters wrap in a narrow window; the table gets the height that is left
  useLayoutEffect(() => {
    const element = bar.current;
    if (!element) return;
    const observer = new ResizeObserver(() => setBarHeight(element.offsetHeight));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const { header, body, widths, columns, questions, users } = useMemo(() => {
    const rows = parseCsv(text);
    const [first = [], ...rest] = rows;
    const found = filterColumns(first);
    return {
      header: first,
      body: rest,
      // Fixed widths: with a fixed header antd draws the header and the body as two tables,
      // which only stay aligned when every column has a width. Taken from all rows, so
      // the columns do not jump when a filter changes
      widths: csvColumnWidths(rows),
      columns: found,
      questions: columnValues(rest, found.question),
      users: columnValues(rest, found.user),
    };
  }, [text]);

  const { question, user } = knownFilters(chosen, questions, users);
  const visible = useMemo(() => filterRows(body, columns, { question, user }), [body, columns, question, user]);

  const reportFilters = useRef(onFilters);
  reportFilters.current = onFilters;
  useEffect(() => reportFilters.current?.({ question, user }), [question, user]);

  return (
    <div>
      <Flex ref={bar} className="csv-filters" gap={8} wrap align="center">
        {columns.question >= 0 && (
          <FilterSelect
            testId="csv-question-filter"
            values={questions}
            value={question}
            placeholder={t("csv.all_questions", { n: questions.length })}
            onChange={(value) => setChosen({ question: value, user })}
          />
        )}
        {columns.user >= 0 && (
          <FilterSelect
            testId="csv-user-filter"
            values={users}
            value={user}
            placeholder={t("csv.all_users", { n: users.length })}
            onChange={(value) => setChosen({ question, user: value })}
          />
        )}
        <Button icon={<ReloadOutlined />} loading={reloading} onClick={onReload} data-testid="csv-reload">
          {t("common.refresh")}
        </Button>
        {run && filename && !onFilters && (
          <Button
            icon={<ExportOutlined />}
            href={csvPageUrl(run, filename, { question, user })}
            target="_blank"
            data-testid="csv-new-window"
          >
            {t("csv.new_window")}
          </Button>
        )}
        <Typography.Text type="secondary" data-testid="csv-row-count">
          {t("csv.rows", { shown: visible.length, total: body.length })}
        </Typography.Text>
      </Flex>
      {header.length === 0 ? (
        <Empty description={t("common.no_data")} />
      ) : (
        // The table is a fraction of a pixel taller than its box, which gave the modal a second scrollbar
        <div style={{ overflow: "hidden" }}>
          <Table
            data-testid="csv-table"
            size="small"
            bordered
            pagination={false}
            tableLayout="fixed"
            scroll={{
              x: widths.reduce((sum, width) => sum + width, 0),
              y: `max(60px, calc(${height} - ${TABLE_HEADER_HEIGHT + barHeight}px))`,
            }}
            rowKey="__row"
            locale={{ emptyText: <Empty description={t(body.length ? "csv.no_match" : "common.no_data")} /> }}
            dataSource={visible.map((row, index) => ({ __row: index, ...Object.fromEntries(row.map((cell, i) => [i, cell])) }))}
            columns={widths.map((width, i) => ({
              key: i,
              dataIndex: String(i),
              title: header[i] ?? "",
              width,
              align: leftColumns.includes(header[i] ?? "") ? ("left" as const) : ("center" as const),
              // Headers are always centered
              onHeaderCell: () => ({ style: { textAlign: "center" as const } }),
              ellipsis: { showTitle: true },
            }))}
          />
        </div>
      )}
    </div>
  );
}

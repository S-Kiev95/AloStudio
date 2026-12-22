"use client";

import { useState } from "react";

import { ExportButtons, usePercent } from "@/components/survey-stats/survey-stats-view";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { Select } from "@/components/ui/select";
import {
  type SurveyQuery,
  formCrosstabExportUrl,
  useFormCrosstab,
} from "@/lib/api/survey-stats";
import type { WhatsappFormQuestion } from "@/lib/api/whatsapp-forms";
import { useIntlTag, useT } from "@/lib/i18n/provider";

export type CrosstabPick = ReturnType<typeof useCrosstabPick>;

/** The two option questions crossed: the first two until one is picked.
 *  Picking the other side's question swaps them, so a question isn't
 *  crossed with itself. */
export function useCrosstabPick(questions: WhatsappFormQuestion[]) {
  const choices = questions.filter((q) => q.type === "choice" || q.type === "multi");
  const [picked, setPicked] = useState<{ row: string; column: string } | null>(null);
  const row = picked?.row ?? choices[0]?.key ?? "";
  const column = picked?.column ?? choices[1]?.key ?? "";
  return {
    choices,
    row,
    column,
    pickRow: (next: string) => setPicked({ row: next, column: next === column ? row : column }),
    pickColumn: (next: string) => setPicked({ row: next === row ? column : row, column: next }),
  };
}

/** Two of a form's option questions crossed (F20): how many picked each
 *  pair of options, each cell's share of its row, to export. */
export function FormCrosstab({
  accountId,
  formId,
  pick,
  query,
}: {
  accountId: string;
  formId: number;
  pick: CrosstabPick;
  query: SurveyQuery;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  const percent = usePercent();
  const { choices, row, column, pickRow, pickColumn } = pick;
  const cross = useFormCrosstab(accountId, formId, row, column, query);
  const n = (v: number) => v.toLocaleString(intlTag);

  // While another pair loads, the last one's table would be wrong: wait for it.
  const data =
    cross.data && cross.data.row.key === row && cross.data.column.key === column ? cross.data : undefined;
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>{t("surveyStats.crosstab")}</CardTitle>
            <p className="mt-1 text-xs text-fg-muted">
              {choices.length < 2 ? t("surveyStats.crosstabNeedTwo") : t("surveyStats.crosstabHint")}
            </p>
          </div>
          {choices.length >= 2 && data && data.total > 0 ? (
            <ExportButtons
              url={(format) => formCrosstabExportUrl(accountId, formId, row, column, query, format)}
            />
          ) : null}
        </div>
      </CardHeader>
      {choices.length >= 2 ? (
        <CardContent className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <Select
              size="sm"
              aria-label={t("surveyStats.crosstabRows")}
              value={row}
              onChange={(e) => pickRow(e.target.value)}
              className="w-auto"
            >
              {choices.map((q) => (
                <option key={q.key} value={q.key}>
                  {t("surveyStats.crosstabRows")}: {q.label || q.key}
                </option>
              ))}
            </Select>
            <Select
              size="sm"
              aria-label={t("surveyStats.crosstabColumns")}
              value={column}
              onChange={(e) => pickColumn(e.target.value)}
              className="w-auto"
            >
              {choices.map((q) => (
                <option key={q.key} value={q.key}>
                  {t("surveyStats.crosstabColumns")}: {q.label || q.key}
                </option>
              ))}
            </Select>
          </div>
          {cross.isError ? (
            <ErrorState
              bare
              className="items-start"
              message={t("surveyStats.loadFailed")}
            />
          ) : !data ? (
            <p role="status" className="text-sm text-fg-muted">
              {t("surveyStats.loading")}
            </p>
          ) : data.total === 0 ? (
            <p className="text-sm text-fg-muted">{t("surveyStats.crosstabEmpty")}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-fg-muted">
                  <tr>
                    <th className="px-3 py-2 font-medium">
                      {data.row.label || data.row.key} / {data.column.label || data.column.key}
                    </th>
                    {data.column.options.map((option) => (
                      <th key={option} className="px-3 py-2 text-right font-medium">
                        {option}
                      </th>
                    ))}
                    <th className="px-3 py-2 text-right font-medium">{t("surveyStats.crosstabTotal")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-glass">
                  {data.rows.map((r) => (
                    <tr key={r.option}>
                      <td className="px-3 py-2 text-fg">{r.option}</td>
                      {r.cells.map((cell, i) => (
                        <td key={i} className="px-3 py-2 text-right tabular-nums text-fg">
                          {n(cell.count)}
                          {cell.percent != null ? (
                            <span className="ml-1 text-xs text-fg-muted">({percent(cell.percent)})</span>
                          ) : null}
                        </td>
                      ))}
                      <td className="px-3 py-2 text-right tabular-nums font-medium text-fg">{n(r.total)}</td>
                    </tr>
                  ))}
                  <tr>
                    <td className="px-3 py-2 font-medium text-fg">{t("surveyStats.crosstabTotal")}</td>
                    {data.column_totals.map((c) => (
                      <td key={c.option} className="px-3 py-2 text-right tabular-nums font-medium text-fg">
                        {n(c.count)}
                        {c.percent != null ? (
                          <span className="ml-1 text-xs font-normal text-fg-muted">({percent(c.percent)})</span>
                        ) : null}
                      </td>
                    ))}
                    <td className="px-3 py-2 text-right tabular-nums font-medium text-fg">{n(data.total)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      ) : null}
    </Card>
  );
}

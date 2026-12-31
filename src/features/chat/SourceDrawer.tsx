// Presents the immutable business source and optional authorized original file.
import { lazy, Suspense, useState } from "react";
import type { JSX, ReactNode } from "react";
import { useSession } from "../auth/session";
import type { Source } from "../../shared/api/types";
import { formatDate, formatDecimal, formatMoney } from "../../shared/format";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { Button } from "../../shared/ui/Button";
import { Drawer } from "../../shared/ui/Drawer";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";

const FileViewer = lazy(() =>
  import("../review/FileViewer").then((module) => ({ default: module.FileViewer })),
);

export function SourceDrawer({
  source,
  onClose,
}: {
  source: Source;
  onClose: () => void;
}): JSX.Element {
  const { hasPermission } = useSession();
  const [showOriginal, setShowOriginal] = useState(false);
  const page = source.snapshot.page;
  const pageNumber =
    source.type === "document" && typeof page === "number" && Number.isSafeInteger(page) && page > 0
      ? page
      : undefined;
  const { passage, section } = source.snapshot;
  return (
    <Drawer title={ar.sources[source.type]} onClose={onClose}>
      {showOriginal && source.document_id ? (
        <>
          <Button variant="ghost" onClick={() => setShowOriginal(false)}>
            <Icon name="chevron" size={16} />
            {ar.chat.backSource}
          </Button>
          <Suspense fallback={<StateMessage kind="loading" />}>
            <FileViewer
              documentId={source.document_id}
              filename={source.ref}
              initialPage={pageNumber}
            />
          </Suspense>
        </>
      ) : (
        <>
          <div className="source-ref">
            <Icon name="file" size={19} />
            <bdi>{source.ref}</bdi>
          </div>
          {pageNumber && typeof passage === "string" ? (
            <figure className="contract-citation">
              <figcaption>
                {interpolate(ar.chat.contractPage, { page: pageNumber })}
                {typeof section === "string" && <span dir="auto">{section}</span>}
              </figcaption>
              <blockquote dir="auto">{passage}</blockquote>
            </figure>
          ) : (
            <Snapshot values={source.snapshot} />
          )}
          {source.document_id && hasPermission("view_documents") && (
            <Button variant="primary" onClick={() => setShowOriginal(true)}>
              <Icon name="eye" size={17} />
              {pageNumber
                ? interpolate(ar.chat.contractOpenPage, { page: pageNumber })
                : ar.chat.original}
            </Button>
          )}
          {!source.document_id && source.type === "purchase_order" && (
            <p className="muted">{ar.chat.noOriginal}</p>
          )}
        </>
      )}
    </Drawer>
  );
}

function Snapshot({ values }: { values: Record<string, unknown> }): JSX.Element {
  const currency = typeof values.currency === "string" ? values.currency : "EGP";
  const entries = Object.entries(values).filter(([key]) => !key.endsWith("_id"));
  return (
    <dl className="snapshot">
      {entries.map(([key, value]) => (
        <div key={key}>
          <dt>
            {Object.hasOwn(ar.snapshot, key) ? ar.snapshot[key as keyof typeof ar.snapshot] : key}
          </dt>
          <dd>{renderValue(key, value, currency)}</dd>
        </div>
      ))}
    </dl>
  );
}

function renderValue(key: string, value: unknown, currency: string): ReactNode {
  if (Array.isArray(value))
    return (
      <ul className="snapshot-list">
        {value.map((entry: unknown, index) => (
          <li key={index}>{renderValue(key, entry, currency)}</li>
        ))}
      </ul>
    );
  if (value && typeof value === "object")
    return <Snapshot values={Object.fromEntries(Object.entries(value))} />;
  if (typeof value === "number") return <bdi>{value}</bdi>;
  if (typeof value === "boolean") return value ? ar.common.yes : ar.common.no;
  if (typeof value !== "string") return ar.common.none;
  if (key === "date") return formatDate(value);
  if (
    [
      "total",
      "paid",
      "remaining",
      "unit_price",
      "line_total",
      "total_purchases",
      "total_remaining",
      "avg_unit_price",
    ].includes(key)
  )
    return <bdi>{formatMoney(value, currency)}</bdi>;
  return <bdi>{key === "quantity" ? formatDecimal(value) : value}</bdi>;
}

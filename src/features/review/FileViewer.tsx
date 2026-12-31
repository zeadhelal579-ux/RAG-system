// Displays protected JPEG, PNG, and paginated PDF originals using revocable object URLs.
import { lazy, Suspense, useEffect, useState } from "react";
import type { JSX } from "react";
import { fetchFileBlob } from "../../shared/api/files";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";

const PdfPreview = lazy(() =>
  import("./PdfPreview").then((module) => ({ default: module.PdfPreview })),
);
const zoomStep = 25;
type FileState =
  | { kind: "loading" }
  | { kind: "error"; error: unknown }
  | { kind: "ready"; url: string; mime: string };

export function FileViewer({
  documentId,
  filename,
  initialPage,
}: {
  documentId: string;
  filename: string;
  initialPage?: number;
}): JSX.Element {
  const [attempt, setAttempt] = useState(0);
  return (
    <OriginalFile
      key={documentId + "-" + attempt + "-" + (initialPage ?? 1)}
      documentId={documentId}
      filename={filename}
      initialPage={initialPage}
      onRetry={() => setAttempt(attempt + 1)}
    />
  );
}

function OriginalFile({
  documentId,
  filename,
  initialPage,
  onRetry,
}: {
  documentId: string;
  filename: string;
  initialPage?: number;
  onRetry: () => void;
}): JSX.Element {
  const [file, setFile] = useState<FileState>({ kind: "loading" });
  const [zoom, setZoom] = useState(100);
  const [imageError, setImageError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let objectUrl: string | undefined;
    void fetchFileBlob(documentId, controller.signal).then(
      (blob) => {
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setFile({ kind: "ready", url: objectUrl, mime: blob.type });
      },
      (error: unknown) => {
        if (!controller.signal.aborted) setFile({ kind: "error", error });
      },
    );
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentId]);

  if (file.kind === "loading")
    return <StateMessage kind="loading" title={ar.review.file.loading} />;
  if (file.kind === "error")
    return <StateMessage kind="error" error={file.error} retry={onRetry} />;
  if (imageError) return <StateMessage kind="error" title={ar.review.file.error} retry={onRetry} />;

  return (
    <section className="file-viewer" aria-label={ar.review.file.title}>
      <div className="file-toolbar" role="group" aria-label={ar.review.file.controls}>
        <Button
          className="icon-button"
          aria-label={ar.review.file.zoomIn}
          title={ar.review.file.zoomIn}
          disabled={zoom >= 300}
          onClick={() => setZoom(Math.min(300, zoom + zoomStep))}
        >
          <Icon name="plus" size={16} />
        </Button>
        <bdi>{zoom}%</bdi>
        <Button
          className="icon-button"
          aria-label={ar.review.file.zoomOut}
          title={ar.review.file.zoomOut}
          disabled={zoom <= 50}
          onClick={() => setZoom(Math.max(50, zoom - zoomStep))}
        >
          <Icon name="minus" size={16} />
        </Button>
        <Button
          aria-label={ar.review.file.fit}
          title={ar.review.file.fit}
          onClick={() => setZoom(100)}
        >
          <Icon name="maximize" size={16} />
        </Button>
      </div>
      {file.mime.startsWith("image/") ? (
        <div
          className="file-scroll"
          role="region"
          aria-label={ar.review.file.previewArea}
          // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- The image viewport must be keyboard-scrollable.
          tabIndex={0}
        >
          <img
            className="invoice-image"
            src={file.url}
            style={{ width: zoom + "%" }}
            onError={() => setImageError(true)}
            alt={interpolate(ar.review.file.alt, { name: filename })}
          />
        </div>
      ) : (
        <Suspense fallback={<StateMessage kind="loading" />}>
          <PdfPreview url={file.url} zoom={zoom} onRetry={onRetry} initialPage={initialPage} />
        </Suspense>
      )}
    </section>
  );
}

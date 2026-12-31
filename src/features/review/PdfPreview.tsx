// Renders one responsive PDF page at a time using the bundled PDF.js worker.
import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export function PdfPreview({
  url,
  zoom,
  onRetry,
  initialPage = 1,
}: {
  url: string;
  zoom: number;
  onRetry: () => void;
  initialPage?: number;
}): JSX.Element {
  const viewport = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(280);
  const [pages, setPages] = useState(0);
  const [page, setPage] = useState(initialPage);

  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const observer = new ResizeObserver(() =>
      setWidth(Math.max(140, Math.floor(element.clientWidth - 24))),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const error = <StateMessage kind="error" title={ar.review.file.error} retry={onRetry} />;
  return (
    <>
      <div
        className="file-scroll"
        ref={viewport}
        role="region"
        aria-label={ar.review.file.previewArea}
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- The PDF viewport must be keyboard-scrollable.
        tabIndex={0}
      >
        <Document
          file={url}
          loading={<StateMessage kind="loading" />}
          error={error}
          onLoadSuccess={({ numPages }) => {
            setPages(numPages);
            setPage((current) => Math.max(1, Math.min(current, numPages)));
          }}
        >
          <Page
            pageNumber={page}
            width={Math.floor((width * zoom) / 100)}
            devicePixelRatio={Math.min(window.devicePixelRatio || 1, 2)}
            renderTextLayer={false}
            renderAnnotationLayer={false}
            error={error}
          />
        </Document>
      </div>
      {pages > 0 && (
        <div className="pdf-pager">
          <Button
            className="icon-button"
            aria-label={ar.common.previous}
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
          >
            <Icon name="chevron" size={16} />
          </Button>
          <bdi aria-live="polite">{interpolate(ar.review.file.pages, { page, pages })}</bdi>
          <Button
            className="icon-button"
            aria-label={ar.common.next}
            disabled={page >= pages}
            onClick={() => setPage(page + 1)}
          >
            <Icon className="flip" name="chevron" size={16} />
          </Button>
        </div>
      )}
    </>
  );
}

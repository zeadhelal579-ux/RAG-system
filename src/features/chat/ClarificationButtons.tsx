// Renders server-provided clarification choices without constructing IDs in the browser.
import type { JSX } from "react";
import type { Clarification, Selection } from "../../shared/api/types";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";

type Props = {
  clarification: Clarification;
  canChoose: boolean;
  onSelect: (input: { message: string; selection: Selection }) => void;
};
export function ClarificationButtons({ clarification, canChoose, onSelect }: Props): JSX.Element {
  return (
    <div className="clarifications" role="group" aria-label={clarification.question}>
      {clarification.options.map((option) => (
        <Button
          key={option.id}
          disabled={!canChoose}
          title={option.hint ?? undefined}
          onClick={() =>
            onSelect({
              message: option.label,
              selection: { kind: clarification.kind, id: option.id },
            })
          }
        >
          <Icon name={clarification.kind === "supplier" ? "people" : "package"} size={17} />
          {option.label}
          {option.hint && <small>· {option.hint}</small>}
        </Button>
      ))}
    </div>
  );
}

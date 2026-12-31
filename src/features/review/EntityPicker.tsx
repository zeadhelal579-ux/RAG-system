// Provides accessible catalog search and free-text entry for suppliers or materials.
import { useEffect, useId, useState } from "react";
import type { JSX, KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import type { EntityOption, ReviewField } from "../../shared/api/types";
import { FLAG_SEVERITY } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { searchMaterials, searchSuppliers } from "./api";

type Props = {
  kind: "supplier" | "material";
  label: string;
  valueText: string;
  valueId: string | null;
  editable: boolean;
  candidates?: EntityOption[];
  field?: ReviewField;
  error?: string;
  onSelect: (option: EntityOption) => void;
  onTextChange: (text: string) => void;
};
export function EntityPicker({
  kind,
  label,
  valueText,
  valueId,
  editable,
  candidates,
  field,
  error,
  onSelect,
  onTextChange,
}: Props): JSX.Element {
  const id = useId();
  const [focused, setFocused] = useState(false);
  const [active, setActive] = useState(-1);
  const [search, setSearch] = useState("");
  const trimmed = valueText.trim();
  const isSearching = editable && focused && trimmed.length >= 2 && !valueId;
  useEffect(() => {
    if (!isSearching) return;
    const delay = window.setTimeout(() => setSearch(trimmed), 300);
    return () => window.clearTimeout(delay);
  }, [isSearching, trimmed]);

  const results = useQuery({
    queryKey: ["catalog", kind, search],
    queryFn: ({ signal }) =>
      (kind === "supplier" ? searchSuppliers : searchMaterials)(search, signal),
    staleTime: 30_000,
    enabled: isSearching && search === trimmed,
  });
  const expanded = isSearching && search === trimmed;
  const options = expanded ? (results.data ?? []) : [];
  const flags = field?.flags ?? [];
  const original = field?.original;
  const changed = original != null && original !== valueText;
  const blocking = Boolean(error) || flags.some((flag) => FLAG_SEVERITY[flag] === "blocking");

  function choose(option: EntityOption): void {
    setFocused(false);
    setActive(-1);
    onSelect(option);
  }

  function handleKey(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Escape") {
      setFocused(false);
      setActive(-1);
      return;
    }
    if (!options.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setActive(
        event.key === "ArrowDown"
          ? (active + 1) % options.length
          : active <= 0
            ? options.length - 1
            : active - 1,
      );
      return;
    }
    const selected = options[active];
    if (event.key === "Enter" && selected) {
      event.preventDefault();
      choose(selected);
    }
  }

  return (
    <div
      className={`review-field entity-picker ${blocking ? "review-field--blocking" : flags.length ? "review-field--warning" : ""}`}
    >
      <div className="field-label">
        <label htmlFor={id}>{label}</label>
        {valueText && (
          <small className={valueId ? "entity-tag entity-tag--linked" : "entity-tag"}>
            {valueId ? ar.review.existing : ar.review.newEntity}
          </small>
        )}
      </div>
      {!valueId && editable && candidates && candidates.length > 0 && (
        <div className="candidate-list" role="group" aria-label={ar.review.chooseSupplier}>
          {candidates.map((option) => (
            <Button
              key={option.id}
              className="button--small"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(option)}
            >
              {option.name}
            </Button>
          ))}
        </div>
      )}
      <div className="picker-anchor">
        <input
          id={id}
          type="text"
          role="combobox"
          autoComplete="off"
          aria-autocomplete="list"
          aria-expanded={expanded}
          aria-controls={expanded ? id + "-options" : undefined}
          aria-activedescendant={expanded && options[active] ? id + "-option-" + active : undefined}
          aria-invalid={blocking}
          aria-describedby={error || flags.length || changed ? id + "-feedback" : undefined}
          placeholder={kind === "supplier" ? ar.review.supplierSearch : ar.review.materialSearch}
          value={valueText}
          maxLength={80}
          readOnly={!editable}
          onChange={(event) => {
            setFocused(true);
            setActive(-1);
            onTextChange(event.currentTarget.value);
          }}
          onFocus={() => setFocused(true)}
          onBlur={() => {
            setFocused(false);
            setActive(-1);
          }}
          onKeyDown={handleKey}
        />
        <Icon className="picker-search" name="search" size={17} />
        {expanded && (
          <div className="picker-popover">
            <div id={id + "-options"} role="listbox" aria-label={ar.review.chooseOption}>
              {options.map((option, index) => (
                <button
                  id={id + "-option-" + index}
                  key={option.id}
                  role="option"
                  aria-selected={index === active}
                  onMouseDown={(event) => event.preventDefault()}
                  className="picker-option"
                  type="button"
                  tabIndex={-1}
                  onClick={() => choose(option)}
                >
                  {option.name}
                  {option.unit && <small>{option.unit}</small>}
                </button>
              ))}
            </div>
            {results.isPending && <p role="status">{ar.common.loading}</p>}
            {results.isError && <p role="status">{ar.review.lookupError}</p>}
            {results.isSuccess && options.length === 0 && (
              <p role="status">{ar.review.noResults}</p>
            )}
          </div>
        )}
      </div>
      {(error || flags.length > 0 || changed) && (
        <div id={id + "-feedback"} className="field-feedback">
          {error && (
            <small className="field-error">
              <Icon name="alert" size={14} />
              {error}
            </small>
          )}
          {flags.map((flag) => (
            <small className={`field-${FLAG_SEVERITY[flag]}`} key={flag}>
              <Icon name="alert" size={14} />
              {ar.flags[flag]}
            </small>
          ))}
          {changed && (
            <small className="original-value">
              {ar.review.original} <bdi>{original}</bdi>
              {editable && (
                <Button variant="ghost" onClick={() => onTextChange(original)}>
                  {ar.review.restore}
                </Button>
              )}
            </small>
          )}
        </div>
      )}
    </div>
  );
}

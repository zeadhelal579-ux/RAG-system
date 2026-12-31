// Shows common procurement questions as actionable shortcuts.
import type { JSX } from "react";
import { ar } from "../../shared/i18n/ar";
import { Icon } from "../../shared/ui/Icon";

export function SuggestedQuestions({
  onPick,
  canSearchContracts,
}: {
  onPick: (question: string) => void;
  canSearchContracts?: boolean;
}): JSX.Element {
  const suggestions = canSearchContracts
    ? [
        ...ar.chat.suggestions,
        {
          icon: "file",
          title: ar.chat.contractSuggestion,
          question: ar.chat.contractQuestion,
        } as const,
      ]
    : ar.chat.suggestions;
  return (
    <section className="suggestions">
      <h2>{ar.chat.suggestionTitle}</h2>
      <div
        className={
          canSearchContracts ? "suggestion-grid suggestion-grid--contracts" : "suggestion-grid"
        }
      >
        {suggestions.map((suggestion) => (
          <button
            type="button"
            key={suggestion.icon}
            className={`suggestion suggestion--${suggestion.icon}`}
            onClick={() => onPick(suggestion.question)}
          >
            <span className="suggestion-icon">
              <Icon name={suggestion.icon} size={20} />
            </span>
            <strong>{suggestion.title}</strong>
            <span>{suggestion.question}</span>
            <Icon className="suggestion-arrow" name="diagonal" size={15} />
          </button>
        ))}
      </div>
    </section>
  );
}

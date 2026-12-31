// Sends one question at a time while preserving multiline keyboard input.
import { useState } from "react";
import type { FormEvent, JSX, KeyboardEvent } from "react";
import { ar } from "../../shared/i18n/ar";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";

type Props = {
  isStreaming: boolean;
  canSearchContracts?: boolean;
  onSend: (text: string) => void;
  onStop: () => void;
};
export function ChatInput({ isStreaming, canSearchContracts, onSend, onStop }: Props): JSX.Element {
  const [value, setValue] = useState("");
  const maxLength = 2000;

  function submit(): void {
    const text = value.trim();
    if (!text || isStreaming) return;
    setValue("");
    onSend(text);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    submit();
  }

  function handleKey(event: KeyboardEvent<HTMLTextAreaElement>): void {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="composer">
      <form className="composer-inner" onSubmit={handleSubmit}>
        <textarea
          aria-label={ar.chat.input}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={handleKey}
          placeholder={canSearchContracts ? ar.chat.documentsPlaceholder : ar.chat.placeholder}
          maxLength={maxLength}
          rows={2}
        />
        <div className="composer-actions">
          <bdi className="char-count">
            {value.length} / {maxLength}
          </bdi>
          {isStreaming ? (
            <Button
              className="compose-send"
              aria-label={ar.chat.stop}
              title={ar.chat.stop}
              onClick={onStop}
            >
              <Icon name="stop" size={18} />
            </Button>
          ) : (
            <Button
              variant="primary"
              type="submit"
              className="compose-send"
              aria-label={ar.chat.send}
              title={ar.chat.send}
              disabled={!value.trim()}
            >
              <Icon name="send" size={19} />
            </Button>
          )}
        </div>
      </form>
      <p className="composer-note">
        <Icon name="shield" size={14} />
        {canSearchContracts ? ar.chat.documentsNotice : ar.chat.notice}
      </p>
    </div>
  );
}

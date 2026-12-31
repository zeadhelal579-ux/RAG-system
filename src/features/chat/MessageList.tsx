// Displays messages, clarification choices and source links as escaped React text.
import { useEffect, useRef } from "react";
import type { JSX } from "react";
import type { ChatPhase, Message, Selection, Source } from "../../shared/api/types";
import { ar } from "../../shared/i18n/ar";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { ClarificationButtons } from "./ClarificationButtons";

type Props = {
  messages: Message[];
  phase: ChatPhase | null;
  isStreaming: boolean;
  onSource: (source: Source) => void;
  onSelect: (input: { message: string; selection: Selection }) => void;
};
export function MessageList({
  messages,
  phase,
  isStreaming,
  onSource,
  onSelect,
}: Props): JSX.Element {
  const end = useRef<HTMLDivElement>(null);
  const last = messages.at(-1);
  const lastContent = last?.content;
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "nearest" });
  }, [lastContent]);

  return (
    <section className="messages" aria-label={ar.chat.conversation}>
      <ol>
        {messages.map((message) => {
          const isAssistant = message.role === "assistant";
          if (!message.content && !message.clarification) return null;
          return (
            <li
              key={message.id}
              className={isAssistant ? "message message--assistant" : "message message--user"}
            >
              {isAssistant && (
                <span className="message-mark">
                  <Icon name="sparkle" size={20} />
                </span>
              )}
              <article>
                <strong className="message-author">
                  {isAssistant ? ar.chat.answer : ar.chat.you}
                </strong>
                <p dir="auto">{message.content}</p>
                {message.clarification && (
                  <ClarificationButtons
                    clarification={message.clarification}
                    canChoose={message === last && !isStreaming}
                    onSelect={onSelect}
                  />
                )}
                {message.sources.length > 0 && (
                  <section className="message-sources" aria-label={ar.chat.source}>
                    {message.sources.map((source) => (
                      <Button key={source.type + source.id} onClick={() => onSource(source)}>
                        <Icon name="file" size={16} />
                        {ar.sources[source.type]} <bdi>{source.ref}</bdi>
                        <Icon name="diagonal" size={13} />
                      </Button>
                    ))}
                  </section>
                )}
              </article>
            </li>
          );
        })}
      </ol>
      {phase && (
        <p role="status" className="chat-progress">
          <span className="spinner" />
          {ar.chat.status[phase]}
        </p>
      )}
      {!phase && !isStreaming && last?.role === "assistant" && last.content && (
        <span className="sr-only" role="status">
          {last.content}
        </span>
      )}
      <div ref={end} />
    </section>
  );
}

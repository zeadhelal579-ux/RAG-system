// Composes the procurement assistant, history picker, and grounded answer flow.
import { useState } from "react";
import type { JSX } from "react";
import { useQuery } from "@tanstack/react-query";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { formatTimestamp } from "../../shared/format";
import type { Message, Source } from "../../shared/api/types";
import { Button } from "../../shared/ui/Button";
import { Drawer } from "../../shared/ui/Drawer";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";
import { useSession } from "../auth/session";
import { conversationKeys, getConversation, listConversations } from "./api";
import { ChatInput } from "./ChatInput";
import { MessageList } from "./MessageList";
import { SourceDrawer } from "./SourceDrawer";
import { SuggestedQuestions } from "./SuggestedQuestions";
import { useChatStream } from "./useChatStream";

type Target = { kind: "latest" } | { kind: "new"; key: string } | { kind: "existing"; id: string };
export function ChatPage(): JSX.Element {
  const { hasPermission } = useSession();
  const canSearchContracts = hasPermission("view_documents");
  const [target, setTarget] = useState<Target>({ kind: "latest" });
  const [history, setHistory] = useState(false);
  const [activeLatest, setActiveLatest] = useState<{ id?: string }>();
  const latest = useQuery({
    queryKey: conversationKeys.list(1),
    queryFn: ({ signal }) => listConversations(1, signal),
    enabled: target.kind === "latest",
    staleTime: 0,
  });
  const id =
    target.kind === "existing"
      ? target.id
      : target.kind === "latest"
        ? activeLatest
          ? activeLatest.id
          : latest.data?.items[0]?.id
        : undefined;
  const detail = useQuery({
    queryKey: conversationKeys.detail(id ?? ""),
    queryFn: ({ signal }) => getConversation(id ?? "", signal),
    enabled: Boolean(id),
    staleTime: 0,
  });
  const isLoading = (target.kind === "latest" && latest.isPending) || (id && detail.isPending);
  const failure = (target.kind === "latest" ? latest.error : null) ?? detail.error;
  const initialKey =
    target.kind === "new" ? target.key : target.kind === "latest" ? "latest" : target.id;

  function startNew(): void {
    setTarget({ kind: "new", key: crypto.randomUUID() });
    setHistory(false);
  }

  return (
    <div className="chat-page">
      <header className="page-heading chat-heading">
        <div>
          <h1>{ar.chat.title}</h1>
          <p>{canSearchContracts ? ar.chat.documentsDescription : ar.chat.description}</p>
        </div>
        <div className="heading-actions">
          <Button onClick={() => setHistory(true)}>
            <Icon name="history" size={17} />
            {ar.chat.history}
          </Button>
          <Button variant="primary" onClick={startNew}>
            <Icon name="plus" size={18} />
            {ar.chat.new}
          </Button>
        </div>
      </header>
      {isLoading && !activeLatest ? (
        <StateMessage kind="loading" title={ar.chat.loadingConversation} />
      ) : failure && !activeLatest ? (
        <StateMessage
          kind="error"
          error={failure}
          retry={() => {
            if (id) void detail.refetch();
            else void latest.refetch();
          }}
        />
      ) : (
        <ChatWorkspace
          key={initialKey}
          messages={detail.data?.messages ?? []}
          conversationId={id}
          canSearchContracts={canSearchContracts}
          onFirstSend={() => {
            if (target.kind === "latest" && !activeLatest) setActiveLatest({ id });
          }}
        />
      )}
      {history && (
        <HistoryDrawer
          onClose={() => setHistory(false)}
          onPick={(conversationId) => {
            setHistory(false);
            setActiveLatest(undefined);
            setTarget({ kind: "existing", id: conversationId });
          }}
        />
      )}
    </div>
  );
}

function ChatWorkspace({
  messages,
  conversationId,
  canSearchContracts,
  onFirstSend,
}: {
  messages: Message[];
  conversationId?: string;
  canSearchContracts: boolean;
  onFirstSend: () => void;
}): JSX.Element {
  const session = useSession();
  const chat = useChatStream(messages, conversationId);
  const [source, setSource] = useState<Source>();
  const firstName =
    session.status === "ready" ? (session.identity.user.display_name.split(" ")[0] ?? "") : "";

  function send(message: string): void {
    onFirstSend();
    void chat.send({ message });
  }

  return (
    <>
      <div className="chat-thread">
        {chat.messages.length === 0 ? (
          <div className="welcome">
            <section className="welcome-banner">
              <div className="welcome-copy">
                <span className="welcome-greeting">
                  <i />
                  {interpolate(ar.chat.welcome, { name: firstName })}
                </span>
                <h2>{ar.chat.hero}</h2>
                <p>{canSearchContracts ? ar.chat.documentsHero : ar.chat.heroCopy}</p>
              </div>
              <div className="welcome-art" aria-hidden="true">
                <i />
                <i />
                <i />
                <i />
                <div className="welcome-core">
                  <Icon name="sparkle" size={42} />
                </div>
                <span className="orbit-point orbit-point--one" />
                <span className="orbit-point orbit-point--two" />
              </div>
            </section>
            <SuggestedQuestions onPick={send} canSearchContracts={canSearchContracts} />
          </div>
        ) : (
          <MessageList
            messages={chat.messages}
            phase={chat.phase}
            isStreaming={chat.isStreaming}
            onSource={setSource}
            onSelect={(turn) => void chat.send(turn)}
          />
        )}
        {chat.failure && (
          <StateMessage kind="error" error={chat.failure.error}>
            <Button
              onClick={() => {
                if (chat.failure) void chat.send(chat.failure.turn);
              }}
            >
              {ar.chat.tryQuestion}
            </Button>
          </StateMessage>
        )}
        {chat.stopped && (
          <p className="chat-progress" role="status">
            {ar.chat.cancelled}
          </p>
        )}
      </div>
      <ChatInput
        isStreaming={chat.isStreaming}
        canSearchContracts={canSearchContracts}
        onSend={send}
        onStop={chat.stop}
      />
      {source && <SourceDrawer source={source} onClose={() => setSource(undefined)} />}
    </>
  );
}

function HistoryDrawer({
  onClose,
  onPick,
}: {
  onClose: () => void;
  onPick: (id: string) => void;
}): JSX.Element {
  const [page, setPage] = useState(1);
  const history = useQuery({
    queryKey: conversationKeys.list(page),
    queryFn: ({ signal }) => listConversations(page, signal),
  });
  return (
    <Drawer title={ar.chat.history} onClose={onClose}>
      {history.isPending ? (
        <StateMessage kind="loading" />
      ) : history.error ? (
        <StateMessage kind="error" error={history.error} retry={() => void history.refetch()} />
      ) : history.data.items.length ? (
        <ul className="history-list">
          {history.data.items.map((item) => (
            <li key={item.id}>
              <button type="button" onClick={() => onPick(item.id)}>
                <Icon name="chat" size={18} />
                <span>
                  <strong>{item.title || ar.chat.untitled}</strong>
                  <small>{formatTimestamp(item.updated_at)}</small>
                </span>
                <Icon name="arrow" size={16} />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <StateMessage kind="empty" title={ar.chat.noHistory} />
      )}
      {history.data && history.data.total > history.data.page_size && (
        <div className="pagination">
          <Button disabled={page <= 1} onClick={() => setPage(page - 1)}>
            {ar.common.previous}
          </Button>
          <Button
            disabled={page * history.data.page_size >= history.data.total}
            onClick={() => setPage(page + 1)}
          >
            {ar.common.next}
          </Button>
        </div>
      )}
    </Drawer>
  );
}

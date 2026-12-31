// Owns the active chat turn, cancellation, and incremental answer state.
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { streamChat } from "../../shared/api/sse";
import type { ChatEvent } from "../../shared/api/sse";
import type { ChatPhase, Message, Selection } from "../../shared/api/types";
import { conversationKeys } from "./api";

type Turn = { message: string; selection?: Selection };
type ChatState = {
  messages: Message[];
  phase: ChatPhase | null;
  failure: { error: unknown; turn: Turn } | null;
  stopped: boolean;
  isStreaming: boolean;
};

type Controller = ChatState & {
  send: (turn: Turn) => Promise<void>;
  stop: () => void;
};

export function useChatStream(initial: Message[], initialId?: string): Controller {
  const queries = useQueryClient();
  const conversation = useRef(initialId);
  const active = useRef<AbortController | null>(null);
  const [state, setState] = useState<ChatState>({
    messages: initial,
    phase: null,
    failure: null,
    stopped: false,
    isStreaming: false,
  });

  useEffect(
    () => () => {
      const controller = active.current;
      active.current = null;
      controller?.abort();
    },
    [],
  );

  async function send(turn: Turn): Promise<void> {
    const message = turn.message.trim();
    if (!message || message.length > 2000 || active.current) return;
    const controller = new AbortController();
    active.current = controller;
    const user = localMessage("user", message);
    const assistant = localMessage("assistant", "");
    setState((current) => ({
      messages: [
        ...current.messages.filter((entry) => entry.content || entry.clarification),
        user,
        assistant,
      ],
      phase: "understanding",
      failure: null,
      stopped: false,
      isStreaming: true,
    }));

    function onEvent(event: ChatEvent): void {
      if (controller.signal.aborted) return;
      if (event.type === "start") conversation.current = event.data.conversation_id;
      setState((current) =>
        applyEvent(current, { event, userId: user.id, assistantId: assistant.id }),
      );
    }

    try {
      await streamChat(
        { ...turn, message, conversation_id: conversation.current },
        controller.signal,
        onEvent,
      );
    } catch (error) {
      if (active.current !== controller) return;
      setState((current) => ({
        ...current,
        stopped: controller.signal.aborted,
        failure: controller.signal.aborted ? null : { error, turn },
      }));
    } finally {
      if (active.current === controller) {
        active.current = null;
        setState((current) => ({ ...current, phase: null, isStreaming: false }));
        void queries.invalidateQueries({ queryKey: conversationKeys.all });
        if (conversation.current)
          void queries.invalidateQueries({
            queryKey: conversationKeys.detail(conversation.current),
          });
      }
    }
  }

  return { ...state, send, stop: () => active.current?.abort() };
}

function localMessage(role: Message["role"], content: string): Message {
  return {
    id: crypto.randomUUID(),
    role,
    content,
    clarification: null,
    sources: [],
    created_at: new Date().toISOString(),
  };
}

function applyEvent(
  state: ChatState,
  params: { event: ChatEvent; userId: string; assistantId: string },
): ChatState {
  const { event, userId, assistantId } = params;
  if (event.type === "status") return { ...state, phase: event.data.phase };
  return {
    ...state,
    phase: event.type === "start" ? state.phase : null,
    messages: state.messages.map((message) => {
      if (event.type === "start" && message.id === userId)
        return { ...message, id: event.data.message_id };
      if (message.id !== assistantId) return message;
      switch (event.type) {
        case "token":
          return { ...message, content: message.content + event.data.text };
        case "sources":
          return { ...message, sources: event.data.sources };
        case "clarification":
          return { ...message, clarification: event.data, content: event.data.question };
        case "done":
          return { ...message, id: event.data.message_id };
        default:
          return message;
      }
    }),
  };
}

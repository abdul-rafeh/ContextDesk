"use client";

import Link from "next/link";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Bot, FileText, RotateCcw, Send, ShieldCheck, UserRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  ApiError,
  retryConversationMessage,
  sendConversationMessage,
  type ConversationMessageRead,
  type ConversationRead,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/client";

interface ConversationChatProps {
  organizationId: string;
  organizationName: string;
  conversation: ConversationRead;
  initialMessages: ConversationMessageRead[];
}

export function ConversationChat({
  organizationId,
  organizationName,
  conversation,
  initialMessages,
}: ConversationChatProps) {
  const router = useRouter();
  const [messages, setMessages] = useState(initialMessages);
  const [content, setContent] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function getAccessToken(): Promise<string> {
    const supabase = createClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      throw new Error("Session expired. Sign in again.");
    }
    return session.access_token;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const trimmed = content.trim();
    if (!trimmed) {
      setError("Enter a message.");
      return;
    }
    const clientMessageId = crypto.randomUUID();
    setIsSending(true);
    try {
      const accessToken = await getAccessToken();
      const response = await sendConversationMessage(
        organizationId,
        conversation.id,
        accessToken,
        {
          content: trimmed,
          client_message_id: clientMessageId,
        },
      );
      setMessages((current) => [...current, response.user_message, response.assistant_message]);
      setContent("");
      router.refresh();
    } catch (caught) {
      setError(errorMessage(caught, "Message failed."));
    } finally {
      setIsSending(false);
    }
  }

  async function handleRetry(messageId: string) {
    setError(null);
    setIsSending(true);
    try {
      const accessToken = await getAccessToken();
      const response = await retryConversationMessage(
        organizationId,
        conversation.id,
        messageId,
        accessToken,
      );
      setMessages((current) =>
        current.map((message) =>
          message.id === response.assistant_message.id ? response.assistant_message : message,
        ),
      );
      router.refresh();
    } catch (caught) {
      setError(errorMessage(caught, "Retry failed."));
    } finally {
      setIsSending(false);
    }
  }

  return (
    <div className="grid min-h-[calc(100vh-9rem)] gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <section className="surface-panel flex min-h-[640px] flex-col rounded-md border">
        <div className="border-b px-5 py-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase text-primary">{organizationName}</p>
              <h1 className="mt-1 text-2xl font-bold">{conversation.title}</h1>
            </div>
            <span className="rounded-sm bg-emerald-50 px-2 py-1 text-xs font-bold capitalize text-emerald-700 ring-1 ring-emerald-200">
              {conversation.status}
            </span>
          </div>
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.length ? (
            messages.map((message) => (
              <MessageBubble
                key={message.id}
                organizationId={organizationId}
                message={message}
                onRetry={handleRetry}
                retryDisabled={isSending}
              />
            ))
          ) : (
            <div className="flex h-full items-center justify-center text-center">
              <div>
                <h2 className="font-bold">Start the conversation</h2>
                <p className="mt-2 max-w-sm text-sm leading-6 text-muted-foreground">
                  Ask a question. ContextDesk will persist the exchange and cite current document
                  evidence when available.
                </p>
              </div>
            </div>
          )}
        </div>
        <form onSubmit={handleSubmit} className="border-t p-4">
          {conversation.status === "archived" ? (
            <p className="rounded-md border bg-muted p-3 text-sm text-muted-foreground">
              This conversation is archived and no longer accepts new messages.
            </p>
          ) : (
            <div className="flex gap-3">
              <textarea
                value={content}
                onChange={(event) => setContent(event.target.value)}
                rows={3}
                maxLength={4000}
                className="min-h-20 flex-1 rounded-md border bg-background px-3 py-2 text-sm leading-6 outline-none focus:ring-2 focus:ring-ring"
                placeholder="Ask a grounded follow-up..."
              />
              <Button type="submit" disabled={isSending} className="self-end">
                <Send className="h-4 w-4" />
                Send
              </Button>
            </div>
          )}
          {error ? <p className="mt-3 text-sm font-medium text-destructive">{error}</p> : null}
        </form>
      </section>

      <aside className="space-y-4">
        <div className="surface-panel rounded-md border p-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-primary" />
            <h2 className="font-bold">Conversation policy</h2>
          </div>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">
            History helps interpret follow-ups, but every factual answer still requires current
            retrieved sources and validated citations.
          </p>
        </div>
        <Button asChild variant="outline" className="w-full">
          <Link href={`/dashboard/organizations/${organizationId}/conversations` as Route}>
            Back to conversations
          </Link>
        </Button>
      </aside>
    </div>
  );
}

function MessageBubble({
  organizationId,
  message,
  onRetry,
  retryDisabled,
}: {
  organizationId: string;
  message: ConversationMessageRead;
  onRetry: (messageId: string) => void;
  retryDisabled: boolean;
}) {
  const isUser = message.role === "user";
  return (
    <article className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser ? (
        <span className="mr-3 mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-foreground text-background">
          <Bot className="h-5 w-5" />
        </span>
      ) : null}
      <div
        className={`max-w-3xl rounded-md border p-4 text-sm leading-6 ${
          isUser ? "bg-primary text-primary-foreground shadow-sm" : "bg-background shadow-sm"
        }`}
      >
        <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase opacity-80">
          <span>{isUser ? "You" : "Assistant"}</span>
          <span>{message.status}</span>
        </div>
        <p className="whitespace-pre-wrap">{message.content || "Response pending..."}</p>
        {message.status === "failed" ? (
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="mt-3"
            disabled={retryDisabled}
            onClick={() => onRetry(message.id)}
          >
            <RotateCcw className="h-4 w-4" />
            Retry
          </Button>
        ) : null}
        {message.citations.length > 0 ? (
          <div className="mt-4 space-y-2">
            {message.citations.map((citation) => (
              <div key={citation.id} className="rounded-md border bg-card p-3 text-foreground">
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                  <span className="font-bold text-primary">[{citation.source_number}]</span>
                  <span>{citation.document_name_snapshot}</span>
                  <span>Similarity: {citation.similarity.toFixed(3)}</span>
                </div>
                <p className="mt-2 whitespace-pre-wrap text-xs leading-5">
                  {citation.content_preview}
                </p>
                <Button asChild variant="outline" size="sm" className="mt-2">
                  <Link
                    href={
                      `/dashboard/organizations/${organizationId}/documents/${citation.document_id}` as Route
                    }
                  >
                    <FileText className="h-4 w-4" />
                    Open document
                  </Link>
                </Button>
              </div>
            ))}
          </div>
        ) : null}
      </div>
      {isUser ? (
        <span className="ml-3 mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
          <UserRound className="h-5 w-5" />
        </span>
      ) : null}
    </article>
  );
}

function errorMessage(caught: unknown, fallback: string): string {
  if (caught instanceof ApiError) {
    return `${fallback} Status ${caught.status}.`;
  }
  if (caught instanceof Error) {
    return caught.message;
  }
  return fallback;
}

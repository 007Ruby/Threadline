import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { projectPath, useChatThread, useChatThreads, useEvents, useProjectMutation, useSkills } from "../api/queries";
import type { AskResponse, ChatMessage } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { Failed } from "../app/Status";
import { sendJson } from "../lib/api";
import { DraftNotice } from "./chat/DraftNotice";
import { MessageText } from "./chat/MessageText";
import { PrivateSources } from "./chat/PrivateSources";
import { ReportForm } from "./reports/ReportForm";
import { LoadingButton } from "../app/LoadingButton";

const STARTERS = [
  "What notice period applies to a contractor's claim?",
  "Summarise where each open event stands",
  "Which inbox emails still need an event?",
  "How do I turn on email forwarding?",
];

// The last open chat is remembered per project, so leaving the page and coming back reopens it.
const storageKey = (projectId: string) => `chat-thread-${projectId}`;

function readStored(projectId: string) {
  try {
    return localStorage.getItem(storageKey(projectId));
  } catch {
    return null;  // Blocked storage only means the chat isn't remembered.
  }
}

function writeStored(projectId: string, threadId: string | null) {
  try {
    if (threadId) localStorage.setItem(storageKey(projectId), threadId);
    else localStorage.removeItem(storageKey(projectId));
  } catch {
    // The chat just won't be remembered.
  }
}

/** The open chat lives in the page address (?thread=), so it survives navigation and can be bookmarked. */
function useOpenThread(projectId: string) {
  const [params, setParams] = useSearchParams();
  const fromUrl = params.get("thread");
  const threadId = fromUrl ?? readStored(projectId);
  const setThreadId = (id: string | null) => {
    writeStored(projectId, id);
    setParams(id ? { thread: id } : {}, { replace: !fromUrl });
  };
  return [threadId, setThreadId] as const;
}

/** Helpful marks an answer. Not helpful opens a report, so the reason can reach the team if wanted. */
function AnswerFeedback({ message }: { message: ChatMessage }) {
  const project = useProject();
  const [reporting, setReporting] = useState(false);
  const rate = useProjectMutation(project.id, (rating: number | null) =>
    sendJson(projectPath(project.id, `chats/messages/${message.id}/rating/`), "POST", { rating }),
  );
  if (message.rating === -1) return <p className="quiet small">Reported as not helpful.</p>;
  return (
    <div className="stack">
      <div className="feedback-row small">
        <button type="button" className="linklike" aria-pressed={message.rating === 1} onClick={() => rate.mutate(message.rating === 1 ? null : 1)}>
          👍 Helpful
        </button>
        <button type="button" className="linklike" aria-expanded={reporting} onClick={() => setReporting(!reporting)}>👎 Not helpful</button>
      </div>
      {reporting && <ReportForm kind="chat_answer" targetId={message.id} prompt="What was wrong with this answer?" />}
    </div>
  );
}

function Message({ message, events }: { message: ChatMessage; events: ReturnType<typeof useEvents>["data"] }) {
  if (message.role === "user") {
    return <div className="msg msg-user"><p className="prewrap">{message.content}</p></div>;
  }
  return (
    <div className="msg msg-bot">
      <PrivateSources message={message} />
      <MessageText content={message.content} citations={message.citations} />
      {message.draft && <DraftNotice key={`${message.draft.item_id}-${message.draft.confirmed}`} draft={message.draft} events={events ?? []} />}
      <AnswerFeedback message={message} />
    </div>
  );
}

export function ChatbotPage() {
  const project = useProject();
  const threads = useChatThreads(project.id);
  const skills = useSkills(project.id).data ?? [];
  const events = useEvents(project.id).data ?? [];
  const [threadId, setThreadId] = useOpenThread(project.id);
  const thread = useChatThread(project.id, threadId);
  const [text, setText] = useState("");
  const [skillKey, setSkillKey] = useState("");
  const [attached, setAttached] = useState<string[]>([]);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const ask = useProjectMutation(project.id, (body: object) => sendJson<AskResponse>(projectPath(project.id, "chats/"), "POST", body));
  const end = useRef<HTMLDivElement>(null);

  const messages = threadId ? thread.data?.messages ?? [] : [];
  const skill = skills.find((candidate) => candidate.key === skillKey);
  const tooManyEvents = Boolean(skill) && attached.length > 1;
  const canSend = Boolean(text.trim()) && !tooManyEvents && !ask.isPending;

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, pendingQuestion]);

  // A remembered chat that no longer opens, such as a deleted one, falls back to a new chat.
  const missing = thread.isError;
  useEffect(() => {
    if (missing) setThreadId(null);
  }, [missing]);  // eslint-disable-line react-hooks/exhaustive-deps

  const send = () => {
    const question = text.trim();
    setPendingQuestion(question);
    setText("");
    ask.mutate(
      { message: question, thread_id: threadId, skill: skillKey || null, event_ids: attached },
      {
        onSuccess: (response) => setThreadId(response.thread_id),
        onError: () => setText(question),  // Keep the question, so nothing is lost on failure.
        onSettled: () => setPendingQuestion(null),
      },
    );
  };

  const openThread = (id: string | null) => {
    setThreadId(id);
    ask.reset();
  };

  return (
    <div className="chat-app">
      <h1 className="sr-only">Chatbot</h1>
      <aside className="chat-sidebar" aria-label="Chats">
        <button type="button" className="btn new-chat" onClick={() => openThread(null)}>+ New chat</button>
        <p className="chat-sidebar-label">Recent</p>
        <ul>
          {threads.data?.map((item) => (
            <li key={item.id}>
              <button type="button" className="thread" aria-current={item.id === threadId ? "true" : undefined} onClick={() => openThread(item.id)}>
                {item.title}
              </button>
            </li>
          ))}
        </ul>
        {threads.data?.length === 0 && <p className="quiet small">No chats yet.</p>}
      </aside>

      <section className="chat-main" aria-label="Conversation">
        <div className="chat-scroll" aria-live="polite">
          <div className="chat-column">
            {messages.length === 0 && !pendingQuestion ? (
              <div className="chat-empty">
                <h2>What can I help with?</h2>
                <p className="quiet">Ask about the contract, your events and inbox, or how Threadline works. Answers cite their sources.</p>
                <div className="starters">
                  {STARTERS.map((starter) => (
                    <button key={starter} type="button" className="starter" onClick={() => setText(starter)}>{starter}</button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((message) => <Message key={message.id} message={message} events={events} />)
            )}
            {pendingQuestion && (
              <>
                <div className="msg msg-user"><p className="prewrap">{pendingQuestion}</p></div>
                <div className="msg msg-bot"><p className="quiet">Reading the contract and records…</p></div>
              </>
            )}
            {ask.isError && <Failed error={ask.error} />}
            <div ref={end} />
          </div>
        </div>

        <form
          className="composer"
          onSubmit={(event) => {
            event.preventDefault();
            if (canSend) send();
          }}
        >
          <div className="composer-box">
            {attached.length > 0 && (
              <div className="card-tags">
                {attached.map((id) => {
                  const title = events.find((event) => event.id === id)?.title ?? "";
                  return (
                    <button key={id} type="button" className="tag tag-remove" aria-label={`Remove ${title}`} onClick={() => setAttached((current) => current.filter((value) => value !== id))}>
                      {title} ×
                    </button>
                  );
                })}
              </div>
            )}
            <textarea
              aria-label="Your question"
              placeholder="Ask anything about this project"
              rows={2}
              value={text}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => {
                // Enter sends, and Shift+Enter starts a new line, as in other chat apps.
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  if (canSend) send();
                }
              }}
            />
            <div className="composer-bar">
              <label className="mini-field">
                Skill
                <select aria-label="Skill (optional)" value={skillKey} onChange={(event) => setSkillKey(event.target.value)}>
                  <option value="">None</option>
                  {skills.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
                </select>
              </label>
              <label className="mini-field">
                Event
                <select
                  aria-label="Event (optional)"
                  value=""
                  onChange={(event) => {
                    const id = event.target.value;
                    if (id) setAttached((current) => (current.includes(id) ? current : [...current, id]));
                  }}
                >
                  <option value="">Attach…</option>
                  {events.map((event) => <option key={event.id} value={event.id}>{event.title}</option>)}
                </select>
              </label>
              <LoadingButton type="submit" className="send" aria-label="Send" pending={ask.isPending} disabled={!canSend}>↑</LoadingButton>
            </div>
          </div>
          <p className="composer-hint">
            Skill and event are optional. They make the answer more precise. Without them, the chatbot finds related events itself.
            {skill && ` ${skill.label}: ${skill.description}`}
            {tooManyEvents && " Attach one event for a skill, or none."}
          </p>
        </form>
      </section>
    </div>
  );
}

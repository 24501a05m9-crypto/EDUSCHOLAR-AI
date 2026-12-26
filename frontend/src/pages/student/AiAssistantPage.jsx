import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { isAiMockMode, sendAiChatMessage } from '../../api/aiApi';
import Alert from '../../components/common/Alert';
import { formatDate, getApiErrorMessage, isSafeHttpUrl } from '../../utils/format';

const MAX_MESSAGE_LENGTH = 2000;

const SUGGESTED_QUESTIONS = [
  'Which scholarships match my student profile?',
  'Explain scholarship eligibility requirements in simple terms.',
  'What is the application procedure on EduScholar AI?',
  'What documents are typically required for scholarships?',
];

export default function AiAssistantPage() {
  const mockMode = isAiMockMode();
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [lastFailedText, setLastFailedText] = useState('');
  const inFlightRef = useRef(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  async function submitQuestion(text) {
    const trimmed = String(text || '').trim();
    if (!trimmed || loading || inFlightRef.current) return;

    if (trimmed.length > MAX_MESSAGE_LENGTH) {
      setError(`Questions must be ${MAX_MESSAGE_LENGTH} characters or fewer.`);
      return;
    }

    inFlightRef.current = true;
    const msgId = `u-${Date.now()}`;
    const userMsg = {
      id: msgId,
      role: 'user',
      content: trimmed,
      failed: false,
    };

    // Build ephemeral session-only context from valid completed turns (no persistent memory)
    const context = messages
      .filter((m) => !m.failed && (m.role === 'user' ? m.content : m.answer))
      .slice(-6)
      .map((m) => ({
        role: m.role,
        content: m.role === 'user' ? m.content : m.answer,
      }));

    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setError('');
    setLastFailedText('');
    setLoading(true);

    try {
      const resp = await sendAiChatMessage({ message: trimmed, context });
      const assistantMsg = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        answer: resp?.answer || 'No response text was returned by the assistant.',
        sources: Array.isArray(resp?.sources) ? resp.sources : [],
        supporting_excerpts: Array.isArray(resp?.supporting_excerpts)
          ? resp.supporting_excerpts
          : [],
        related_scholarships: Array.isArray(resp?.related_scholarships)
          ? resp.related_scholarships
          : [],
        last_verified: resp?.last_verified || null,
        follow_up_suggestions: Array.isArray(resp?.follow_up_suggestions)
          ? resp.follow_up_suggestions
          : [],
        is_mock: Boolean(resp?.is_mock),
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) => (m.id === msgId ? { ...m, failed: true } : m)),
      );
      setError(getApiErrorMessage(err, 'Unable to reach the AI assistant. Please try again.'));
      setLastFailedText(trimmed);
    } finally {
      inFlightRef.current = false;
      setLoading(false);
    }
  }

  function handleRetry() {
    if (!lastFailedText || loading || inFlightRef.current) return;
    const text = lastFailedText;
    setMessages((prev) => {
      if (
        prev.length > 0 &&
        prev[prev.length - 1].role === 'user' &&
        prev[prev.length - 1].content === text
      ) {
        return prev.slice(0, -1);
      }
      return prev;
    });
    submitQuestion(text);
  }

  function handleClear() {
    if (inFlightRef.current) return;
    setMessages([]);
    setInput('');
    setError('');
    setLastFailedText('');
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submitQuestion(input);
    }
  }

  return (
    <div>
      {mockMode && (
        <Alert
          variant="warning"
          message="Development Preview Mode: Showing mock responses (VITE_AI_USE_MOCK=true)."
        />
      )}

      <section className="card ai-chat-shell" aria-label="EduScholar AI Assistant">
        <header className="ai-chat-header">
          <div>
            <h1>EduScholar AI Assistant</h1>
            <span className="form-hint">
              {mockMode
                ? 'Development mock mode enabled. No chat history is saved.'
                : 'Grounded in verified EduScholar AI records. Conversations are not saved.'}
            </span>
          </div>
          {messages.length > 0 && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleClear}
              disabled={loading}
            >
              Clear Conversation
            </button>
          )}
        </header>

        <div className="ai-chat-messages" role="log" aria-live="polite">
          {messages.length === 0 ? (
            <div className="ai-welcome">
              <h2>How can I help with scholarships today?</h2>
              <p>
                Ask about eligibility requirements, application steps, required
                documents, or finding scholarships in our verified database.
              </p>
              <div className="ai-suggestions" role="group" aria-label="Suggested questions">
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    className="btn btn-secondary btn-sm ai-suggestion-btn"
                    onClick={() => submitQuestion(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) =>
              msg.role === 'user' ? (
                <article key={msg.id} className="ai-msg ai-msg-user">
                  <span className="ai-msg-role">You</span>
                  <p>{msg.content}</p>
                </article>
              ) : (
                <article key={msg.id} className="ai-msg ai-msg-assistant">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                    <span className="ai-msg-role">EduScholar AI</span>
                    {msg.is_mock && <span className="badge badge-warning">Preview / Mock</span>}
                  </div>
                  <p className="ai-msg-text">{msg.answer}</p>

                  {msg.last_verified && (
                    <span className="form-hint">
                      Last verified: {formatDate(msg.last_verified)}
                    </span>
                  )}

                  {msg.related_scholarships.length > 0 && (
                    <div className="ai-refs-box">
                      <span className="ai-refs-title">Related Scholarships</span>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                        {msg.related_scholarships.map((sch) =>
                          sch.id ? (
                            <Link
                              key={sch.id}
                              to={`/scholarships/${sch.id}`}
                              className="btn btn-secondary btn-sm"
                            >
                              {sch.title}
                            </Link>
                          ) : (
                            <span key={sch.title} className="badge badge-neutral">
                              {sch.title}
                            </span>
                          ),
                        )}
                      </div>
                    </div>
                  )}

                  {msg.sources.length > 0 && (
                    <div className="ai-refs-box">
                      <span className="ai-refs-title">Official Sources</span>
                      <ul style={{ margin: 0, paddingLeft: '1.2rem' }}>
                        {msg.sources.map((src, idx) => (
                          <li key={`${src.url || src.title}-${idx}`}>
                            {isSafeHttpUrl(src.url) ? (
                              <a href={src.url} target="_blank" rel="noopener noreferrer">
                                {src.title || src.url}
                              </a>
                            ) : (
                              <span>{src.title}</span>
                            )}
                            {src.last_verified && (
                              <span className="form-hint">
                                {' '}
                                (verified {formatDate(src.last_verified)})
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {msg.supporting_excerpts.length > 0 && (
                    <div className="ai-refs-box">
                      <span className="ai-refs-title">Supporting Excerpts</span>
                      {msg.supporting_excerpts.map((ex, idx) => (
                        <blockquote key={idx} className="ai-excerpt">
                          {ex.title && <strong>{ex.title}: </strong>}
                          {ex.excerpt}
                          {isSafeHttpUrl(ex.source_url) && (
                            <>
                              {' '}
                              <a href={ex.source_url} target="_blank" rel="noopener noreferrer">
                                Source
                              </a>
                            </>
                          )}
                          {ex.last_verified && (
                            <span className="form-hint">
                              {' '}
                              (verified {formatDate(ex.last_verified)})
                            </span>
                          )}
                        </blockquote>
                      ))}
                    </div>
                  )}

                  {msg.follow_up_suggestions.length > 0 && (
                    <div className="ai-followups-box">
                      <span className="ai-refs-title">Suggested Follow-ups</span>
                      <div className="ai-followups" role="group" aria-label="Suggested follow-up actions">
                        {msg.follow_up_suggestions.map((suggestion) => (
                          <button
                            key={suggestion}
                            type="button"
                            className="btn btn-secondary btn-sm ai-suggestion-btn"
                            disabled={loading}
                            onClick={() => submitQuestion(suggestion)}
                          >
                            {suggestion}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </article>
              ),
            )
          )}

          {loading && (
            <div className="ai-typing" role="status" aria-live="polite">
              <span className="ai-dot" />
              <span className="ai-dot" />
              <span className="ai-dot" />
              <span style={{ marginLeft: '0.35rem' }}>Assistant is responding...</span>
            </div>
          )}

          <div ref={endRef} />
        </div>

        {error && (
          <div style={{ padding: '0 1.25rem' }}>
            <Alert variant="error" message={error} onClose={() => setError('')} />
            {lastFailedText && (
              <div style={{ marginBottom: '0.75rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleRetry}
                  disabled={loading}
                >
                  Retry Last Question
                </button>
              </div>
            )}
          </div>
        )}

        <form
          className="ai-chat-composer"
          onSubmit={(e) => {
            e.preventDefault();
            submitQuestion(input);
          }}
        >
          <label htmlFor="ai-chat-input" className="sr-only">
            Ask a scholarship question
          </label>
          <textarea
            id="ai-chat-input"
            className="form-textarea"
            rows={1}
            maxLength={MAX_MESSAGE_LENGTH}
            placeholder="Ask about eligibility, documents, or application steps... (Enter to send, Shift+Enter for new line)"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={loading}
          />
          <button
            type="submit"
            className="btn btn-primary"
            disabled={loading || !input.trim()}
          >
            Send
          </button>
        </form>
      </section>
    </div>
  );
}

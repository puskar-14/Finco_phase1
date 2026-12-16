import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Bot,
  ChevronDown,
  ChevronUp,
  Database,
  KeyRound,
  Send,
  Settings2,
  Sparkles,
  Trash2,
  User as UserIcon,
} from 'lucide-react';
import { api } from '../api';
import { playBotBeep } from '../utils/sound';
import PasswordInput from './PasswordInput';

const SUGGESTED_PROMPTS = [
  'Where is most of my money going this month and how should I cut expenses?',
  'Can I safely afford a loan and still save money every month?',
  'Give me a breakdown of my top spending categories and merchants.',
  'How are my Savings Goals progressing and what cuts help finish faster?',
];

function renderInlineTokens(text) {
  // Parse **bold**, `code`, and *italic* safely without HTML injection
  const tokens = String(text || '').split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g);
  return tokens.map((part, pIdx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={pIdx} className="font-bold text-[#111827] dark:text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={pIdx}
          className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[11px] font-mono text-[#5367FF] dark:text-indigo-300"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={pIdx} className="italic text-slate-600 dark:text-slate-300">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={pIdx}>{part}</React.Fragment>;
  });
}

function FormattedMessage({ content }) {
  const lines = String(content || '').split('\n');
  return (
    <div className="space-y-1.5 text-xs leading-relaxed">
      {lines.map((rawLine, i) => {
        const line = rawLine.trim();
        if (!line) return <div key={i} className="h-1" />;
        if (/^---+$/.test(line)) {
          return (
            <hr
              key={i}
              className="my-2 border-t border-[#E5E9F0] dark:border-[#1E293B]"
            />
          );
        }
        const headingMatch = line.match(/^(#{1,4})\s+(.*)$/);
        if (headingMatch) {
          const level = headingMatch[1].length;
          return (
            <div
              key={i}
              className={`font-extrabold text-[#111827] dark:text-white pt-1.5 ${
                level <= 2 ? 'text-sm' : 'text-xs'
              }`}
            >
              {renderInlineTokens(headingMatch[2])}
            </div>
          );
        }
        const bulletMatch = line.match(/^(?:[-*]|\d+\.)\s+(.*)$/);
        if (bulletMatch) {
          const isNumbered = /^\d+\./.test(line);
          const prefix = isNumbered ? line.match(/^\d+\./)[0] : '•';
          return (
            <div key={i} className="flex items-start gap-2 pl-1.5">
              <span className="font-bold text-[#00B386] shrink-0">{prefix}</span>
              <span className="flex-1">{renderInlineTokens(bulletMatch[1])}</span>
            </div>
          );
        }
        return <div key={i}>{renderInlineTokens(line)}</div>;
      })}
    </div>
  );
}

const MODEL_DISPLAY_LABELS = {
  'gemini-3.5-flash-lite': 'Fast & Lightweight',
  'gemini-3.5-flash': 'Balanced Intelligence',
  'gemini-2.5-pro': 'Deep Reasoning',
};

function formatModelLabel(modelId) {
  return MODEL_DISPLAY_LABELS[modelId] || 'Standard AI Mode';
}

export default function AiChatbot({ currency = '$' }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');

  const [geminiConfigured, setGeminiConfigured] = useState(false);
  const [availableModels, setAvailableModels] = useState([
    'gemini-3.5-flash-lite',
    'gemini-3.5-flash',
    'gemini-2.5-pro',
  ]);
  const [selectedModel, setSelectedModel] = useState(() => {
    const saved = sessionStorage.getItem('finai_gemini_model');
    if (!saved || saved === 'gemini-2.5-flash' || saved === 'gemini-2.0-flash') {
      return 'gemini-3.5-flash-lite';
    }
    return saved;
  });
  const [apiKey, setApiKey] = useState(
    () => sessionStorage.getItem('finai_gemini_key') || ''
  );
  const [showSettings, setShowSettings] = useState(false);
  const [openSources, setOpenSources] = useState({});

  const bottomRef = useRef(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getChatHistory();
      setMessages(data.messages || []);
      setGeminiConfigured(Boolean(data.gemini_configured));
      if (Array.isArray(data.available_models) && data.available_models.length > 0) {
        setAvailableModels(data.available_models);
      }
      if (data.default_model && !sessionStorage.getItem('finai_gemini_model')) {
        setSelectedModel(data.default_model);
      }
    } catch (err) {
      setError(err.message || 'Failed to load Ask AI history');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  function handleSaveModel(modelVal) {
    setSelectedModel(modelVal);
    sessionStorage.setItem('finai_gemini_model', modelVal);
  }

  function handleSaveKey(val) {
    setApiKey(val);
    if (val.trim()) {
      sessionStorage.setItem('finai_gemini_key', val.trim());
    } else {
      sessionStorage.removeItem('finai_gemini_key');
    }
  }

  async function sendQuery(textToSend) {
    const trimmed = (textToSend || '').trim();
    if (!trimmed || sending) return;

    setSending(true);
    setError('');
    setInput('');

    const optimisticId = `temp-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: optimisticId, role: 'user', content: trimmed, retrieved_sources: [] },
    ]);

    try {
      const res = await api.askChatbot({
        message: trimmed,
        currency,
        model: selectedModel,
        api_key: apiKey.trim() || null,
      });
      setGeminiConfigured(Boolean(res.gemini_configured));
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticId),
        res.user_message,
        res.assistant_message,
      ]);
      if (res.assistant_message?.id) {
        setOpenSources((prev) => ({ ...prev, [res.assistant_message.id]: false }));
      }
      playBotBeep();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticId));
      setError(err.message || 'Chatbot request failed');
    } finally {
      setSending(false);
    }
  }

  async function handleClear() {
    setError('');
    try {
      await api.clearChatHistory();
      setMessages([]);
    } catch (err) {
      setError(err.message || 'Could not clear history');
    }
  }

  const hasAnyKey = geminiConfigured || Boolean(apiKey.trim());

  return (
    <div className="fin-card overflow-hidden flex flex-col min-h-[600px] max-h-[82vh]">
      {/* Header */}
      <div className="px-5 py-4 border-b border-[#E5E9F0] dark:border-[#1E293B] flex flex-wrap items-center justify-between gap-3 bg-white dark:bg-[#121823]">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-[#5367FF] to-[#00B386] flex items-center justify-center text-white shadow-sm">
            <Bot className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-sm font-extrabold text-[#111827] dark:text-white flex items-center gap-2">
              Ask AI
              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300">
                Personal Finance Coach
              </span>
            </h2>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              Answers questions using your live transactions, categories, goals, and loan insights
              ({formatModelLabel(selectedModel)}).
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`px-2.5 py-1 rounded-full text-[10px] font-bold ${
              hasAnyKey
                ? 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]'
                : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300'
            }`}
          >
            {hasAnyKey ? 'Enhanced AI Ready' : 'Standard Mode (Add API Key for Enhanced AI)'}
          </span>

          <button
            type="button"
            onClick={() => setShowSettings((s) => !s)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#F8FAFC] dark:bg-[#0E141F] border border-[#E5E9F0] dark:border-[#1E293B] hover:border-[#5367FF] transition"
          >
            <Settings2 className="w-3.5 h-3.5" />
            AI Settings
          </button>

          {messages.length > 0 && (
            <button
              type="button"
              onClick={handleClear}
              title="Clear chat history"
              className="p-1.5 rounded-lg text-slate-400 hover:text-[#EB5B3C] bg-[#F8FAFC] dark:bg-[#0E141F] border border-[#E5E9F0] dark:border-[#1E293B] transition"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Collapsible AI Settings */}
      {showSettings && (
        <div className="px-5 py-3.5 bg-[#F8FAFC] dark:bg-[#0E141F] border-b border-[#E5E9F0] dark:border-[#1E293B] grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 mb-1">
              AI Response Mode
            </label>
            <select
              value={selectedModel}
              onChange={(e) => handleSaveModel(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-semibold"
            >
              {availableModels.map((m) => (
                <option key={m} value={m}>
                  {formatModelLabel(m)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 mb-1 flex items-center gap-1">
              <KeyRound className="w-3 h-3" />
              LLM API Key (optional if configured on server)
            </label>
            <PasswordInput
              toggleLabel="API key"
              value={apiKey}
              onChange={(e) => handleSaveKey(e.target.value)}
              placeholder={
                geminiConfigured
                  ? 'Server AI key active (leave blank or override)'
                  : 'Paste your LLM API key (stored in this session)'
              }
              className="w-full pl-3 pr-9 py-2 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-xs"
            />
          </div>
        </div>
      )}

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-[#F7F9FC]/60 dark:bg-[#0B0F17]/60">
        {loading ? (
          <div className="text-xs text-slate-500">Loading conversation...</div>
        ) : messages.length === 0 ? (
          <div className="max-w-2xl mx-auto py-8 text-center space-y-5">
            <div className="w-12 h-12 mx-auto rounded-2xl bg-gradient-to-tr from-[#5367FF] to-[#00B386] flex items-center justify-center text-white shadow">
              <Sparkles className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-base font-extrabold text-[#111827] dark:text-white">
                Ask Anything About Your Finances
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-lg mx-auto">
                Finco indexes your categories, top merchants, monthly cashflow, AI Score, Loan
                capacity, and Savings Goals to deliver clear, data-backed answers.
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendQuery(prompt)}
                  className="p-3 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] hover:border-[#00B386] text-xs font-medium text-[#111827] dark:text-slate-200 transition text-left"
                >
                  “{prompt}”
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.role === 'user';
            const sources = msg.retrieved_sources || [];
            const isOpen = Boolean(openSources[msg.id]);

            return (
              <div
                key={msg.id}
                className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
              >
                {!isUser && (
                  <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-[#5367FF] to-[#00B386] flex items-center justify-center text-white shrink-0 mt-0.5">
                    <Bot className="w-4 h-4" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] sm:max-w-[75%] rounded-2xl px-4 py-3 space-y-2 ${
                    isUser
                      ? 'bg-[#5367FF] text-white'
                      : 'bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-700 dark:text-slate-200'
                  }`}
                >
                  {isUser ? (
                    <div className="text-xs leading-relaxed whitespace-pre-wrap">{msg.content}</div>
                  ) : (
                    <FormattedMessage content={msg.content} />
                  )}

                  {!isUser && (
                    <div className="pt-2 border-t border-[#F1F5F9] dark:border-[#1E293B] flex flex-wrap items-center justify-between gap-2 text-[10px]">
                      <span className="font-bold text-slate-400">
                        {msg.mode === 'gemini_tfidf_rag'
                          ? 'Enhanced AI Coach'
                          : 'Instant Data Coach'}
                      </span>

                      {sources.length > 0 && (
                        <button
                          type="button"
                          onClick={() =>
                            setOpenSources((prev) => ({ ...prev, [msg.id]: !prev[msg.id] }))
                          }
                          className="inline-flex items-center gap-1 font-semibold text-[#5367FF] hover:underline"
                        >
                          <Database className="w-3 h-3" />
                          Data Sources ({sources.length})
                          {isOpen ? (
                            <ChevronUp className="w-3 h-3" />
                          ) : (
                            <ChevronDown className="w-3 h-3" />
                          )}
                        </button>
                      )}
                    </div>
                  )}

                  {!isUser && isOpen && sources.length > 0 && (
                    <div className="space-y-1.5 pt-1">
                      {sources.map((src) => (
                        <div
                          key={src.id}
                          className="p-2 rounded-lg bg-[#F8FAFC] dark:bg-[#0E141F] border border-[#E5E9F0] dark:border-[#1E293B] text-[10px]"
                        >
                          <div className="flex items-center justify-between gap-2 font-bold text-[#111827] dark:text-white">
                            <span>{src.title}</span>
                            <span className="text-[#00B386] tabular-nums">
                              Match {(Number(src.score || 0) * 100).toFixed(0)}%
                            </span>
                          </div>
                          <div className="text-slate-500 dark:text-slate-400 mt-0.5">
                            {src.snippet}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {isUser && (
                  <div className="w-8 h-8 rounded-full bg-slate-200 dark:bg-slate-800 flex items-center justify-center text-slate-600 dark:text-slate-300 shrink-0 mt-0.5">
                    <UserIcon className="w-4 h-4" />
                  </div>
                )}
              </div>
            );
          })
        )}

        {sending && (
          <div className="rounded-xl border border-[#00B386]/30 bg-gradient-to-r from-[#EEF0FF]/70 via-white to-[#E5F8F3]/70 dark:from-[#5367FF]/10 dark:via-[#121823] dark:to-[#00B386]/10 p-3.5 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-[#5367FF] to-[#00B386] flex items-center justify-center text-white animate-pulse shrink-0">
                <Bot className="w-4 h-4" />
              </div>
              <div className="space-y-0.5">
                <div className="text-xs font-bold text-[#111827] dark:text-white">
                  Analyzing your live financial corpus...
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400">
                  Matching TF-IDF categories, cashflow drivers &amp; goal milestones
                </div>
              </div>
            </div>
            <div className="flex items-end gap-0.5 h-4 shrink-0" aria-hidden="true">
              {[0.45, 0.9, 0.6, 1.0].map((h, i) => (
                <span
                  key={i}
                  className="w-1 rounded-full bg-[#00B386] fin-skyline-bar"
                  style={{ height: `${Math.round(h * 15)}px`, animationDelay: `${i * 0.16}s` }}
                />
              ))}
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Error & Input Bar */}
      {error && (
        <div className="px-5 py-2 bg-rose-50 dark:bg-rose-500/10 text-rose-700 dark:text-rose-300 text-xs font-medium border-t border-rose-200 dark:border-rose-500/30">
          {error}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendQuery(input);
        }}
        className="p-4 bg-white dark:bg-[#121823] border-t border-[#E5E9F0] dark:border-[#1E293B] flex items-center gap-2.5"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about a merchant, monthly spend, savings goals, or loan EMI..."
          className="flex-1 px-4 py-2.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-medium focus:outline-none focus:border-[#00B386]"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold inline-flex items-center gap-1.5 transition disabled:opacity-50"
        >
          <Send className="w-4 h-4" />
          Ask AI
        </button>
      </form>
    </div>
  );
}

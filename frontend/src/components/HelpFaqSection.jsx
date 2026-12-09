import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  HelpCircle,
  MessageSquarePlus,
  Search,
  Send,
  Sparkles,
} from 'lucide-react';
import { api } from '../api';

const FAQ_ITEMS = [
  {
    id: 'upload-formats',
    topic: 'Statements',
    question: 'Which bank or UPI statement file formats can I upload?',
    answer:
      'You can upload CSV, Excel (.xlsx / .xls), or JSON statements. Finco supports both single amount columns and Indian bank split Debit/Credit (Withdrawal/Deposit) columns, and automatically ignores summary/footer rows like Closing Balance.',
  },
  {
    id: 'duplicate-dates',
    topic: 'Statements',
    question: 'What happens if I upload overlapping months or duplicate transactions?',
    answer:
      'Finco automatically checks date overlaps and skips matching duplicate rows so your monthly averages never double-count. If a new file covers a distant time period, Finco lets you choose between Start Fresh (saving a snapshot first) or Merge.',
  },
  {
    id: 'auto-categorise',
    topic: 'Categorisation',
    question: 'How do Categorised vs. Uncategorised transactions and Vendor Rules work?',
    answer:
      'Finco automatically groups clear expenses into categories like Food, Travel, Bills, Rent, and Shopping. Unclear merchants go to Uncategorised—when you classify one once, Finco learns a Vendor Rule and applies it to matching past and future entries.',
  },
  {
    id: 'ai-score',
    topic: 'AI Score & Loans',
    question: 'How is my 0–100 AI Finance Score and Safe Loan Capacity calculated?',
    answer:
      'Your AI Finance Score evaluates Savings Rate, Essential vs. Discretionary balance (50/30/20), Transaction Clarity, Spending Consistency, and Debt Burden. Safe Loan Capacity estimates an affordable EMI capped at 40% of your net free monthly savings across 12–60 month tenures.',
  },
  {
    id: 'goals-vault',
    topic: 'Goals & Payments',
    question: 'What is the difference between Emergency Flexible and Locked Vault goals?',
    answer:
      'Emergency Flexible goals let you withdraw part or all of your saved funds anytime. Locked Vaults strictly block withdrawals and policy edits until 100% of your target amount is collected. UPI QR top-ups are credited once verified by an Admin.',
  },
  {
    id: 'ask-ai',
    topic: 'Ask AI',
    question: 'How does Ask AI answer questions about my finances?',
    answer:
      'Ask AI searches your live transactions, top merchants, monthly cashflow, AI Score, and Goals to give grounded answers right away. For even richer conversational insights, you can optionally add an LLM API key inside AI Settings.',
  },
  {
    id: 'recovery-backup',
    topic: 'Account & Security',
    question: 'How do I recover my password or restore data after an accidental reset?',
    answer:
      'During registration or inside Profile → Password Reset & Recovery, generate and save your Finco Recovery Key so you can reset your password anytime on the login page. Finco also saves pre-reset snapshots under Data Backup & Snapshots.',
  },
];

const INQUIRY_CATEGORIES = [
  'General',
  'Statements & Categorisation',
  'Goals & Payments',
  'AI Score & Loans',
  'Account & Security',
  'Bug / Other',
];

function statusStyle(status) {
  if (status === 'resolved') {
    return 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]';
  }
  if (status === 'in_progress') {
    return 'bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300';
  }
  return 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300';
}

export default function HelpFaqSection({ id, user = null }) {
  const [search, setSearch] = useState('');
  const [selectedTopic, setSelectedTopic] = useState('All');
  const [openFaqId, setOpenFaqId] = useState(FAQ_ITEMS[0].id);

  const [name, setName] = useState(user?.full_name || '');
  const [email, setEmail] = useState(user?.email || '');
  const [category, setCategory] = useState('General');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [submitSuccess, setSubmitSuccess] = useState('');

  const [myInquiries, setMyInquiries] = useState([]);
  const [loadingMine, setLoadingMine] = useState(false);

  useEffect(() => {
    if (user) {
      setName((prev) => prev || user.full_name || '');
      setEmail((prev) => prev || user.email || '');
    }
  }, [user]);

  const loadMyInquiries = useCallback(async () => {
    if (!user) return;
    setLoadingMine(true);
    try {
      const res = await api.getMySupportInquiries();
      setMyInquiries(res.items || []);
    } catch {
      // ignore fetch errors for history
    } finally {
      setLoadingMine(false);
    }
  }, [user]);

  useEffect(() => {
    loadMyInquiries();
  }, [loadMyInquiries]);

  const topics = useMemo(
    () => ['All', ...Array.from(new Set(FAQ_ITEMS.map((item) => item.topic)))],
    []
  );

  const filteredFaqs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return FAQ_ITEMS.filter((item) => {
      if (selectedTopic !== 'All' && item.topic !== selectedTopic) return false;
      if (!q) return true;
      return (
        item.question.toLowerCase().includes(q) ||
        item.answer.toLowerCase().includes(q) ||
        item.topic.toLowerCase().includes(q)
      );
    });
  }, [search, selectedTopic]);

  async function handleSubmitInquiry(e) {
    e.preventDefault();
    setSubmitError('');
    setSubmitSuccess('');
    setSubmitting(true);
    try {
      await api.submitSupportInquiry({
        name: name.trim(),
        email: email.trim(),
        category,
        subject: subject.trim(),
        message: message.trim(),
      });
      setSubject('');
      setMessage('');
      setSubmitSuccess(
        'Your inquiry has been sent to the Admin team. You will receive updates once reviewed.'
      );
      if (user) {
        await loadMyInquiries();
      }
    } catch (err) {
      setSubmitError(err.message || 'Could not submit inquiry. Please try again.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section id={id} className="space-y-6 scroll-mt-20">
      {/* Header Banner */}
      <div className="fin-card p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#00B386]">
            <HelpCircle className="w-3.5 h-3.5" />
            Help &amp; Frequently Asked Questions
          </div>
          <h2 className="text-xl sm:text-2xl font-extrabold text-[#111827] dark:text-white tracking-tight mt-1">
            Answers, guides &amp; direct Admin support
          </h2>
          <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            Browse quick answers below or send an inquiry directly to the Finco Admin team.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search help topics..."
            className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white focus:outline-none focus:border-[#00B386]"
          />
        </div>
      </div>

      {/* Main 2-Column Grid: FAQs + Inquiry Form */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Searchable FAQ Accordion */}
        <div className="lg:col-span-7 fin-card p-5 space-y-4">
          <div className="flex flex-wrap items-center gap-1.5">
            {topics.map((topic) => (
              <button
                key={topic}
                type="button"
                onClick={() => setSelectedTopic(topic)}
                className={`px-3 py-1 rounded-full text-[11px] font-semibold transition ${
                  selectedTopic === topic
                    ? 'bg-[#00B386] text-white'
                    : 'bg-[#F8FAFC] dark:bg-[#0B0F17] text-slate-600 dark:text-slate-300 border border-[#E5E9F0] dark:border-[#1E293B] hover:border-[#00B386]'
                }`}
              >
                {topic}
              </button>
            ))}
          </div>

          <div className="space-y-2.5">
            {filteredFaqs.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400">
                No matching FAQ entries found. Send us an inquiry using the form and our team will help!
              </div>
            ) : (
              filteredFaqs.map((item) => {
                const isOpen = openFaqId === item.id;
                return (
                  <div
                    key={item.id}
                    className="rounded-xl border border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC]/70 dark:bg-[#0B0F17]/60 overflow-hidden"
                  >
                    <button
                      type="button"
                      onClick={() => setOpenFaqId(isOpen ? '' : item.id)}
                      className="w-full px-4 py-3 flex items-center justify-between gap-3 text-left"
                    >
                      <div className="space-y-0.5">
                        <span className="inline-block text-[10px] font-bold uppercase tracking-wider text-[#5367FF]">
                          {item.topic}
                        </span>
                        <div className="text-xs sm:text-sm font-bold text-[#111827] dark:text-white">
                          {item.question}
                        </div>
                      </div>
                      <ChevronDown
                        className={`w-4 h-4 text-slate-400 shrink-0 transition-transform ${
                          isOpen ? 'rotate-180 text-[#00B386]' : ''
                        }`}
                      />
                    </button>
                    {isOpen && (
                      <div className="px-4 pb-3.5 pt-1 text-xs text-slate-600 dark:text-slate-300 leading-relaxed border-t border-[#E5E9F0]/70 dark:border-[#1E293B]">
                        {item.answer}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right: Send Inquiry to Admin */}
        <div className="lg:col-span-5 fin-card p-5 space-y-4">
          <div>
            <h3 className="text-sm font-extrabold text-[#111827] dark:text-white flex items-center gap-2">
              <MessageSquarePlus className="w-4 h-4 text-[#5367FF]" />
              Send an Inquiry to Admin
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Need help with your account, statement upload, goal payment, or anything else? Write to us below.
            </p>
          </div>

          <form onSubmit={handleSubmitInquiry} className="space-y-3 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                  Your Name
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  maxLength={120}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Full name"
                  className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-[#111827] dark:text-white focus:outline-none focus:border-[#00B386]"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                  Email Address
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-[#111827] dark:text-white focus:outline-none focus:border-[#00B386]"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Topic
              </label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-[#111827] dark:text-white focus:outline-none focus:border-[#00B386]"
              >
                {INQUIRY_CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Subject
              </label>
              <input
                type="text"
                required
                minLength={2}
                maxLength={200}
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="Brief summary of your question"
                className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-[#111827] dark:text-white focus:outline-none focus:border-[#00B386]"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Message
              </label>
              <textarea
                required
                minLength={5}
                maxLength={4000}
                rows={4}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Describe what you need help with..."
                className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-[#111827] dark:text-white focus:outline-none focus:border-[#00B386] resize-y"
              />
            </div>

            {submitError && (
              <div className="p-2.5 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-[#EB5B3C] font-medium">
                {submitError}
              </div>
            )}

            {submitSuccess && (
              <div className="p-2.5 rounded-xl bg-[#E5F8F3] dark:bg-[#00B386]/15 border border-[#00B386]/30 text-[#009E76] dark:text-[#00D09C] font-medium flex items-start gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{submitSuccess}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-[#5367FF] hover:bg-indigo-600 text-white font-bold inline-flex items-center justify-center gap-1.5 transition shadow-sm disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              {submitting ? 'Sending Inquiry...' : 'Submit Inquiry'}
            </button>
          </form>
        </div>
      </div>

      {/* Logged-in User's Inquiry History & Admin Replies */}
      {user && (
        <div className="fin-card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#00B386]" />
                Your Submitted Inquiries
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Track status updates and replies from the Admin team.
              </p>
            </div>
            <button
              type="button"
              onClick={loadMyInquiries}
              disabled={loadingMine}
              className="text-xs font-semibold text-[#5367FF] hover:underline disabled:opacity-50"
            >
              {loadingMine ? 'Refreshing...' : 'Refresh'}
            </button>
          </div>

          {myInquiries.length === 0 ? (
            <div className="text-xs text-slate-500 dark:text-slate-400 py-2">
              You have not submitted any inquiries yet.
            </div>
          ) : (
            <div className="space-y-2.5">
              {myInquiries.map((inq) => (
                <div key={inq.id} className="fin-subcard p-3.5 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-[#111827] dark:text-white">
                        {inq.subject}
                      </span>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                        {inq.category}
                      </span>
                    </div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${statusStyle(
                        inq.status
                      )}`}
                    >
                      {inq.status.replace('_', ' ')}
                    </span>
                  </div>
                  <p className="text-slate-600 dark:text-slate-300 whitespace-pre-wrap">
                    {inq.message}
                  </p>
                  {inq.admin_reply && (
                    <div className="p-2.5 rounded-lg bg-[#E5F8F3]/70 dark:bg-[#00B386]/10 border border-[#00B386]/30 text-[#065F46] dark:text-[#A7F3D0]">
                      <strong className="block text-[11px] mb-0.5">Admin Reply:</strong>
                      <span>{inq.admin_reply}</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

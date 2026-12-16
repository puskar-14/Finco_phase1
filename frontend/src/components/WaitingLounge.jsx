import React, { useEffect, useState } from 'react';
import {
  Sparkles,
  TrendingUp,
  ChevronRight,
  CheckCircle2,
  XCircle,
  Brain,
  Zap,
  ShieldCheck,
} from 'lucide-react';
import { playSoftClick, playSuccessChime, playSadTrombone } from '../utils/sound';

const LOADING_STAGES = [
  'Connecting securely to your Finco ledger...',
  'Syncing smart predictions & category rules...',
  'Calculating AI Score & 50/30/20 spending balance...',
  'Preparing charts, goal vaults & insights...',
];

const FINANCE_TIPS = [
  {
    tag: '50 / 30 / 20 Rule',
    text: 'Keep Needs around 50%, Discretionary Wants under 30%, and sweep at least 20% of income into savings on payday.',
  },
  {
    tag: 'Safe Borrowing Limit',
    text: 'Keeping total monthly EMIs under 35% of monthly income protects your emergency cushion during unexpected months.',
  },
  {
    tag: 'Smart Vendor Rules',
    text: 'Use "Just This One" for multi-purpose shops (snacks vs. groceries) and "Apply to All" for dedicated merchants.',
  },
  {
    tag: 'Boost Your AI Score',
    text: 'Classifying Uncategorised entries lifts Transaction Clarity (15 pts) and makes your Ask AI advice sharper.',
  },
];

const MINI_TRIVIA = [
  {
    q: 'In the 50/30/20 budget rule, what share is recommended for Savings & Goals?',
    options: ['10%', '20%', '45%'],
    correct: 1,
    fact: 'Saving 20% consistently builds strong wealth without squeezing everyday essentials.',
  },
  {
    q: 'Which Debt-to-Income (EMI / Income) level scores full 15/15 Debt Burden points in Finco?',
    options: ['10% or less', '35%', '50%'],
    correct: 0,
    fact: 'Keeping existing EMIs at or below 10% of monthly income earns the top 15/15 Debt score.',
  },
  {
    q: 'What does an Emergency Flexible Goal Vault allow compared to a Locked Vault?',
    options: ['No deposits', 'Withdraw anytime', 'Double tax'],
    correct: 1,
    fact: 'Emergency Flexible vaults let you withdraw funds whenever urgent needs arise, while Locked vaults protect until 100%.',
  },
  {
    q: 'What savings rate unlocks the maximum 30/30 Savings Score in Finco?',
    options: ['5%+', '15%+', '35%+'],
    correct: 2,
    fact: 'Saving 35% or more of your monthly income earns the full 30 points in AI Finance Score.',
  },
];

export default function WaitingLounge({
  title = 'Preparing Your Finco Workspace',
  subtitle = 'Crunching your cashflow, AI score, and smart rules...',
  compact = false,
}) {
  const [elapsedMs, setElapsedMs] = useState(0);
  const [tipIdx, setTipIdx] = useState(0);
  const [quizIdx, setQuizIdx] = useState(0);
  const [pickedOption, setPickedOption] = useState(null);
  const [streak, setStreak] = useState(0);

  useEffect(() => {
    const start = Date.now();
    const timer = setInterval(() => {
      setElapsedMs(Date.now() - start);
    }, 150);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const tipTimer = setInterval(() => {
      setTipIdx((prev) => (prev + 1) % FINANCE_TIPS.length);
    }, 4500);
    return () => clearInterval(tipTimer);
  }, []);

  const stageIdx = Math.min(LOADING_STAGES.length - 1, Math.floor(elapsedMs / 1800));
  const progressPct = Math.min(92, Math.round(18 + (1 - Math.exp(-elapsedMs / 2400)) * 74));
  const activeTip = FINANCE_TIPS[tipIdx];
  const quiz = MINI_TRIVIA[quizIdx];

  function handleAnswer(idx) {
    if (pickedOption !== null) return;
    setPickedOption(idx);
    if (idx === quiz.correct) {
      setStreak((s) => s + 1);
      playSuccessChime();
    } else {
      setStreak(0);
      playSadTrombone();
    }
  }

  function handleNextQuiz() {
    playSoftClick();
    setPickedOption(null);
    setQuizIdx((q) => (q + 1) % MINI_TRIVIA.length);
  }

  return (
    <div className={compact ? 'space-y-4' : 'max-w-3xl w-full mx-auto space-y-5 px-4 py-6'}>
      <div className="rounded-2xl border border-[#00B386]/30 bg-gradient-to-br from-white via-[#F8FAFC] to-[#E5F8F3]/60 dark:from-[#121823] dark:via-[#0E141F] dark:to-[#00B386]/10 p-5 sm:p-6 shadow-sm space-y-5">
        {/* Top animated header + progress */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="relative w-12 h-12 rounded-2xl bg-gradient-to-tr from-[#00B386] to-[#5367FF] flex items-center justify-center text-white shadow-sm shrink-0">
              <TrendingUp className="w-5 h-5 animate-pulse" />
              <span className="absolute -inset-1 rounded-2xl border border-[#00B386]/35 animate-ping opacity-30 pointer-events-none" />
            </div>
            <div className="min-w-0">
              <div className="inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#00B386]">
                <Sparkles className="w-3 h-3" />
                Live Sync In Progress
              </div>
              <h2 className="text-base sm:text-lg font-extrabold text-[#111827] dark:text-white truncate">
                {title}
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {LOADING_STAGES[stageIdx] || subtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs font-bold tabular-nums">
            <span className="px-2.5 py-1 rounded-full bg-white dark:bg-[#0B0F17] border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300">
              {(elapsedMs / 1000).toFixed(1)}s
            </span>
            <span className="px-2.5 py-1 rounded-full bg-[#00B386]/15 text-[#00B386]">
              {progressPct}%
            </span>
          </div>
        </div>

        {/* Animated gradient progress bar */}
        <div className="h-2 w-full rounded-full bg-slate-200/80 dark:bg-slate-800 overflow-hidden">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#5367FF] via-[#00B386] to-[#00D09C] transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>

        {/* Animated equalizer bars + rotating tip + interactive quick quiz */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Smart Coach Tip */}
          <div className="rounded-xl bg-white/90 dark:bg-[#0B0F17]/90 border border-[#E5E9F0] dark:border-[#1E293B] p-4 flex flex-col justify-between gap-3">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-[#EEF0FF] dark:bg-[#5367FF]/20 text-[#5367FF] dark:text-indigo-300">
                  <Brain className="w-3 h-3" />
                  {activeTip.tag}
                </span>
                <div className="flex items-end gap-0.5 h-3.5" aria-hidden="true">
                  {[0.5, 0.9, 0.65, 1.0, 0.75].map((h, i) => (
                    <span
                      key={i}
                      className="w-1 rounded-full bg-[#00B386] fin-skyline-bar"
                      style={{
                        height: `${Math.round(h * 14)}px`,
                        animationDelay: `${i * 0.18}s`,
                      }}
                    />
                  ))}
                </div>
              </div>
              <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                {activeTip.text}
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                playSoftClick();
                setTipIdx((prev) => (prev + 1) % FINANCE_TIPS.length);
              }}
              className="self-start inline-flex items-center gap-1 text-[11px] font-bold text-[#00B386] hover:underline"
            >
              Next Finance Tip
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Interactive 1-tap Finance Trivia */}
          <div className="rounded-xl bg-white/90 dark:bg-[#0B0F17]/90 border border-[#E5E9F0] dark:border-[#1E293B] p-4 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-amber-600 dark:text-amber-300">
                <Zap className="w-3.5 h-3.5" />
                Quick Money Trivia
              </span>
              {streak > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/20 text-[#00B386] text-[10px] font-bold">
                  Streak: {streak}
                </span>
              )}
            </div>
            <p className="text-xs font-semibold text-[#111827] dark:text-white leading-snug">
              {quiz.q}
            </p>
            <div className="flex flex-wrap gap-1.5">
              {quiz.options.map((opt, idx) => {
                const isPicked = pickedOption === idx;
                const isRight = idx === quiz.correct;
                let cls =
                  'bg-[#F8FAFC] dark:bg-[#121823] border-[#E2E8F0] dark:border-[#1E293B] text-slate-700 dark:text-slate-200 hover:border-[#00B386]';
                if (pickedOption !== null) {
                  if (isRight) {
                    cls =
                      'bg-[#E5F8F3] dark:bg-[#00B386]/20 border-[#00B386] text-[#065F46] dark:text-[#A7F3D0]';
                  } else if (isPicked) {
                    cls =
                      'bg-rose-50 dark:bg-rose-500/15 border-rose-400 text-rose-700 dark:text-rose-300';
                  } else {
                    cls =
                      'bg-slate-50 dark:bg-[#121823]/50 border-slate-200 dark:border-slate-800 text-slate-400';
                  }
                }
                return (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => handleAnswer(idx)}
                    className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-bold inline-flex items-center gap-1 transition ${cls}`}
                  >
                    {pickedOption !== null && isRight && <CheckCircle2 className="w-3 h-3" />}
                    {pickedOption !== null && isPicked && !isRight && <XCircle className="w-3 h-3" />}
                    {opt}
                  </button>
                );
              })}
            </div>
            {pickedOption !== null && (
              <div className="flex items-center justify-between gap-2 pt-0.5 text-[11px]">
                <span className="text-slate-500 dark:text-slate-400">{quiz.fact}</span>
                <button
                  type="button"
                  onClick={handleNextQuiz}
                  className="shrink-0 font-bold text-[#5367FF] hover:underline"
                >
                  Next →
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Shimmer Dashboard Preview Skeletons */}
      {!compact && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {['Monthly Income', 'Monthly Spend', 'AI Finance Score', 'Goal Vaults'].map((lbl) => (
            <div
              key={lbl}
              className="rounded-xl border border-[#E5E9F0] dark:border-[#1E293B] bg-white/80 dark:bg-[#121823]/80 p-3.5 space-y-2"
            >
              <div className="text-[10px] font-semibold text-slate-400 flex items-center gap-1">
                <ShieldCheck className="w-3 h-3 text-[#00B386]" />
                {lbl}
              </div>
              <div className="h-5 w-20 rounded-md bg-slate-200/80 dark:bg-slate-800 animate-pulse" />
              <div className="h-2.5 w-24 rounded bg-slate-100 dark:bg-slate-800/60 animate-pulse" />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

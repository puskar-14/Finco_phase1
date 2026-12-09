import React, { useMemo } from 'react';
import {
  ArrowRight,
  BarChart3,
  Bot,
  Calendar,
  CheckCircle2,
  CreditCard,
  FileSpreadsheet,
  KeyRound,
  LayoutDashboard,
  PiggyBank,
  ShieldCheck,
  Sparkles,
  Target,
  Upload,
  User as UserIcon,
  Wallet,
} from 'lucide-react';
import UploadSection from './UploadSection';
import ExpenseCharts from './ExpenseCharts';
import { formatMoney } from '../utils/format';

function getGreeting() {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) return 'Good morning';
  if (hour >= 12 && hour < 17) return 'Good afternoon';
  if (hour >= 17 && hour < 24) return 'Good evening';
  return 'Hello';
}

function formatMemberSince(isoDate) {
  if (!isoDate) return 'Active account';
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return 'Active account';
  return parsed.toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
}

export default function HomeOverview({
  user,
  dashboard,
  transactionsData,
  goalsData,
  currency,
  theme,
  onNavigate,
  onOpenProfile,
  onWatchSummary,
  onUploadComplete,
}) {
  const sav = dashboard?.savings_summary || {};
  const score = dashboard?.ai_finance_score || {};
  const loan = dashboard?.loan_recommendation || {};
  const counts = dashboard?.counts || transactionsData?.counts || {
    total: 0,
    categorised: 0,
    uncategorised: 0,
  };
  const goals = goalsData?.goals || [];
  const goalsSummary = goalsData?.summary || {};

  const totalTx = counts.total ?? 0;
  const categorisedTx = counts.categorised ?? 0;
  const uncategorisedTx = counts.uncategorised ?? 0;
  const activeGoalsCount = goalsSummary.active_goals ?? goals.length;
  const firstName = (user?.full_name || user?.email || 'there').split(' ')[0];
  const hasIncomeOverride = Number(user?.monthly_income_override || 0) > 0;
  const existingEmi = Number(user?.existing_monthly_emi || 0);
  const monthlyIncomePrimary = hasIncomeOverride
    ? Number(user.monthly_income_override)
    : Number(sav.latest_month_income || sav.monthly_income || 0);
  const avgMonthlyIncome = Number(sav.avg_monthly_income ?? sav.monthly_income ?? 0);

  const workflowSteps = useMemo(
    () => [
      {
        step: '01',
        title: 'Upload Bank / UPI Statement',
        desc: 'Import CSV, Excel, or JSON statements. Finco checks for overlaps/gaps, filters footer rows, and sorts entries chronologically.',
        status: totalTx > 0 ? `${totalTx} transactions loaded` : 'Ready for your first file',
        done: totalTx > 0,
        icon: FileSpreadsheet,
        accent: 'text-[#00B386] bg-[#E5F8F3] dark:bg-[#00B386]/15 dark:text-[#00D09C]',
        actionLabel: totalTx > 0 ? 'Upload More' : 'Upload Statement',
        onClick: () => {
          const el = document.getElementById('home-upload-section');
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        },
      },
      {
        step: '02',
        title: 'Smart Auto-Classify & Learn',
        desc: 'Intelligent categorization classifies spending into categories and remembers your manual fixes via vendor rules.',
        status:
          totalTx === 0
            ? 'Waiting for transactions'
            : uncategorisedTx > 0
            ? `${categorisedTx} categorised • ${uncategorisedTx} to review`
            : `All ${categorisedTx} categorised`,
        done: totalTx > 0 && uncategorisedTx === 0,
        icon: Sparkles,
        accent: 'text-[#5367FF] bg-[#EEF0FF] dark:bg-[#5367FF]/20 dark:text-indigo-300',
        actionLabel: 'Review Transactions',
        onClick: () => onNavigate('transactions'),
      },
      {
        step: '03',
        title: 'Health Score & Loan Safety',
        desc: 'Real-time analytics calculate your 0–100 AI Finance Score, 50/30/20 spending balance, and safe EMI borrowing limit.',
        status:
          totalTx > 0
            ? `Score ${score.score ?? 0}/100 (Grade ${score.grade || 'N/A'})`
            : 'Computed automatically on upload',
        done: totalTx > 0 && (score.score ?? 0) > 0,
        icon: PiggyBank,
        accent: 'text-amber-600 bg-amber-50 dark:bg-amber-500/15 dark:text-amber-300',
        actionLabel: 'AI Score',
        onClick: () => onNavigate('advisor'),
      },
      {
        step: '04',
        title: 'Goal Vaults & Ask AI',
        desc: 'Build locked or emergency savings vaults with UPI QR tracking and chat with Ask AI grounded in your ledger.',
        status:
          activeGoalsCount > 0
            ? `${activeGoalsCount} active goal${activeGoalsCount === 1 ? '' : 's'} tracked`
            : 'Set a goal or use Ask AI',
        done: activeGoalsCount > 0,
        icon: Bot,
        accent: 'text-emerald-700 bg-emerald-50 dark:bg-emerald-500/15 dark:text-emerald-300',
        actionLabel: 'Open Goals / Ask AI',
        onClick: () => onNavigate(activeGoalsCount > 0 ? 'goals' : 'chat'),
      },
    ],
    [totalTx, uncategorisedTx, categorisedTx, score.score, score.grade, activeGoalsCount, onNavigate]
  );

  return (
    <div className="space-y-6">
      {/* Home Hero: About the User + Quick Actions */}
      <section className="fin-card p-6 relative overflow-hidden">
        <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-6">
          <div className="space-y-3 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76] dark:text-[#00D09C] text-[11px] font-bold uppercase tracking-wider">
              <Sparkles className="w-3.5 h-3.5" />
              Finco Home • AI Finance Health Coach
            </div>

            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#111827] dark:text-white">
              {getGreeting()}, {firstName}
            </h1>

            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              Your personal finance workspace turns raw bank and UPI statements into clear category
              analytics, a 0–100 financial health score, safe loan capacity checks, and goal-based
              savings plans—powered by smart automation and an AI coach grounded in your real numbers.
            </p>

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <button
                type="button"
                onClick={() => onNavigate('dashboard')}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold bg-[#00B386] hover:bg-[#009E76] text-white shadow-sm transition"
              >
                <LayoutDashboard className="w-3.5 h-3.5" />
                Open Dashboard
              </button>

              <button
                type="button"
                onClick={() => onNavigate('chat')}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold bg-gradient-to-r from-[#5367FF] to-[#00B386] text-white shadow-sm hover:opacity-95 transition"
              >
                <Bot className="w-3.5 h-3.5" />
                Ask AI
              </button>

              <button
                type="button"
                onClick={onWatchSummary}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-[#E5E9F0] dark:border-[#1E293B] bg-white dark:bg-[#0B0F17] text-slate-700 dark:text-slate-200 hover:border-[#00B386] transition"
              >
                <Sparkles className="w-3.5 h-3.5 text-[#00B386]" />
                Watch Recap
              </button>
            </div>
          </div>

          {/* About You Snapshot Card */}
          <div className="w-full lg:w-[390px] shrink-0 rounded-2xl border border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0B0F17]/80 p-4 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-10 h-10 rounded-full bg-gradient-to-tr from-[#00B386] to-[#5367FF] text-white font-extrabold text-sm flex items-center justify-center shrink-0">
                  {firstName.slice(0, 2).toUpperCase()}
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-extrabold text-[#111827] dark:text-white truncate">
                      {user?.full_name || 'Finco Member'}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        user?.role === 'super_admin'
                          ? 'bg-amber-50 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'
                          : user?.role === 'admin'
                            ? 'bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300'
                            : 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]'
                      }`}
                    >
                      {user?.role === 'super_admin' ? 'Super Admin' : user?.role || 'user'}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                    {user?.email}
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() => onOpenProfile('profile')}
                className="text-[11px] font-semibold text-[#5367FF] hover:underline shrink-0"
              >
                Edit Profile
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2.5 pt-1 text-xs">
              <div className="rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] p-2.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between gap-1">
                  <span className="inline-flex items-center gap-1">
                    <Wallet className="w-3 h-3 text-[#00B386]" />
                    Monthly Income
                  </span>
                  <span className="text-[9px] font-bold text-[#009E76] dark:text-[#00D09C]">
                    {hasIncomeOverride ? 'Profile' : sav.latest_month_label || 'Latest'}
                  </span>
                </div>
                <div className="mt-1 font-bold text-[#111827] dark:text-white tabular-nums">
                  {monthlyIncomePrimary > 0 ? formatMoney(monthlyIncomePrimary, currency) : 'Not set yet'}
                </div>
              </div>

              <div className="rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] p-2.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between gap-1">
                  <span className="inline-flex items-center gap-1">
                    <BarChart3 className="w-3 h-3 text-[#5367FF]" />
                    Avg Monthly Income
                  </span>
                  <span className="text-[9px] font-bold text-slate-400">
                    {sav.months_count || 0} mo
                  </span>
                </div>
                <div className="mt-1 font-bold text-[#111827] dark:text-white tabular-nums">
                  {avgMonthlyIncome > 0 ? formatMoney(avgMonthlyIncome, currency) : 'Upload data'}
                </div>
              </div>

              <div className="rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] p-2.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1">
                  <CreditCard className="w-3 h-3 text-[#5367FF]" />
                  Monthly EMI
                </div>
                <div className="mt-1 font-bold text-[#111827] dark:text-white tabular-nums">
                  {existingEmi > 0 ? formatMoney(existingEmi, currency) : 'None declared'}
                </div>
              </div>

              <div className="rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] p-2.5">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1">
                  <KeyRound className="w-3 h-3 text-amber-500" />
                  Recovery Key
                </div>
                <div className="mt-1 flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => onOpenProfile('security')}
                    className="font-semibold text-left hover:underline flex items-center gap-1"
                  >
                    {user?.has_recovery_code ? (
                      <span className="text-[#009E76] dark:text-[#00D09C] inline-flex items-center gap-1">
                        <ShieldCheck className="w-3.5 h-3.5" />
                        Protected
                      </span>
                    ) : (
                      <span className="text-amber-600 dark:text-amber-400">Set up key →</span>
                    )}
                  </button>
                  <span className="text-[10px] text-slate-400 inline-flex items-center gap-1">
                    <Calendar className="w-3 h-3" />
                    {formatMemberSince(user?.created_at)}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Portfolio-Style Summary Strip */}
      <div className="fin-card p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[#F1F5F9] dark:divide-[#1E293B] gap-4 sm:gap-0">
        <div className="sm:pr-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Monthly Money Saved
          </div>
          <div
            className={`text-2xl font-extrabold tabular-nums mt-1 ${
              (sav.monthly_savings ?? 0) >= 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
            }`}
          >
            {formatMoney(sav.monthly_savings ?? 0, currency)}
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            {hasIncomeOverride ? 'Baseline' : 'Avg Inflow'}{' '}
            {formatMoney(sav.monthly_income ?? 0, currency)} • Avg Spend{' '}
            {formatMoney(sav.monthly_expense ?? 0, currency)} ({sav.savings_rate ?? 0}%)
          </div>
        </div>

        <div className="pt-3 sm:pt-0 sm:px-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Categorised vs Uncategorised
          </div>
          <div className="mt-1 flex items-baseline gap-2 tabular-nums">
            <span className="text-2xl font-extrabold text-[#111827] dark:text-white">
              {categorisedTx}
            </span>
            <span className="text-slate-400 text-sm">/</span>
            <span className="text-2xl font-extrabold text-amber-500">{uncategorisedTx}</span>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('transactions')}
            className="text-[11px] font-semibold text-[#5367FF] hover:underline mt-1"
          >
            Review &amp; classify transactions →
          </button>
        </div>

        <div className="pt-3 sm:pt-0 sm:px-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400 flex items-center gap-1">
            <Sparkles className="w-3.5 h-3.5 text-[#00B386]" />
            AI Finance Score
          </div>
          <div className="text-2xl font-extrabold text-[#111827] dark:text-white tabular-nums mt-1">
            {score.score ?? 0}{' '}
            <span className="text-sm font-semibold text-slate-400">/ 100</span>
          </div>
          <div className="mt-1 flex items-center gap-1.5">
            <span className="px-2 py-0.5 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76] dark:text-[#00D09C] text-[10px] font-bold">
              Grade {score.grade || 'N/A'}
            </span>
            <span className="text-[11px] text-slate-500 dark:text-slate-400">
              {score.rating_label || 'Upload data'}
            </span>
          </div>
        </div>

        <div className="pt-3 sm:pt-0 sm:pl-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Safe Loan Capacity (36m)
          </div>
          <div className="text-2xl font-extrabold text-[#5367FF] tabular-nums mt-1">
            {formatMoney(loan.recommended_loan_amount ?? 0, currency)}
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            {loan.can_take_loan
              ? `Eligible • Safe EMI ${formatMoney(loan.safe_monthly_emi ?? 0, currency)}/mo`
              : loan.eligibility_status || 'Pending data'}
          </div>
        </div>
      </div>

      {/* How Finco Works — Interactive Step-by-Step Guide */}
      <section className="fin-card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h2 className="text-base font-extrabold text-[#111827] dark:text-white flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-[#00B386]" />
              How Finco Works
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Four automated stages take you from raw statements to personalized coaching—click any stage to jump in.
            </p>
          </div>
          <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 flex items-center gap-3">
            <span className="inline-flex items-center gap-1">
              <Target className="w-3.5 h-3.5 text-[#5367FF]" />
              {activeGoalsCount} Goal{activeGoalsCount === 1 ? '' : 's'}
            </span>
            <span className="inline-flex items-center gap-1">
              <UserIcon className="w-3.5 h-3.5 text-[#00B386]" />
              Currency: {currency}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {workflowSteps.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.step}
                className="rounded-2xl border border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC]/70 dark:bg-[#0B0F17]/60 p-4 flex flex-col justify-between gap-3 hover:border-[#00B386]/60 transition"
              >
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <div className={`w-8 h-8 rounded-xl flex items-center justify-center ${item.accent}`}>
                      <Icon className="w-4 h-4" />
                    </div>
                    <span className="text-[11px] font-extrabold tracking-wider text-slate-400">
                      STEP {item.step}
                    </span>
                  </div>

                  <div>
                    <h3 className="text-sm font-bold text-[#111827] dark:text-white">
                      {item.title}
                    </h3>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                      {item.desc}
                    </p>
                  </div>
                </div>

                <div className="pt-2 border-t border-[#E5E9F0] dark:border-[#1E293B] flex items-center justify-between gap-2">
                  <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 inline-flex items-center gap-1 truncate">
                    {item.done ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-[#00B386] shrink-0" />
                    ) : (
                      <Upload className="w-3 h-3 text-slate-400 shrink-0" />
                    )}
                    <span className="truncate">{item.status}</span>
                  </span>

                  <button
                    type="button"
                    onClick={item.onClick}
                    className="inline-flex items-center gap-1 text-[11px] font-bold text-[#5367FF] hover:underline shrink-0"
                  >
                    {item.actionLabel}
                    <ArrowRight className="w-3 h-3" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <div id="home-upload-section">
        <UploadSection hasTransactions={totalTx > 0} onUploadComplete={onUploadComplete} />
      </div>

      <ExpenseCharts dashboard={dashboard} currency={currency} theme={theme} />
    </div>
  );
}

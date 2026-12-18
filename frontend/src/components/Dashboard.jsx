import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Bot,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Landmark,
  Lock,
  PiggyBank,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
  Unlock,
  Upload,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import UploadSection from './UploadSection';
import ExpenseCharts from './ExpenseCharts';
import { formatMoney } from '../utils/format';

function formatMonthLabel(ym) {
  if (!ym || typeof ym !== 'string' || !ym.includes('-')) return ym || '—';
  const [y, m] = ym.split('-').map(Number);
  if (!y || !m) return ym;
  const d = new Date(y, m - 1, 1);
  return d.toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
}

function scoreBadgeStyle(score) {
  if (score >= 80) {
    return 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800';
  }
  if (score >= 60) {
    return 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800';
  }
  return 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800';
}

export default function Dashboard({
  user,
  dashboard,
  transactionsData,
  goalsData,
  currency,
  theme,
  loadingData,
  onNavigate,
  onRefresh,
  onUploadComplete,
}) {
  const counts = dashboard?.counts || transactionsData?.counts || { total: 0, categorised: 0, uncategorised: 0 };
  const hasTransactions = (counts.total ?? 0) > 0;
  const [showUploader, setShowUploader] = useState(false);
  const [showDetailedCharts, setShowDetailedCharts] = useState(false);
  const [showAllMonthsTable, setShowAllMonthsTable] = useState(false);
  const [selectedMonth, setSelectedMonth] = useState('');

  const sav = dashboard?.savings_summary || {};
  const score = dashboard?.ai_finance_score || {};
  const loan = dashboard?.loan_recommendation || {};
  const uncatProgress = dashboard?.uncategorised_progress || {};
  const monthlySeries = dashboard?.monthly_series || [];
  const categoryBreakdown = dashboard?.category_breakdown || [];
  const goals = goalsData?.goals || [];
  const goalsSummary = goalsData?.summary || {};

  const activeMonthEntry = useMemo(() => {
    if (!monthlySeries.length) return null;
    const match = monthlySeries.find((m) => m.month === selectedMonth);
    return match || monthlySeries[monthlySeries.length - 1];
  }, [monthlySeries, selectedMonth]);

  const topCategories = useMemo(() => categoryBreakdown.slice(0, 6), [categoryBreakdown]);
  const totalCategorySpend = useMemo(
    () => categoryBreakdown.reduce((acc, item) => acc + (Number(item.amount) || 0), 0),
    [categoryBreakdown]
  );

  const recentTransactions = useMemo(() => {
    const items = transactionsData?.items;
    if (Array.isArray(items) && items.length > 0) return items.slice(0, 6);
    const merged = [
      ...(transactionsData?.uncategorised || []),
      ...(transactionsData?.categorised || []),
    ];
    return merged.slice(0, 6);
  }, [transactionsData]);

  const pendingPaymentsCount = useMemo(
    () =>
      goals.reduce((acc, g) => {
        const pending = (g.payment_requests || []).filter((pr) => pr.status === 'pending').length;
        return acc + pending;
      }, 0),
    [goals]
  );

  const isDark = theme === 'dark';
  const gridColor = isDark ? '#1E293B' : '#E2E8F0';
  const axisColor = isDark ? '#94A3B8' : '#64748B';
  const tooltipBg = isDark ? '#121824' : '#FFFFFF';
  const tooltipBorder = isDark ? '#1E293B' : '#E2E8F0';

  const firstName = (user?.full_name || user?.email || 'Investor').split(' ')[0];
  const scoreValue = Number(score.score || 0);
  const goalsTarget = Number(goalsSummary.total_target_amount || 0);
  const goalsSaved = Number(goalsSummary.total_saved_in_goals || 0);
  const overallGoalsPct = goalsTarget > 0 ? Math.min(100, Math.round((goalsSaved / goalsTarget) * 100)) : 0;

  return (
    <div className="space-y-6">
      {/* Executive Welcome & Action Bar */}
      <div className="fin-card p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#00B386] bg-[#00B386]/10 px-2.5 py-1 rounded-full">
            <Sparkles className="w-3.5 h-3.5" />
            Dashboard
          </div>
          <h2 className="mt-2 text-xl sm:text-2xl font-extrabold text-slate-900 dark:text-white tracking-tight">
            Welcome back, {firstName}
          </h2>
          <p className="mt-0.5 text-xs sm:text-sm text-slate-500 dark:text-slate-400">
            {hasTransactions ? (
              <>
                Tracking <strong className="text-slate-800 dark:text-slate-200">{counts.total}</strong>{' '}
                transactions across{' '}
                <strong className="text-slate-800 dark:text-slate-200">{sav.months_count || 0}</strong>{' '}
                month(s) ·{' '}
                <strong className="text-slate-800 dark:text-slate-200">
                  {goalsSummary.active_goals ?? goals.length}
                </strong>{' '}
                active goal(s)
              </>
            ) : (
              'Upload a CSV or Excel statement to unlock live cashflow analytics, AI scoring, and loan planning.'
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowUploader((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:border-[#00B386] transition"
          >
            <Upload className="w-3.5 h-3.5 text-[#00B386]" />
            {showUploader ? 'Hide Uploader' : 'Upload Statement'}
          </button>

          <button
            type="button"
            onClick={() => onNavigate('goals')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:border-[#5367FF] transition"
          >
            <Target className="w-3.5 h-3.5 text-[#5367FF]" />
            Add Goal / Funds
          </button>

          <button
            type="button"
            onClick={() => onNavigate('chat')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold bg-gradient-to-r from-[#5367FF] to-[#00B386] text-white shadow-sm hover:opacity-95 transition"
          >
            <Bot className="w-3.5 h-3.5" />
            Ask AI
          </button>

          <button
            type="button"
            onClick={onRefresh}
            disabled={loadingData}
            title="Refresh Dashboard"
            className="inline-flex items-center justify-center p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white disabled:opacity-50 transition"
          >
            <RefreshCw className={`w-4 h-4 ${loadingData ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Statement Uploader (Auto-open for empty workspaces, toggleable once loaded) */}
      {(!hasTransactions || showUploader) && (
        <UploadSection hasTransactions={hasTransactions} onUploadComplete={onUploadComplete} />
      )}

      {/* Pending Uncategorised Action Banner */}
      {(counts.uncategorised ?? 0) > 0 && (
        <div className="fin-card p-4 border-l-4 border-l-amber-500 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="p-2 rounded-xl bg-amber-500/10 text-amber-600 dark:text-amber-400 shrink-0">
              <AlertTriangle className="w-4 h-4" />
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900 dark:text-white">
                {counts.uncategorised} uncategorised transaction{counts.uncategorised === 1 ? '' : 's'} need review
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Classification completion is currently{' '}
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  {uncatProgress.completion_pct ?? 0}%
                </span>
                . Classifying them sharpens your AI Finance Score and category budgets.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('transactions')}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold bg-amber-500 text-white hover:bg-amber-600 transition shrink-0 self-start sm:self-center"
          >
            Review & Classify
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* 5-Column Financial Command KPI Strip */}
      <div className="fin-card p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-5 xl:gap-0 xl:divide-x divide-[#F1F5F9] dark:divide-[#1E293B]">
        <div className="xl:pr-4 space-y-2">
          <div>
            <div className="flex items-center justify-between gap-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <TrendingUp className="w-3.5 h-3.5 text-[#00B386]" />
                Monthly Income
              </p>
              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76] dark:text-[#00D09C]">
                {sav.income_source === 'profile'
                  ? 'Profile Set'
                  : sav.latest_month_label
                  ? formatMonthLabel(sav.latest_month_label)
                  : 'Latest'}
              </span>
            </div>
            <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900 dark:text-white">
              {formatMoney(
                sav.income_source === 'profile'
                  ? sav.monthly_income_override ?? sav.monthly_income ?? 0
                  : sav.latest_month_income || sav.monthly_income || 0,
                currency
              )}
            </p>
          </div>
          <div className="pt-1.5 border-t border-[#F1F5F9] dark:border-[#1E293B] flex items-center justify-between gap-2 text-xs">
            <span className="text-slate-500 dark:text-slate-400">
              Avg Monthly Income ({sav.months_count || 0} mo)
            </span>
            <span className="font-bold text-slate-800 dark:text-slate-200 tabular-nums">
              {formatMoney(sav.avg_monthly_income ?? sav.monthly_income ?? 0, currency)}
            </span>
          </div>
        </div>

        <div className="xl:px-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <TrendingDown className="w-3.5 h-3.5 text-rose-500" />
            Avg Monthly Spending
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900 dark:text-white">
            {formatMoney(sav.monthly_expense || 0, currency)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Across {sav.months_count || 0} month(s)
          </p>
        </div>

        <div className="xl:px-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Monthly Net Savings
          </p>
          <div className="mt-1 flex items-baseline gap-2 flex-wrap">
            <p
              className={`text-2xl font-bold tabular-nums ${
                (sav.monthly_savings || 0) >= 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
              }`}
            >
              {formatMoney(sav.monthly_savings || 0, currency)}
            </p>
            <span
              className={`text-[11px] font-bold px-2 py-0.5 rounded-full ${
                (sav.savings_rate || 0) >= 20
                  ? 'bg-[#00B386]/10 text-[#00B386]'
                  : (sav.savings_rate || 0) >= 0
                  ? 'bg-[#5367FF]/10 text-[#5367FF]'
                  : 'bg-[#EB5B3C]/10 text-[#EB5B3C]'
              }`}
            >
              {sav.savings_rate || 0}% rate
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Free: {formatMoney(loan.net_free_savings ?? sav.monthly_savings ?? 0, currency)}/mo
          </p>
        </div>

        <button
          type="button"
          onClick={() => onNavigate('advisor')}
          className="xl:px-4 text-left group"
        >
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between">
            <span>AI Finance Score</span>
            <ArrowRight className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 text-[#5367FF] transition" />
          </p>
          <div className="mt-1 flex items-center gap-2">
            <p className="text-2xl font-bold tabular-nums text-slate-900 dark:text-white">
              {scoreValue}
              <span className="text-sm font-medium text-slate-400">/100</span>
            </p>
            <span
              className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${scoreBadgeStyle(
                scoreValue
              )}`}
            >
              Grade {score.grade || '—'}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 truncate">
            {score.rating_label || 'Pending statement'} · Loan:{' '}
            <span className="font-semibold text-slate-700 dark:text-slate-300">
              {loan.can_take_loan ? formatMoney(loan.recommended_loan_amount || 0, currency) : 'Hold'}
            </span>
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('goals')}
          className="xl:pl-4 text-left group"
        >
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between">
            <span>Goals Vaults</span>
            <ArrowRight className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 text-[#00B386] transition" />
          </p>
          <div className="mt-1 flex items-baseline gap-2">
            <p className="text-2xl font-bold tabular-nums text-slate-900 dark:text-white">
              {formatMoney(goalsSaved, currency)}
            </p>
            <span className="text-xs font-semibold text-[#00B386]">{overallGoalsPct}%</span>
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Target {formatMoney(goalsTarget, currency)} · {goalsSummary.active_goals ?? goals.length} active
          </p>
        </button>
      </div>

      {/* Side-by-Side Total Credit & Spend + Monthly Clickable Breakdown */}
      {(() => {
        const totalCredit = Number(sav.total_credit ?? sav.total_income ?? 0);
        const totalSpend = Number(sav.total_expense ?? 0);
        const totalNet = Number(sav.total_net_balance ?? totalCredit - totalSpend);
        return (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Left: All-Time Total Credit & Spend Card */}
            <div className="fin-card p-5 lg:col-span-5 flex flex-col justify-between space-y-4">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                  All-Time Credit &amp; Spend
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Combined total across {sav.months_count || 0} month(s) ({counts.total} transactions)
                </p>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div className="fin-subcard p-3">
                  <div className="text-[11px] font-semibold text-slate-400">Total Credit</div>
                  <div className="text-base sm:text-lg font-extrabold text-[#00B386] tabular-nums mt-0.5 truncate">
                    +{formatMoney(totalCredit, currency)}
                  </div>
                </div>
                <div className="fin-subcard p-3">
                  <div className="text-[11px] font-semibold text-slate-400">Total Spend</div>
                  <div className="text-base sm:text-lg font-extrabold text-rose-500 tabular-nums mt-0.5 truncate">
                    -{formatMoney(totalSpend, currency)}
                  </div>
                </div>
                <div className="fin-subcard p-3">
                  <div className="text-[11px] font-semibold text-slate-400">Net Balance</div>
                  <div
                    className={`text-base sm:text-lg font-extrabold tabular-nums mt-0.5 truncate ${
                      totalNet >= 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
                    }`}
                  >
                    {totalNet >= 0 ? '+' : ''}
                    {formatMoney(totalNet, currency)}
                  </div>
                </div>
              </div>
            </div>

            {/* Right: Clickable Month-by-Month Credit vs Spend Card */}
            <div className="fin-card p-5 lg:col-span-7 space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                    <Calendar className="w-4 h-4 text-[#00B386]" />
                    Monthly Credit &amp; Spend
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Click a month to check exact credits received vs. amount spent
                  </p>
                </div>
                {monthlySeries.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowAllMonthsTable((v) => !v)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-[#5367FF] hover:underline"
                  >
                    {showAllMonthsTable ? 'Hide Full Table' : 'View All Months Table'}
                    {showAllMonthsTable ? (
                      <ChevronUp className="w-3.5 h-3.5" />
                    ) : (
                      <ChevronDown className="w-3.5 h-3.5" />
                    )}
                  </button>
                )}
              </div>

              {monthlySeries.length > 0 && activeMonthEntry ? (
                <>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {monthlySeries.map((entry) => {
                      const isActive = entry.month === activeMonthEntry.month;
                      return (
                        <button
                          key={entry.month}
                          type="button"
                          onClick={() => setSelectedMonth(entry.month)}
                          className={`px-3 py-1 rounded-full text-xs font-bold transition ${
                            isActive
                              ? 'bg-[#00B386] text-white shadow-sm'
                              : 'bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 hover:border-[#00B386]'
                          }`}
                        >
                          {formatMonthLabel(entry.month)}
                        </button>
                      );
                    })}
                  </div>

                  {(() => {
                    const mCredit = Number(activeMonthEntry.credit_received ?? activeMonthEntry.income ?? 0);
                    const mSpend = Number(activeMonthEntry.total_expense ?? 0);
                    const mNet = mCredit - mSpend;
                    const mRate = mCredit > 0 ? Math.round((mNet / mCredit) * 1000) / 10 : 0;
                    return (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                        <div className="fin-subcard p-3">
                          <div className="text-[11px] text-slate-400 font-semibold">
                            Got in {formatMonthLabel(activeMonthEntry.month)}
                          </div>
                          <div className="text-lg font-extrabold text-[#00B386] tabular-nums mt-0.5">
                            +{formatMoney(mCredit, currency)}
                          </div>
                        </div>
                        <div className="fin-subcard p-3">
                          <div className="text-[11px] text-slate-400 font-semibold">
                            Spent in {formatMonthLabel(activeMonthEntry.month)}
                          </div>
                          <div className="text-lg font-extrabold text-rose-500 tabular-nums mt-0.5">
                            -{formatMoney(mSpend, currency)}
                          </div>
                        </div>
                        <div className="fin-subcard p-3">
                          <div className="text-[11px] text-slate-400 font-semibold">
                            Net {mCredit > 0 ? `(${mRate}% saved)` : ''}
                          </div>
                          <div
                            className={`text-lg font-extrabold tabular-nums mt-0.5 ${
                              mNet >= 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
                            }`}
                          >
                            {mNet >= 0 ? '+' : ''}
                            {formatMoney(mNet, currency)}
                          </div>
                        </div>
                      </div>
                    );
                  })()}

                  {showAllMonthsTable && (
                    <div className="overflow-x-auto pt-2 border-t border-[#F1F5F9] dark:border-[#1E293B]">
                      <table className="w-full text-left border-collapse text-xs">
                        <thead>
                          <tr className="border-b border-[#E5E9F0] dark:border-[#1E293B] text-[11px] uppercase tracking-wider text-slate-400">
                            <th className="py-2 pr-3">Month</th>
                            <th className="py-2 px-3 text-right">Credit Received</th>
                            <th className="py-2 px-3 text-right">Total Spend</th>
                            <th className="py-2 pl-3 text-right">Net Saved</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#F1F5F9] dark:divide-[#1E293B]">
                          {monthlySeries.map((entry) => {
                            const c = Number(entry.credit_received ?? entry.income ?? 0);
                            const s = Number(entry.total_expense ?? 0);
                            const n = c - s;
                            const isActive = entry.month === activeMonthEntry.month;
                            return (
                              <tr
                                key={entry.month}
                                onClick={() => setSelectedMonth(entry.month)}
                                className={`cursor-pointer transition ${
                                  isActive
                                    ? 'bg-[#00B386]/[0.08] dark:bg-[#00B386]/15 font-semibold'
                                    : 'hover:bg-[#F8FAFC] dark:hover:bg-[#1A2232]/50'
                                }`}
                              >
                                <td className="py-2 pr-3 text-slate-900 dark:text-white font-semibold">
                                  {formatMonthLabel(entry.month)}
                                </td>
                                <td className="py-2 px-3 text-right tabular-nums font-bold text-[#00B386]">
                                  +{formatMoney(c, currency)}
                                </td>
                                <td className="py-2 px-3 text-right tabular-nums font-bold text-rose-500">
                                  -{formatMoney(s, currency)}
                                </td>
                                <td
                                  className={`py-2 pl-3 text-right tabular-nums font-bold ${
                                    n >= 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
                                  }`}
                                >
                                  {n >= 0 ? '+' : ''}
                                  {formatMoney(n, currency)}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </>
              ) : (
                <div className="py-6 text-center text-xs text-slate-400">
                  Upload a statement to compare monthly credits and spends.
                </div>
              )}
            </div>
          </div>
        );
      })()}

      {/* Cashflow Trend + Category Breakdown Row */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Monthly Cashflow Trend */}
        <div className="fin-card p-5 lg:col-span-7 flex flex-col">
          <div className="flex items-center justify-between gap-2 mb-4">
            <div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-[#00B386]" />
                Monthly Income vs Spending
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Net monthly cashflow across detected statement periods
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('charts')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#5367FF] hover:underline"
            >
              Full Analytics
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {monthlySeries.length > 0 ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={monthlySeries}
                  margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
                  onClick={(state) => {
                    if (state?.activeLabel) {
                      setSelectedMonth(state.activeLabel);
                    }
                  }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} vertical={false} />
                  <XAxis dataKey="month" tick={{ fill: axisColor, fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis
                    tick={{ fill: axisColor, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(v) => `${currency}${v >= 1000 ? `${(v / 1000).toFixed(0)}k` : v}`}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: tooltipBg,
                      borderColor: tooltipBorder,
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                    formatter={(val, name) => [formatMoney(val, currency), name]}
                  />
                  <Bar dataKey="income" name="Income" fill="#00B386" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="total_expense" name="Spending" fill="#5367FF" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="savings" name="Net Savings" fill="#F59E0B" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center rounded-xl border border-dashed border-slate-200 dark:border-slate-800 text-xs text-slate-400">
              No monthly series available yet. Upload transactions to plot cashflow.
            </div>
          )}
        </div>

        {/* Right: Top Spending Categories */}
        <div className="fin-card p-5 lg:col-span-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2 mb-4">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                  Top Spending Categories
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Categorised: {counts.categorised} · Pending: {counts.uncategorised}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('transactions')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#00B386] hover:underline"
              >
                Categories
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {topCategories.length > 0 ? (
              <div className="space-y-3">
                {topCategories.map((cat) => {
                  const pct =
                    totalCategorySpend > 0
                      ? Math.round(((Number(cat.amount) || 0) / totalCategorySpend) * 100)
                      : 0;
                  return (
                    <div key={`${cat.category}-${cat.group_status}`} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="w-2.5 h-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: cat.color || '#64748B' }}
                          />
                          <span className="font-semibold text-slate-800 dark:text-slate-200 truncate">
                            {cat.category}
                          </span>
                          {cat.is_essential && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
                              Essential
                            </span>
                          )}
                        </div>
                        <span className="font-bold tabular-nums text-slate-900 dark:text-white shrink-0 ml-2">
                          {formatMoney(cat.amount, currency)}{' '}
                          <span className="text-slate-400 font-normal">({pct}%)</span>
                        </span>
                      </div>
                      <div className="h-1.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                        <div
                          className="h-full rounded-full transition-all duration-300"
                          style={{
                            width: `${Math.max(4, pct)}%`,
                            backgroundColor: cat.color || '#5367FF',
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="h-48 flex items-center justify-center rounded-xl border border-dashed border-slate-200 dark:border-slate-800 text-xs text-slate-400">
                No category expenses yet.
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => setShowDetailedCharts((v) => !v)}
            className="mt-4 w-full py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition"
          >
            {showDetailedCharts ? 'Hide Detailed Charts' : 'Expand Detailed Expense & Daily Charts'}
          </button>
        </div>
      </div>

      {/* Expandable Full ExpenseCharts */}
      {showDetailedCharts && (
        <ExpenseCharts dashboard={dashboard} currency={currency} theme={theme} />
      )}

      {/* Goals Vaults + AI Coach & Loan Snapshot Row */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Active Goals & Vaults */}
        <div className="fin-card p-5 lg:col-span-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2 mb-4">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                  <Target className="w-4 h-4 text-[#00B386]" />
                  Goals & Savings Vaults
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Monthly commitment: {formatMoney(goalsSummary.monthly_goal_commitment || 0, currency)} · Completed:{' '}
                  {goalsSummary.completed_goals || 0}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('goals')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#00B386] hover:underline"
              >
                Manage Vaults
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {pendingPaymentsCount > 0 && (
              <div className="mb-3 px-3 py-2 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-xs text-amber-800 dark:text-amber-300 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 font-medium">
                  <Clock className="w-3.5 h-3.5" />
                  {pendingPaymentsCount} UPI top-up{pendingPaymentsCount === 1 ? '' : 's'} awaiting admin verification
                </span>
                <button
                  type="button"
                  onClick={() => onNavigate('goals')}
                  className="font-bold underline ml-2"
                >
                  View
                </button>
              </div>
            )}

            {goals.length > 0 ? (
              <div className="space-y-3">
                {goals.slice(0, 4).map((goal) => {
                  const pct = Math.min(100, Math.round(goal.breakdown?.progress_pct || 0));
                  const isLocked = goal.lock_policy === 'locked';
                  return (
                    <div key={goal.id} className="fin-subcard p-3.5 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <p className="text-sm font-bold text-slate-900 dark:text-white truncate">
                              {goal.title}
                            </p>
                            <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                              {isLocked ? <Lock className="w-2.5 h-2.5 text-amber-500" /> : <Unlock className="w-2.5 h-2.5 text-emerald-500" />}
                              {isLocked ? 'Locked' : 'Flexible'}
                            </span>
                            <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#5367FF]/10 text-[#5367FF]">
                              {goal.funding_mode === 'auto_deduct' ? 'Auto-Deduct' : 'Piggybank'}
                            </span>
                          </div>
                          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                            {formatMoney(goal.current_amount, currency)} of{' '}
                            {formatMoney(goal.target_amount, currency)} · Need{' '}
                            {formatMoney(goal.breakdown?.planned_monthly_contribution || 0, currency)}/mo
                          </p>
                        </div>
                        <span className="text-xs font-bold text-[#00B386] tabular-nums shrink-0">
                          {pct}%
                        </span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-[#5367FF] to-[#00B386]"
                          style={{ width: `${Math.max(2, pct)}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="py-10 text-center rounded-xl border border-dashed border-slate-200 dark:border-slate-800">
                <p className="text-xs text-slate-500 dark:text-slate-400 mb-3">
                  No savings goals created yet. Start a UPI QR Piggybank or Locked Vault.
                </p>
                <button
                  type="button"
                  onClick={() => onNavigate('goals')}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold bg-[#00B386] text-white hover:opacity-95 transition"
                >
                  <Target className="w-3.5 h-3.5" />
                  Create First Goal
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Right: AI Health Coach & Loan Capacity */}
        <div className="fin-card p-5 lg:col-span-6 flex flex-col justify-between space-y-4">
          <div>
            <div className="flex items-center justify-between gap-2 mb-4">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-[#5367FF]" />
                  AI Health Coach &amp; Loan Capacity
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {score.credit_equivalent ? `Credit band: ${score.credit_equivalent}` : 'Personalised cashflow intelligence'}
                  {score.projected_score ? ` · Projected: ${score.projected_score}/100` : ''}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('advisor')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#5367FF] hover:underline"
              >
                Open Advisor
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {/* Safe Loan Snapshot */}
            <div className="fin-subcard p-3.5 mb-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div className="flex items-start gap-2.5">
                <div className="p-2 rounded-xl bg-[#5367FF]/10 text-[#5367FF] shrink-0">
                  <Landmark className="w-4 h-4" />
                </div>
                <div>
                  <p className="text-xs font-bold text-slate-900 dark:text-white">
                    {loan.can_take_loan
                      ? `Safe 36m Loan Capacity: ${formatMoney(loan.recommended_loan_amount || 0, currency)}`
                      : 'Loan Eligibility On Hold'}
                  </p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                    {loan.can_take_loan
                      ? `Safe EMI: ${formatMoney(loan.safe_monthly_emi || 0, currency)}/mo · Max: ${formatMoney(
                          loan.max_loan_amount || 0,
                          currency
                        )}`
                      : loan.reason || 'Increase net monthly savings to unlock safe borrowing capacity.'}
                  </p>
                </div>
              </div>
              <span
                className={`text-[10px] font-bold px-2.5 py-1 rounded-full shrink-0 self-start sm:self-center ${
                  loan.can_take_loan
                    ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                    : 'bg-rose-500/10 text-rose-600 dark:text-rose-400'
                }`}
              >
                {loan.eligibility_status || (loan.can_take_loan ? 'Eligible' : 'Hold')}
              </span>
            </div>

            {/* Actionable AI Reduction Tips */}
            <div className="space-y-2">
              <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Top AI Savings Actions
              </p>
              {(score.how_to_save_tips || []).slice(0, 3).map((tip, idx) => (
                <div
                  key={idx}
                  className="flex items-start gap-2 text-xs text-slate-700 dark:text-slate-300 bg-slate-50/80 dark:bg-slate-900/60 px-3 py-2 rounded-xl"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#00B386] shrink-0 mt-0.5" />
                  <span>{tip}</span>
                </div>
              ))}
              {(score.how_to_save_tips || []).length === 0 && (
                <p className="text-xs text-slate-400">
                  Upload statements with income and expenses to generate personalised 50/30/20 reduction targets.
                </p>
              )}
            </div>
          </div>

          <div className="pt-2 border-t border-[#F1F5F9] dark:border-[#1E293B] flex items-center justify-between gap-2">
            <span className="text-xs text-slate-500 dark:text-slate-400">
              Want tailored answers from your data?
            </span>
            <button
              type="button"
              onClick={() => onNavigate('chat')}
              className="inline-flex items-center gap-1.5 text-xs font-bold text-[#5367FF] hover:underline"
            >
              <Bot className="w-3.5 h-3.5" />
              Open Ask AI
            </button>
          </div>
        </div>
      </div>

      {/* Recent Transactions Preview */}
      <div className="fin-card p-5">
        <div className="flex items-center justify-between gap-2 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <PiggyBank className="w-4 h-4 text-[#00B386]" />
              Recent Transactions
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Latest entries synced with your ledger
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('transactions')}
            className="inline-flex items-center gap-1 text-xs font-semibold text-[#5367FF] hover:underline"
          >
            All {counts.total} Transactions
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {recentTransactions.length > 0 ? (
          <div className="divide-y divide-[#F1F5F9] dark:divide-[#1E293B]">
            {recentTransactions.map((tx) => {
              const isCredit = tx.tx_type === 'credit';
              const isUncat = tx.group_status === 'uncategorised';
              return (
                <div
                  key={tx.id}
                  className="py-2.5 flex items-center justify-between gap-3 text-xs sm:text-sm"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900 dark:text-white truncate">
                      {tx.merchant || tx.description}
                    </p>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                      {tx.tx_date}
                      {tx.tx_time ? ` · ${tx.tx_time}` : ''} · {tx.description}
                    </p>
                  </div>

                  <div className="flex items-center gap-3 shrink-0">
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                        isUncat
                          ? 'bg-amber-500/10 text-amber-600 dark:text-amber-400'
                          : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                      }`}
                    >
                      {tx.category || 'Uncategorised'}
                    </span>
                    <span
                      className={`font-bold tabular-nums ${
                        isCredit ? 'text-[#00B386]' : 'text-slate-900 dark:text-white'
                      }`}
                    >
                      {isCredit ? '+' : '-'}
                      {formatMoney(Math.abs(Number(tx.amount) || 0), currency)}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="py-8 text-center text-xs text-slate-400">
            No transactions loaded yet.
          </div>
        )}
      </div>
    </div>
  );
}

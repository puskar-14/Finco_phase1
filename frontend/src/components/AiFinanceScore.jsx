import React from 'react';
import {
  ArrowDownRight,
  Award,
  CheckCircle2,
  Flame,
  Lightbulb,
  PiggyBank,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { formatMoney } from '../utils/format';

export default function AiFinanceScore({
  scoreData,
  currency = '$',
  totalTransactions = 0,
}) {
  if (!scoreData) return null;

  const score = scoreData.score || 0;
  const strokeDasharray = 2 * Math.PI * 54;
  const strokeDashoffset = strokeDasharray - (score / 100) * strokeDasharray;

  const ringColor =
    score >= 75
      ? '#00B386'
      : score >= 55
      ? '#5367FF'
      : score >= 35
      ? '#F59E0B'
      : '#EB5B3C';

  const expSummary = scoreData.monthly_expenditure_summary || {};
  const drivers = scoreData.top_spending_drivers || [];
  const reductions = scoreData.reduction_targets || [];
  const saveTips = scoreData.how_to_save_tips || [];

  return (
    <div className="fin-card p-6 space-y-6">
      {/* Header + Real-Time Live Pill */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-bold text-[#111827] dark:text-white flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-[#00B386]" />
              AI Finance Health Score &amp; Monthly Expenditure Coach
            </h3>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76] dark:text-[#00D09C] text-[10px] font-bold">
              <span className="w-1.5 h-1.5 rounded-full bg-[#00B386] animate-pulse" />
              Real-Time • {totalTransactions.toLocaleString()} tx / {expSummary.months_count || 1} mo
            </span>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Live score updated automatically as you upload or classify transactions — showing where
            your money goes most, where to cut back, and how to save more.
          </p>
        </div>

        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full fin-subcard text-xs">
          <Award className="w-4 h-4 text-amber-500" />
          <span className="text-slate-500 dark:text-slate-400">Credit Equivalent:</span>
          <strong className="text-[#111827] dark:text-white tabular-nums">
            {scoreData.credit_equivalent} / 900
          </strong>
        </div>
      </div>

      {/* Live Monthly Expenditure Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="fin-subcard p-3.5">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium flex items-center justify-between gap-1">
            <span>Monthly Income</span>
            <span className="text-[10px] font-bold text-[#009E76] dark:text-[#00D09C]">
              {expSummary.income_source === 'profile' ? 'Profile' : 'Latest'}
            </span>
          </div>
          <div className="text-base font-extrabold text-[#00B386] tabular-nums mt-0.5">
            {formatMoney(
              expSummary.income_source === 'profile'
                ? expSummary.monthly_income || 0
                : expSummary.latest_month_income || expSummary.monthly_income || 0,
              currency
            )}
          </div>
          <div className="text-[10px] text-slate-500 tabular-nums">
            Avg ({expSummary.months_count || 1} mo):{' '}
            {formatMoney(expSummary.avg_monthly_income ?? expSummary.monthly_income ?? 0, currency)}
          </div>
        </div>
        <div className="fin-subcard p-3.5">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">
            Monthly Expenditure
          </div>
          <div className="text-base font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
            {formatMoney(expSummary.monthly_expense || 0, currency)}
          </div>
          <div className="text-[10px] text-slate-500 tabular-nums">
            Essential {expSummary.essential_pct || 0}% • Discretionary{' '}
            {expSummary.discretionary_pct || 0}%
          </div>
        </div>
        <div className="fin-subcard p-3.5">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">
            Current Monthly Savings
          </div>
          <div
            className={`text-base font-extrabold tabular-nums mt-0.5 ${
              (expSummary.monthly_savings || 0) >= 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
            }`}
          >
            {formatMoney(expSummary.monthly_savings || 0, currency)}
          </div>
          <div className="text-[10px] text-slate-500 tabular-nums">
            Savings Rate: {expSummary.savings_rate || 0}%
          </div>
        </div>
        <div className="p-3.5 rounded-xl bg-[#EEF0FF] dark:bg-[#5367FF]/15 border border-[#5367FF]/30">
          <div className="text-[11px] text-[#5367FF] dark:text-indigo-300 font-semibold">
            Potential Extra Savings
          </div>
          <div className="text-base font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
            +{formatMoney(scoreData.total_potential_monthly_savings || 0, currency)}/mo
          </div>
          <div className="text-[10px] text-[#5367FF] dark:text-indigo-300 font-semibold tabular-nums">
            Projected Score: {scoreData.projected_score || score} / 100
          </div>
        </div>
      </div>

      {/* Score Gauge & Sub-scores */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
        <div className="fin-subcard p-5 flex flex-col items-center justify-center">
          <div className="relative w-36 h-36 flex items-center justify-center">
            <svg className="w-36 h-36 -rotate-90" viewBox="0 0 128 128">
              <circle
                cx="64"
                cy="64"
                r="54"
                className="stroke-[#E5E9F0] dark:stroke-[#1E293B]"
                strokeWidth="10"
                fill="none"
              />
              <circle
                cx="64"
                cy="64"
                r="54"
                stroke={ringColor}
                strokeWidth="10"
                strokeLinecap="round"
                fill="none"
                strokeDasharray={strokeDasharray}
                strokeDashoffset={strokeDashoffset}
                className="transition-all duration-700"
              />
            </svg>
            <div className="absolute text-center">
              <div className="text-3xl font-extrabold text-[#111827] dark:text-white tabular-nums">
                {score}
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">out of 100</div>
            </div>
          </div>

          <div className="mt-3 flex items-center gap-2">
            <span
              className="px-2.5 py-0.5 rounded-full text-xs font-bold"
              style={{ backgroundColor: `${ringColor}18`, color: ringColor }}
            >
              Grade {scoreData.grade}
            </span>
            <span className="text-sm font-bold text-[#111827] dark:text-slate-200">
              {scoreData.rating_label}
            </span>
          </div>
        </div>

        <div className="lg:col-span-2 space-y-3.5">
          {(scoreData.sub_scores || []).map((sub) => {
            const pct = Math.round((sub.score / sub.max) * 100);
            return (
              <div key={sub.name} className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="text-[#111827] dark:text-slate-200 font-semibold">
                    {sub.name}
                  </span>
                  <span className="text-slate-500 dark:text-slate-400 font-semibold tabular-nums">
                    {sub.score} / {sub.max} pts
                  </span>
                </div>
                <div className="h-2 rounded-full bg-[#F1F5F9] dark:bg-[#1E293B] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-[#5367FF] to-[#00B386] transition-all duration-500"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Where Money Is Going Most + Where To Reduce Spend */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Where Money Goes Most */}
        <div className="fin-subcard p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-xs font-bold text-[#111827] dark:text-white flex items-center gap-1.5">
              <Flame className="w-4 h-4 text-[#EB5B3C]" />
              Where Your Money Is Going Most (Monthly)
            </div>
            <span className="text-[11px] text-slate-500">Top Drivers</span>
          </div>

          {drivers.length === 0 ? (
            <div className="text-xs text-slate-400 py-4">No expense data yet.</div>
          ) : (
            <div className="space-y-2.5">
              {drivers.map((d, idx) => (
                <div key={d.category} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span className="text-[11px] font-bold text-slate-400 w-4">
                        #{idx + 1}
                      </span>
                      <span
                        className="w-2.5 h-2.5 rounded-full"
                        style={{ backgroundColor: d.color }}
                      />
                      <span className="font-semibold text-[#111827] dark:text-white">
                        {d.category}
                      </span>
                      <span
                        className={`text-[10px] px-1.5 py-0.5 rounded-full font-semibold ${
                          d.status_note === 'High Discretionary'
                            ? 'bg-rose-100 text-[#EB5B3C] dark:bg-rose-500/15'
                            : d.status_note === 'Needs Review'
                            ? 'bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300'
                            : d.status_note === 'Essential'
                            ? 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/15 dark:text-[#00D09C]'
                            : 'bg-slate-200/70 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                        }`}
                      >
                        {d.status_note}
                      </span>
                    </div>
                    <div className="text-right tabular-nums">
                      <strong className="text-[#111827] dark:text-white">
                        {formatMoney(d.monthly_amount, currency)}/mo
                      </strong>{' '}
                      <span className="text-[11px] text-slate-500">({d.share_pct}%)</span>
                    </div>
                  </div>
                  <div className="h-1.5 rounded-full bg-[#E5E9F0] dark:bg-[#1E293B] overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-500"
                      style={{
                        width: `${Math.min(100, d.share_pct)}%`,
                        backgroundColor: d.color,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Where to Reduce Spend (Food, Fast Food, etc.) */}
        <div className="fin-subcard p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-xs font-bold text-[#111827] dark:text-white flex items-center gap-1.5">
              <ArrowDownRight className="w-4 h-4 text-[#00B386]" />
              Where You Should Reduce &amp; Save
            </div>
            {scoreData.total_potential_monthly_savings > 0 && (
              <span className="text-[11px] font-bold text-[#00B386] tabular-nums">
                +{formatMoney(scoreData.total_potential_monthly_savings, currency)}/mo potential
              </span>
            )}
          </div>

          {reductions.length === 0 ? (
            <div className="text-xs text-slate-500 dark:text-slate-400 py-3">
              Your discretionary categories (Food, Fast Food, Hotel, Shopping) are currently within
              healthy ratios. Keep tracking uncategorised items to uncover any hidden spend!
            </div>
          ) : (
            <div className="space-y-2.5">
              {reductions.map((r) => (
                <div
                  key={r.category}
                  className="p-3 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] space-y-1"
                >
                  <div className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2 font-bold text-[#111827] dark:text-white">
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ backgroundColor: r.color }}
                      />
                      Reduce {r.category} by {r.recommended_cut_pct}%
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76] dark:text-[#00D09C] text-[11px] font-bold tabular-nums">
                      Save +{formatMoney(r.monthly_savings, currency)}/mo
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                    {formatMoney(r.current_monthly, currency)}/mo ({r.share_pct}%) → Target{' '}
                    <strong className="text-[#111827] dark:text-slate-200">
                      {formatMoney(r.target_monthly, currency)}/mo
                    </strong>
                  </div>
                  <p className="text-[11px] text-slate-600 dark:text-slate-300">{r.action}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* How to Save Money + Insights & Recommendations */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="fin-subcard p-4 space-y-2">
          <div className="text-xs font-bold text-[#5367FF] flex items-center gap-1.5">
            <PiggyBank className="w-4 h-4" />
            How to Save Money
          </div>
          <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
            {saveTips.map((item, i) => (
              <li key={i} className="leading-relaxed">
                • {item}
              </li>
            ))}
          </ul>
        </div>

        <div className="fin-subcard p-4 space-y-2">
          <div className="text-xs font-bold text-[#00B386] flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            AI Expense Insights
          </div>
          <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
            {(scoreData.insights || []).map((item, i) => (
              <li key={i} className="leading-relaxed">
                • {item}
              </li>
            ))}
          </ul>
        </div>

        <div className="fin-subcard p-4 space-y-2">
          <div className="text-xs font-bold text-amber-600 dark:text-amber-400 flex items-center gap-1.5">
            <Lightbulb className="w-4 h-4" />
            Score Boost Plan
          </div>
          <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
            {(scoreData.recommendations || []).map((item, i) => (
              <li key={i} className="leading-relaxed">
                • {item}
              </li>
            ))}
            {scoreData.projected_score > score && (
              <li className="leading-relaxed font-semibold text-[#009E76] dark:text-[#00D09C] flex items-center gap-1 pt-1">
                <TrendingUp className="w-3.5 h-3.5 shrink-0" />
                Following this plan lifts your score from {score} to {scoreData.projected_score}.
              </li>
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}

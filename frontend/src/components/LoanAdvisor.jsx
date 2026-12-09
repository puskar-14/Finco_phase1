import React from 'react';
import {
  BadgeCheck,
  AlertTriangle,
  XCircle,
  PiggyBank,
  TrendingUp,
} from 'lucide-react';
import { formatMoney } from '../utils/format';

export default function LoanAdvisor({
  initialLoanData,
  currency = '$',
}) {
  const loanData = initialLoanData;
  if (!loanData) return null;

  const isEligible = loanData.can_take_loan;
  const isConditional =
    isEligible && (loanData.eligibility_status || '').toLowerCase().includes('conditional');

  return (
    <div className="fin-card p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-base font-bold text-[#111827] dark:text-white flex items-center gap-2">
            <PiggyBank className="w-5 h-5 text-[#5367FF]" />
            Savings-Based Loan Eligibility Advisor
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Uses your monthly money saving data to evaluate borrowing capacity and calculate your
            recommended safe loan amount.
          </p>
        </div>

        <div
          className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-full border text-xs font-bold ${
            !isEligible
              ? 'bg-rose-50 dark:bg-rose-500/15 border-rose-200 dark:border-rose-500/40 text-[#EB5B3C]'
              : isConditional
              ? 'bg-amber-50 dark:bg-amber-500/15 border-amber-200 dark:border-amber-500/40 text-amber-700 dark:text-amber-300'
              : 'bg-[#E5F8F3] dark:bg-[#00B386]/15 border-[#00B386]/30 text-[#009E76] dark:text-[#00D09C]'
          }`}
        >
          {!isEligible ? (
            <XCircle className="w-4 h-4" />
          ) : isConditional ? (
            <AlertTriangle className="w-4 h-4" />
          ) : (
            <BadgeCheck className="w-4 h-4" />
          )}
          {loanData.eligibility_status}
        </div>
      </div>

      {/* Money Saving Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="fin-subcard p-3.5">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium flex items-center justify-between gap-1">
            <span>Monthly Income</span>
            <span className="text-[10px] font-bold text-[#009E76] dark:text-[#00D09C]">
              {loanData.income_source === 'profile' ? 'Profile' : 'Latest'}
            </span>
          </div>
          <div className="text-lg font-extrabold text-[#00B386] tabular-nums mt-0.5">
            {formatMoney(
              loanData.income_source === 'profile'
                ? loanData.monthly_income || 0
                : loanData.latest_month_income || loanData.monthly_income || 0,
              currency
            )}
          </div>
          <div className="text-[10px] text-slate-500 tabular-nums">
            Avg ({loanData.months_count || 1} mo):{' '}
            {formatMoney(loanData.avg_monthly_income ?? loanData.monthly_income ?? 0, currency)}
          </div>
        </div>
        <div className="fin-subcard p-3.5">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">
            Monthly Expenses
          </div>
          <div className="text-lg font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
            {formatMoney(loanData.monthly_expense, currency)}
          </div>
        </div>
        <div className="fin-subcard p-3.5">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">
            Net Free Monthly Savings
          </div>
          <div
            className={`text-lg font-extrabold tabular-nums mt-0.5 ${
              loanData.net_free_savings > 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
            }`}
          >
            {formatMoney(loanData.net_free_savings, currency)}
          </div>
          <div className="text-[10px] text-slate-500">Savings Rate: {loanData.savings_rate}%</div>
        </div>
        <div className="p-3.5 rounded-xl bg-[#EEF0FF] dark:bg-[#5367FF]/15 border border-[#5367FF]/30">
          <div className="text-[11px] text-[#5367FF] dark:text-indigo-300 font-semibold">
            Recommended Safe Loan
          </div>
          <div className="text-xl font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
            {formatMoney(loanData.recommended_loan_amount, currency)}
          </div>
          <div className="text-[10px] text-[#5367FF] dark:text-indigo-300 font-semibold tabular-nums">
            Safe EMI: {formatMoney(loanData.safe_monthly_emi, currency)}/mo
          </div>
        </div>
        <div className="fin-subcard p-3.5">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">
            Max Stretch Capacity
          </div>
          <div className="text-lg font-extrabold text-amber-600 dark:text-amber-400 tabular-nums mt-0.5">
            {formatMoney(loanData.max_loan_amount, currency)}
          </div>
          <div className="text-[10px] text-slate-500 tabular-nums">
            Max EMI: {formatMoney(loanData.max_monthly_emi, currency)}/mo
          </div>
        </div>
      </div>

      {/* Verdict Reason */}
      <div className="fin-subcard p-4 space-y-1.5 text-xs">
        <p className="text-[#111827] dark:text-slate-200 leading-relaxed font-medium">
          {loanData.reason}
        </p>
        {loanData.boost_tip && (
          <p className="text-[#009E76] dark:text-[#00D09C] flex items-center gap-1.5 pt-1 font-semibold">
            <TrendingUp className="w-3.5 h-3.5 shrink-0" />
            <span>{loanData.boost_tip}</span>
          </p>
        )}
      </div>

      {/* Tenure Comparison Table */}
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse text-xs">
          <thead>
            <tr className="border-b border-[#E5E9F0] dark:border-[#1E293B] text-[11px] uppercase text-slate-500 dark:text-slate-400 font-semibold">
              <th className="py-2.5 px-3">Tenure</th>
              <th className="py-2.5 px-3">Recommended Safe Loan</th>
              <th className="py-2.5 px-3">Safe Monthly EMI</th>
              <th className="py-2.5 px-3">Total Interest ({loanData.annual_interest_rate}%)</th>
              <th className="py-2.5 px-3">Savings Left After EMI</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#F1F5F9] dark:divide-[#1E293B] tabular-nums">
            {(loanData.tenure_options || []).map((opt) => (
              <tr
                key={opt.tenure_months}
                className={
                  opt.tenure_months === loanData.tenure_months
                    ? 'bg-[#EEF0FF]/70 dark:bg-[#5367FF]/10 text-[#111827] dark:text-white font-semibold'
                    : 'text-slate-600 dark:text-slate-300'
                }
              >
                <td className="py-2.5 px-3 font-semibold">{opt.tenure_months} Months</td>
                <td className="py-2.5 px-3 font-bold text-[#00B386]">
                  {formatMoney(opt.recommended_loan_amount, currency)}
                </td>
                <td className="py-2.5 px-3">{formatMoney(opt.monthly_emi, currency)}/mo</td>
                <td className="py-2.5 px-3 text-slate-500 dark:text-slate-400">
                  {formatMoney(opt.total_interest, currency)}
                </td>
                <td className="py-2.5 px-3 text-[#5367FF] font-semibold">
                  {formatMoney(opt.post_emi_monthly_savings, currency)}/mo
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

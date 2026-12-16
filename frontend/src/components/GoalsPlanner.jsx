import React, { useCallback, useEffect, useState } from 'react';
import QRCode from 'qrcode';
import {
  AlertTriangle,
  ArrowDownCircle,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CreditCard,
  ExternalLink,
  Lock,
  PiggyBank,
  PlusCircle,
  QrCode,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  Unlock,
  Wallet,
} from 'lucide-react';
import { api } from '../api';
import { playCoinDrop } from '../utils/sound';
import { formatMoney } from '../utils/format';

function loadRazorpayScript() {
  if (typeof window === 'undefined') return Promise.resolve(false);
  if (window.Razorpay) return Promise.resolve(true);
  return new Promise((resolve) => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

const QUICK_GOALS = [
  { label: 'Yearly Savings Goal', target: 120000, period_type: 'yearly', duration_months: 12 },
  { label: 'Monthly Mini Goal', target: 5000, period_type: 'monthly', duration_months: 1 },
  { label: 'Emergency Reserve', target: 60000, period_type: 'custom', duration_months: 6 },
  { label: 'Vacation / Trip', target: 45000, period_type: 'quarterly', duration_months: 3 },
];

const PERIOD_OPTIONS = [
  { id: 'monthly', label: 'Monthly', months: 1, hint: '1 month' },
  { id: 'quarterly', label: 'Quarterly', months: 3, hint: '3 months' },
  { id: 'yearly', label: 'Yearly', months: 12, hint: '12 months' },
  { id: 'custom', label: 'Custom', months: 6, hint: 'Pick months / date' },
];

function statusStyle(status) {
  switch (status) {
    case 'Goal Reached':
    case 'Comfortable Fit':
      return 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]';
    case 'Tight but Achievable':
      return 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300';
    default:
      return 'bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300';
  }
}

function ledgerLabel(entryType) {
  switch (entryType) {
    case 'auto_deduct':
      return { text: 'Auto-Deducted', badge: 'bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300' };
    case 'emergency_withdraw':
      return { text: 'Emergency Withdraw', badge: 'bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300' };
    case 'goal_collect':
      return { text: 'Goal Collected', badge: 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]' };
    default:
      return { text: 'Piggybank Deposit', badge: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300' };
  }
}

export default function GoalsPlanner({ currency = '$' }) {
  const [goalsData, setGoalsData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [banner, setBanner] = useState('');

  // Form state
  const [title, setTitle] = useState('Yearly Savings Goal');
  const [targetAmount, setTargetAmount] = useState('120000');
  const [initialDeposit, setInitialDeposit] = useState('0');
  const [periodType, setPeriodType] = useState('yearly');
  const [durationMonths, setDurationMonths] = useState('12');
  const [targetDate, setTargetDate] = useState('');
  const [fundingMode, setFundingMode] = useState('auto_deduct');
  const [deductionDay, setDeductionDay] = useState('5');
  const [autoDeductAmount, setAutoDeductAmount] = useState('');
  const [autoDeductAuthorized, setAutoDeductAuthorized] = useState(false);
  const [deductFirstNow, setDeductFirstNow] = useState(false);
  const [lockPolicy, setLockPolicy] = useState('emergency_flexible');

  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Per-goal card interactive states
  const [depositInputs, setDepositInputs] = useState({});
  const [withdrawInputs, setWithdrawInputs] = useState({});
  const [emergencyNotes, setEmergencyNotes] = useState({});
  const [expandedGoals, setExpandedGoals] = useState({});
  const [busyGoalId, setBusyGoalId] = useState(null);
  const [upiPanels, setUpiPanels] = useState({}); // { [goalId]: { open, amount, upiUri, qrDataUrl, utr } }

  const loadGoals = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getGoals({ currency });
      setGoalsData(data);
      if (data.auto_deducted_events?.length) {
        const summaryText = data.auto_deducted_events
          .map((ev) => `${ev.title} (+${formatMoney(ev.amount, currency)})`)
          .join(', ');
        setBanner(`Scheduled monthly auto-deduction completed for: ${summaryText}`);
      }
    } catch (err) {
      setError(err.message || 'Failed to load goals');
    } finally {
      setLoading(false);
    }
  }, [currency]);

  useEffect(() => {
    loadGoals();
  }, [loadGoals]);

  // Live goal breakdown preview whenever builder inputs change
  useEffect(() => {
    const tgt = Number(targetAmount);
    if (!tgt || tgt <= 0) {
      setPreview(null);
      return;
    }
    const timer = setTimeout(async () => {
      setPreviewLoading(true);
      try {
        const res = await api.previewGoal({
          title: title.trim() || 'Savings Goal',
          target_amount: tgt,
          current_amount: Math.max(0, Number(initialDeposit) || 0),
          period_type: periodType,
          duration_months: durationMonths ? Math.max(1, Number(durationMonths)) : null,
          target_date: targetDate || null,
          funding_mode: fundingMode,
          deduction_day: fundingMode === 'auto_deduct' ? Number(deductionDay) || 5 : null,
          auto_deduct_amount:
            fundingMode === 'auto_deduct' && autoDeductAmount !== ''
              ? Number(autoDeductAmount)
              : null,
          lock_policy: lockPolicy,
          currency,
        });
        setPreview(res);
      } catch {
        // ignore transient preview validation errors
      } finally {
        setPreviewLoading(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [
    title,
    targetAmount,
    initialDeposit,
    periodType,
    durationMonths,
    targetDate,
    fundingMode,
    deductionDay,
    autoDeductAmount,
    lockPolicy,
    currency,
  ]);

  function handlePeriodSelect(opt) {
    setPeriodType(opt.id);
    if (opt.id !== 'custom') {
      setDurationMonths(String(opt.months));
      setTargetDate('');
    }
  }

  function applyQuickTemplate(tpl) {
    setTitle(tpl.label);
    setTargetAmount(String(tpl.target));
    setPeriodType(tpl.period_type);
    setDurationMonths(String(tpl.duration_months));
    setTargetDate('');
  }

  async function handleCreateGoal(e) {
    e.preventDefault();
    setError('');
    setBanner('');

    const tgt = Number(targetAmount);
    if (!title.trim()) {
      setError('Please enter a goal name.');
      return;
    }
    if (!tgt || tgt <= 0) {
      setError('Target amount must be greater than 0.');
      return;
    }
    if (fundingMode === 'auto_deduct' && !autoDeductAuthorized) {
      setError(
        'Please grant account auto-deduction access below or switch Contribution Mode to Piggybank.'
      );
      return;
    }

    setSubmitting(true);
    try {
      const created = await api.createGoal({
        title: title.trim(),
        target_amount: tgt,
        current_amount: Math.max(0, Number(initialDeposit) || 0),
        period_type: periodType,
        duration_months: durationMonths ? Math.max(1, Number(durationMonths)) : null,
        target_date: targetDate || null,
        funding_mode: fundingMode,
        deduction_day: fundingMode === 'auto_deduct' ? Number(deductionDay) || 5 : null,
        auto_deduct_amount:
          fundingMode === 'auto_deduct' && autoDeductAmount !== ''
            ? Number(autoDeductAmount)
            : null,
        auto_deduct_authorized: fundingMode === 'auto_deduct' ? autoDeductAuthorized : false,
        deduct_first_installment_now:
          fundingMode === 'auto_deduct' ? deductFirstNow : false,
        lock_policy: lockPolicy,
        currency,
      });
      setBanner(
        `Created goal "${created.title}" (${formatMoney(created.target_amount, currency)}) with ${
          created.funding_mode === 'auto_deduct'
            ? `monthly auto-deduct on day ${created.deduction_day}`
            : 'Piggybank manual top-ups'
        }.`
      );
      setInitialDeposit('0');
      setAutoDeductAmount('');
      setDeductFirstNow(false);
      await loadGoals();
      setExpandedGoals((prev) => ({ ...prev, [created.id]: true }));
    } catch (err) {
      setError(err.message || 'Could not create goal');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleTriggerAutoDeduct(goalId) {
    setBusyGoalId(goalId);
    setError('');
    try {
      const updated = await api.triggerGoalAutoDeduct(goalId, currency);
      setBanner(
        `Scheduled installment processed for "${updated.title}". Current saved: ${formatMoney(
          updated.current_amount,
          currency
        )}.`
      );
      await loadGoals();
    } catch (err) {
      setError(err.message || 'Auto-deduct failed');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleWithdraw(goal, withdrawAll = false) {
    const raw = withdrawInputs[goal.id];
    const amt = withdrawAll ? goal.current_amount : Number(raw);
    if (!withdrawAll && (!amt || amt <= 0)) {
      setError('Enter a withdrawal amount or click Take All.');
      return;
    }
    setBusyGoalId(goal.id);
    setError('');
    try {
      await api.withdrawGoal(
        goal.id,
        {
          amount: withdrawAll ? null : amt,
          withdraw_all: withdrawAll,
          reason:
            emergencyNotes[goal.id] ||
            (withdrawAll && goal.current_amount >= goal.target_amount
              ? 'Goal completed — collected full funds'
              : 'Emergency withdrawal'),
        },
        currency
      );
      setWithdrawInputs((prev) => ({ ...prev, [goal.id]: '' }));
      setEmergencyNotes((prev) => ({ ...prev, [goal.id]: '' }));
      setBanner(
        withdrawAll
          ? `Collected all ${formatMoney(goal.current_amount, currency)} from "${goal.title}".`
          : `Withdrew ${formatMoney(amt, currency)} from "${goal.title}".`
      );
      await loadGoals();
    } catch (err) {
      setError(err.message || 'Withdrawal blocked');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleCompleteGoal(goal) {
    const remaining = Math.max(0, Number(goal.breakdown?.remaining_amount ?? goal.target_amount - goal.current_amount));
    if (remaining > 0) {
      await handleGenerateUpiQr(goal, remaining);
      return;
    }
    setBusyGoalId(goal.id);
    setError('');
    try {
      await api.completeGoal(goal.id, currency);
      setBanner(`Goal "${goal.title}" completed (100% covered)!`);
      await loadGoals();
    } catch (err) {
      setError(err.message || 'Could not complete goal');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleDelete(goalId) {
    setBusyGoalId(goalId);
    setError('');
    try {
      await api.deleteGoal(goalId);
      setBanner('Goal deleted.');
      await loadGoals();
    } catch (err) {
      setError(err.message || 'Cannot delete goal');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleGenerateUpiQr(goal, amountOverride = null) {
    const rawAmt = Number(
      amountOverride !== null
        ? amountOverride
        : depositInputs[goal.id] ||
            upiPanels[goal.id]?.amount ||
            goal.breakdown?.planned_monthly_contribution ||
            500
    );
    if (!rawAmt || rawAmt <= 0) {
      setError('Enter a valid amount greater than 0 to generate payment QR.');
      return;
    }
    if (amountOverride !== null) {
      setDepositInputs((prev) => ({ ...prev, [goal.id]: String(rawAmt) }));
    }
    setBusyGoalId(goal.id);
    setError('');
    try {
      const linkData = await api.createGoalUpiLink(goal.id, { amount: rawAmt });
      const qrDataUrl = await QRCode.toDataURL(linkData.upi_uri, {
        width: 220,
        margin: 1,
        color: { dark: '#0F172A', light: '#FFFFFF' },
      });
      setUpiPanels((prev) => ({
        ...prev,
        [goal.id]: {
          open: true,
          amount: String(linkData.amount),
          upiUri: linkData.upi_uri,
          upiId: linkData.upi_id,
          qrDataUrl,
          utr: prev[goal.id]?.utr || '',
        },
      }));
    } catch (err) {
      setError(err.message || 'Could not generate UPI QR');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleConfirmUpiPayment(goal) {
    const panel = upiPanels[goal.id];
    const amt = Number(panel?.amount || 0);
    const utr = (panel?.utr || '').trim();
    if (!amt || amt <= 0) {
      setError('Enter a valid paid UPI amount.');
      return;
    }
    if (utr.length < 6) {
      setError('Enter your UPI Reference / 12-digit UTR number to verify & credit.');
      return;
    }
    setBusyGoalId(goal.id);
    setError('');
    try {
      await api.confirmGoalUpiPayment(
        goal.id,
        { amount: amt, utr, note: `UPI QR transfer (UTR: ${utr})` },
        currency
      );
      setDepositInputs((prev) => ({ ...prev, [goal.id]: '' }));
      setUpiPanels((prev) => ({
        ...prev,
        [goal.id]: { ...prev[goal.id], open: false, utr: '' },
      }));
      setBanner(
        `Submitted ${formatMoney(amt, currency)} (UTR: ${utr}) for Admin verification on "${goal.title}". Balance updates once Admin approves.`
      );
      playCoinDrop();
      await loadGoals();
    } catch (err) {
      setError(err.message || 'Could not confirm UPI payment');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleRazorpayOneTimePay(goal) {
    const amt = Number(
      depositInputs[goal.id] || goal.breakdown?.planned_monthly_contribution || 500
    );
    if (!amt || amt <= 0) {
      setError('Enter an amount to pay via Razorpay.');
      return;
    }
    setBusyGoalId(goal.id);
    setError('');
    try {
      const order = await api.createRazorpayOrder(goal.id, { amount: amt });
      const loaded = await loadRazorpayScript();
      if (!loaded || !window.Razorpay) {
        setError('Could not load Razorpay Checkout script (check internet connection).');
        return;
      }
      const rzp = new window.Razorpay({
        key: order.key_id,
        amount: order.amount_paise,
        currency: order.currency || 'INR',
        name: 'Finco Goal Vault',
        description: `Deposit into ${goal.title}`,
        order_id: order.order_id,
        handler: async (response) => {
          try {
            await api.verifyRazorpayPayment(
              goal.id,
              {
                razorpay_order_id: response.razorpay_order_id,
                razorpay_payment_id: response.razorpay_payment_id,
                razorpay_signature: response.razorpay_signature,
                amount: order.amount,
              },
              currency
            );
            setBanner(
              `Razorpay payment verified! +${formatMoney(order.amount, currency)} credited to "${goal.title}".`
            );
            await loadGoals();
          } catch (verErr) {
            setError(verErr.message || 'Payment signature verification failed');
          }
        },
        theme: { color: '#00B386' },
      });
      rzp.open();
    } catch (err) {
      setError(err.message || 'Razorpay checkout failed');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleSetupRazorpayMandate(goal) {
    setBusyGoalId(goal.id);
    setError('');
    try {
      const mandate = await api.createRazorpayMandate(goal.id, {
        monthly_amount: goal.auto_deduct_amount || goal.breakdown?.planned_monthly_contribution || 500,
        total_count: goal.duration_months || 12,
      });
      const loaded = await loadRazorpayScript();
      if (loaded && window.Razorpay) {
        const rzp = new window.Razorpay({
          key: mandate.key_id,
          subscription_id: mandate.subscription_id,
          name: 'Finco UPI AutoPay Mandate',
          description: `Monthly ₹${mandate.monthly_amount} for ${goal.title}`,
          handler: async (response) => {
            try {
              await api.verifyRazorpayPayment(
                goal.id,
                {
                  razorpay_subscription_id: response.razorpay_subscription_id,
                  razorpay_payment_id: response.razorpay_payment_id,
                  razorpay_signature: response.razorpay_signature,
                  amount: mandate.monthly_amount,
                },
                currency
              );
              setBanner(
                `Real UPI AutoPay Mandate active (${mandate.subscription_id})! First installment credited.`
              );
              await loadGoals();
            } catch (verErr) {
              setError(verErr.message || 'Mandate verification failed');
            }
          },
          theme: { color: '#5367FF' },
        });
        rzp.open();
      } else if (mandate.short_url) {
        setBanner(`Razorpay Mandate created (${mandate.subscription_id}). Complete approval at: ${mandate.short_url}`);
        await loadGoals();
      }
    } catch (err) {
      setError(err.message || 'Failed to create UPI AutoPay mandate');
    } finally {
      setBusyGoalId(null);
    }
  }

  async function handleCancelMandate(goal) {
    setBusyGoalId(goal.id);
    setError('');
    try {
      await api.cancelRazorpayMandate(goal.id, {}, currency);
      setBanner(`Cancelled Razorpay AutoPay mandate for "${goal.title}".`);
      await loadGoals();
    } catch (err) {
      setError(err.message || 'Could not cancel mandate');
    } finally {
      setBusyGoalId(null);
    }
  }

  const summary = goalsData?.summary || {};
  const goals = goalsData?.goals || [];

  return (
    <div className="space-y-6">
      {/* Header Summary Strip */}
      <div className="fin-card p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[#F1F5F9] dark:divide-[#1E293B] gap-4 sm:gap-0">
        <div className="sm:pr-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Total Saved Across Goals
          </div>
          <div className="text-2xl font-extrabold text-[#00B386] tabular-nums mt-1">
            {formatMoney(summary.total_saved_in_goals ?? 0, currency)}
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            Target pool {formatMoney(summary.total_target_amount ?? 0, currency)}
          </div>
        </div>

        <div className="pt-3 sm:pt-0 sm:px-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Active / Completed Goals
          </div>
          <div className="text-2xl font-extrabold text-[#111827] dark:text-white tabular-nums mt-1">
            {summary.active_goals ?? 0}{' '}
            <span className="text-sm font-semibold text-slate-400">
              / {summary.completed_goals ?? 0} done
            </span>
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
            Yearly, quarterly, monthly &amp; custom vaults
          </div>
        </div>

        <div className="pt-3 sm:pt-0 sm:px-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Monthly Goal Commitment
          </div>
          <div className="text-2xl font-extrabold text-[#5367FF] tabular-nums mt-1">
            {formatMoney(summary.monthly_goal_commitment ?? 0, currency)}
            <span className="text-xs font-semibold text-slate-400">/mo</span>
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            Based on current monthly pace
          </div>
        </div>

        <div className="pt-3 sm:pt-0 sm:pl-5">
          <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Free Cashflow After Goals
          </div>
          <div
            className={`text-2xl font-extrabold tabular-nums mt-1 ${
              (summary.remaining_free_savings ?? 0) >= 0 ? 'text-[#00B386]' : 'text-[#EB5B3C]'
            }`}
          >
            {formatMoney(summary.remaining_free_savings ?? 0, currency)}
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            Net savings {formatMoney(summary.net_free_savings ?? 0, currency)}/mo
          </div>
        </div>
      </div>

      {/* Notifications */}
      {banner && (
        <div className="px-4 py-3 rounded-xl bg-[#E5F8F3] dark:bg-[#00B386]/15 border border-[#00B386]/30 text-xs font-medium text-[#008C69] dark:text-[#00D09C] flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {banner}
          </span>
          <button type="button" onClick={() => setBanner('')} className="underline text-[11px]">
            Dismiss
          </button>
        </div>
      )}
      {error && (
        <div className="px-4 py-3 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-xs font-medium text-rose-700 dark:text-rose-300 flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            {error}
          </span>
          <button type="button" onClick={() => setError('')} className="underline text-[11px]">
            Dismiss
          </button>
        </div>
      )}

      {/* Goal Builder + Live Breakdown */}
      <div className="fin-card p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#111827] dark:text-white flex items-center gap-2">
              <Target className="w-5 h-5 text-[#00B386]" />
              Create Savings Goal &amp; Breakdown
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Set a yearly, quarterly, monthly, or custom goal — get an instant savings &amp;
              expense-cut breakdown with Auto-Deduct or Piggybank + Lock protection.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {QUICK_GOALS.map((tpl) => (
              <button
                key={tpl.label}
                type="button"
                onClick={() => applyQuickTemplate(tpl)}
                className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-[#F1F5F9] dark:bg-[#0E141F] text-slate-700 dark:text-slate-300 hover:bg-[#E5F8F3] hover:text-[#009E76] dark:hover:bg-[#00B386]/20 transition"
              >
                + {tpl.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleCreateGoal} className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left 7 cols: Configuration */}
          <div className="lg:col-span-7 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="sm:col-span-2">
                <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                  Goal Name
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Yearly Bike Fund, Laptop, Emergency Vault"
                  className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-medium"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                  Target Amount ({currency})
                </label>
                <input
                  type="number"
                  min="1"
                  step="any"
                  value={targetAmount}
                  onChange={(e) => setTargetAmount(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-bold tabular-nums"
                />
              </div>
            </div>

            {/* Period / Horizon */}
            <div className="space-y-2">
              <label className="block text-[11px] font-semibold text-slate-500">
                Goal Horizon / Frequency
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {PERIOD_OPTIONS.map((opt) => {
                  const active = periodType === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => handlePeriodSelect(opt)}
                      className={`p-2.5 rounded-xl border text-left transition ${
                        active
                          ? 'border-[#00B386] bg-[#E5F8F3]/60 dark:bg-[#00B386]/15'
                          : 'border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0E141F]'
                      }`}
                    >
                      <div className="text-xs font-bold text-[#111827] dark:text-white">
                        {opt.label}
                      </div>
                      <div className="text-[10px] text-slate-500 dark:text-slate-400">
                        {opt.hint}
                      </div>
                    </button>
                  );
                })}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Duration (Months)
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="240"
                    value={durationMonths}
                    onChange={(e) => {
                      setDurationMonths(e.target.value);
                      setPeriodType('custom');
                    }}
                    className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-semibold tabular-nums"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Target Date (Optional)
                  </label>
                  <input
                    type="date"
                    value={targetDate}
                    onChange={(e) => setTargetDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-semibold"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Initial Deposit ({currency})
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={initialDeposit}
                    onChange={(e) => setInitialDeposit(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-semibold tabular-nums"
                  />
                </div>
              </div>
            </div>

            {/* Funding Mode: Auto-Deduct vs Piggybank */}
            <div className="space-y-2">
              <label className="block text-[11px] font-semibold text-slate-500">
                How Will You Fund This Goal?
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => setFundingMode('auto_deduct')}
                  className={`p-3 rounded-xl border text-left transition ${
                    fundingMode === 'auto_deduct'
                      ? 'border-[#5367FF] bg-[#EEF0FF]/70 dark:bg-[#5367FF]/15'
                      : 'border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0E141F]'
                  }`}
                >
                  <div className="flex items-center gap-2 text-xs font-bold text-[#111827] dark:text-white">
                    <CalendarClock className="w-4 h-4 text-[#5367FF]" />
                    Auto-Deduct Every Month
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
                    Grant consent to auto-deduct on a chosen day of every month until covered.
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => setFundingMode('piggybank')}
                  className={`p-3 rounded-xl border text-left transition ${
                    fundingMode === 'piggybank'
                      ? 'border-[#00B386] bg-[#E5F8F3]/70 dark:bg-[#00B386]/15'
                      : 'border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0E141F]'
                  }`}
                >
                  <div className="flex items-center gap-2 text-xs font-bold text-[#111827] dark:text-white">
                    <PiggyBank className="w-4 h-4 text-[#00B386]" />
                    Piggybank (Add Anytime)
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
                    Behaves like a piggybank — manually add funds whenever you want.
                  </div>
                </button>
              </div>

              {/* Account Auto-Deduct Consent & Schedule */}
              {fundingMode === 'auto_deduct' && (
                <div className="p-3.5 rounded-xl bg-[#EEF0FF]/60 dark:bg-[#5367FF]/10 border border-[#5367FF]/30 space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">
                        Deduct on Day of Every Month (1–28)
                      </label>
                      <select
                        value={deductionDay}
                        onChange={(e) => setDeductionDay(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl bg-white dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-semibold"
                      >
                        {Array.from({ length: 28 }, (_, i) => i + 1).map((d) => (
                          <option key={d} value={d}>
                            Day {d} of every month
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">
                        Monthly Auto-Deduct Amount ({currency})
                      </label>
                      <input
                        type="number"
                        min="0"
                        step="any"
                        value={autoDeductAmount}
                        onChange={(e) => setAutoDeductAmount(e.target.value)}
                        placeholder={
                          preview?.monthly_required
                            ? `Auto: ${formatMoney(preview.monthly_required, currency)}/mo`
                            : 'Auto calculated'
                        }
                        className="w-full px-3 py-2 rounded-xl bg-white dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs font-semibold tabular-nums"
                      />
                    </div>
                  </div>

                  <label className="flex items-start gap-2.5 cursor-pointer text-xs">
                    <input
                      type="checkbox"
                      checked={autoDeductAuthorized}
                      onChange={(e) => setAutoDeductAuthorized(e.target.checked)}
                      className="mt-0.5 rounded accent-[#5367FF]"
                    />
                    <span className="text-slate-700 dark:text-slate-200 leading-relaxed">
                      <strong>Authorize Complete Monthly Access:</strong> Allow FinAI to
                      automatically deduct{' '}
                      <span className="font-bold text-[#5367FF] tabular-nums">
                        {formatMoney(
                          preview?.planned_monthly_contribution ?? 0,
                          currency
                        )}
                      </span>{' '}
                      from your account on <strong>day {deductionDay}</strong> of every month
                      until the full goal target is covered.
                    </span>
                  </label>

                  <label className="flex items-center gap-2 cursor-pointer text-[11px] text-slate-600 dark:text-slate-300">
                    <input
                      type="checkbox"
                      checked={deductFirstNow}
                      onChange={(e) => setDeductFirstNow(e.target.checked)}
                      className="rounded accent-[#5367FF]"
                    />
                    Deduct the 1st monthly installment immediately upon creating this goal
                  </label>
                </div>
              )}
            </div>

            {/* Lock & Emergency Withdrawal Policy */}
            <div className="space-y-2">
              <label className="block text-[11px] font-semibold text-slate-500">
                Withdrawal &amp; Lock Rule
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => setLockPolicy('emergency_flexible')}
                  className={`p-3 rounded-xl border text-left transition ${
                    lockPolicy === 'emergency_flexible'
                      ? 'border-[#00B386] bg-[#E5F8F3]/70 dark:bg-[#00B386]/15'
                      : 'border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0E141F]'
                  }`}
                >
                  <div className="flex items-center gap-2 text-xs font-bold text-[#111827] dark:text-white">
                    <ShieldAlert className="w-4 h-4 text-[#00B386]" />
                    Emergency Flexible
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
                    In case of emergency, you can partially or completely take all collected money anytime.
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => setLockPolicy('locked')}
                  className={`p-3 rounded-xl border text-left transition ${
                    lockPolicy === 'locked'
                      ? 'border-amber-500 bg-amber-50/80 dark:bg-amber-500/15'
                      : 'border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0E141F]'
                  }`}
                >
                  <div className="flex items-center gap-2 text-xs font-bold text-[#111827] dark:text-white">
                    <Lock className="w-4 h-4 text-amber-500" />
                    Locked Until Target Reached
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
                    Strict lock: You cannot collect any money until 100% of the target amount is collected.
                  </div>
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full sm:w-auto px-5 py-2.5 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold inline-flex items-center justify-center gap-2 transition disabled:opacity-50"
            >
              <PlusCircle className="w-4 h-4" />
              {submitting ? 'Creating Goal...' : 'Create Savings Goal'}
            </button>
          </div>

          {/* Right 5 cols: Live Breakdown Card */}
          <div className="lg:col-span-5">
            <div className="fin-subcard p-5 space-y-4 h-full">
              <div className="flex items-center justify-between gap-2">
                <div className="text-xs font-bold text-[#111827] dark:text-white flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-[#00B386]" />
                  Live Goal Breakdown
                </div>
                {preview && (
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${statusStyle(
                      preview.affordability_status
                    )}`}
                  >
                    {preview.affordability_status}
                  </span>
                )}
              </div>

              {previewLoading && !preview && (
                <div className="text-xs text-slate-400">Calculating savings breakdown...</div>
              )}

              {preview ? (
                <>
                  <div className="grid grid-cols-3 gap-2">
                    <div className="p-2.5 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B]">
                      <div className="text-[10px] text-slate-500">Per Month</div>
                      <div className="text-sm font-extrabold text-[#5367FF] tabular-nums mt-0.5">
                        {formatMoney(preview.planned_monthly_contribution, currency)}
                      </div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B]">
                      <div className="text-[10px] text-slate-500">Per Week</div>
                      <div className="text-sm font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
                        {formatMoney(preview.weekly_required, currency)}
                      </div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B]">
                      <div className="text-[10px] text-slate-500">Per Day</div>
                      <div className="text-sm font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
                        {formatMoney(preview.daily_required, currency)}
                      </div>
                    </div>
                  </div>

                  <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                    {preview.summary}
                  </p>

                  <div className="text-[11px] text-slate-500 dark:text-slate-400 space-y-1 bg-white dark:bg-[#121823] p-3 rounded-xl border border-[#E5E9F0] dark:border-[#1E293B]">
                    <div>• {preview.funding_summary}</div>
                    <div>• {preview.lock_summary}</div>
                    <div className="tabular-nums">
                      • Horizon: <strong>{preview.effective_months} month(s)</strong> (Est.{' '}
                      {preview.estimated_months_to_finish} mo at current contribution)
                    </div>
                  </div>

                  {/* Expense Cut Suggestions if budget is short */}
                  {preview.expense_limits?.length > 0 && (
                    <div className="p-3 rounded-xl bg-amber-50/70 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 space-y-2">
                      <div className="text-[11px] font-bold text-amber-800 dark:text-amber-300">
                        How to Fund This Goal (Expense Cut Breakdown • +{formatMoney(preview.total_planned_monthly_saved, currency)}/mo)
                      </div>
                      <div className="space-y-1.5">
                        {preview.expense_limits.map((lim) => (
                          <div
                            key={lim.category}
                            className="flex items-center justify-between text-[11px] bg-white/80 dark:bg-[#121823] px-2.5 py-1.5 rounded-lg"
                          >
                            <span className="font-semibold text-[#111827] dark:text-white">
                              Limit {lim.category} by -{lim.limit_pct}%
                            </span>
                            <span className="font-bold text-[#00B386] tabular-nums">
                              Save +{formatMoney(lim.monthly_saved, currency)}/mo
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Milestones */}
                  {preview.milestones?.length > 0 && (
                    <div>
                      <div className="text-[11px] font-semibold text-slate-500 mb-1.5">
                        Projected Milestone Path
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {preview.milestones.slice(0, 6).map((m) => (
                          <span
                            key={m.month_index}
                            className="px-2 py-1 rounded-lg bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-[10px] font-semibold tabular-nums"
                          >
                            {m.label}: {formatMoney(m.cumulative_amount, currency)} ({m.progress_pct}%)
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="text-xs text-slate-400">
                  Enter a target amount to view your personalized savings breakdown.
                </div>
              )}
            </div>
          </div>
        </form>
      </div>

      {/* Saved Goals List */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#111827] dark:text-white">
            Your Goals &amp; Vaults ({goals.length})
          </h3>
          <button
            type="button"
            onClick={loadGoals}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] hover:border-[#00B386] transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        {loading && goals.length === 0 ? (
          <div className="fin-card p-6 text-xs text-slate-500">Loading your financial goals...</div>
        ) : goals.length === 0 ? (
          <div className="fin-card p-8 text-center text-xs text-slate-500 dark:text-slate-400">
            No goals yet. Use the Goal Builder above to set a Yearly, Quarterly, Monthly, or
            Custom savings goal.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {goals.map((goal) => {
              const bd = goal.breakdown || {};
              const isLocked = goal.lock_policy === 'locked' && goal.current_amount < goal.target_amount;
              const isCovered = goal.current_amount >= goal.target_amount;
              const isExpanded = Boolean(expandedGoals[goal.id]);
              const isBusy = busyGoalId === goal.id;

              return (
                <div key={goal.id} className="fin-card p-5 space-y-4 flex flex-col justify-between">
                  <div className="space-y-3">
                    {/* Card Top Header */}
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h4 className="text-sm font-extrabold text-[#111827] dark:text-white">
                          {goal.title}
                        </h4>
                        <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                            {goal.period_type} • {goal.duration_months}m
                          </span>

                          {goal.funding_mode === 'auto_deduct' ? (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300">
                              <CalendarClock className="w-3 h-3" />
                              Auto-Deduct Day {goal.deduction_day}
                              {goal.auto_deduct_authorized ? ' (Authorized)' : ''}
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]">
                              <PiggyBank className="w-3 h-3" />
                              Piggybank
                            </span>
                          )}

                          {goal.lock_policy === 'locked' ? (
                            isCovered ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]">
                                <Unlock className="w-3 h-3" />
                                Unlocked (100% Covered)
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300">
                                <Lock className="w-3 h-3" />
                                Locked Vault
                              </span>
                            )
                          ) : (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-sky-100 text-sky-700 dark:bg-sky-500/20 dark:text-sky-300">
                              <ShieldCheck className="w-3 h-3" />
                              Emergency Flexible
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-1 shrink-0">
                        {goal.status === 'active' && !isCovered && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => handleCompleteGoal(goal)}
                            title="Complete goal (cover remaining amount to 100%)"
                            className="px-2 py-1 rounded-lg bg-[#E5F8F3] dark:bg-[#00B386]/20 text-[#009E76] dark:text-[#00D09C] hover:bg-[#00B386] hover:text-white text-[10px] font-bold inline-flex items-center gap-1 transition disabled:opacity-40"
                          >
                            <CheckCircle2 className="w-3 h-3" />
                            Complete
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleDelete(goal.id)}
                          title="Delete goal"
                          className="p-1.5 rounded-lg text-slate-400 hover:text-rose-500 disabled:opacity-30 transition"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>

                    {/* Progress Section */}
                    <div className="space-y-1.5">
                      <div className="flex items-baseline justify-between text-xs tabular-nums">
                        <span className="font-extrabold text-[#111827] dark:text-white text-base">
                          {formatMoney(goal.current_amount, currency)}{' '}
                          <span className="text-xs font-medium text-slate-500">
                            of {formatMoney(goal.target_amount, currency)}
                          </span>
                        </span>
                        <span className="font-bold text-[#00B386]">
                          {bd.progress_pct ?? 0}%
                        </span>
                      </div>
                      <div className="w-full h-2.5 rounded-full bg-slate-100 dark:bg-[#0B0F17] overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all duration-300 ${
                            isCovered ? 'bg-[#00B386]' : 'bg-gradient-to-r from-[#5367FF] to-[#00B386]'
                          }`}
                          style={{ width: `${Math.min(100, bd.progress_pct ?? 0)}%` }}
                        />
                      </div>
                      <div className="flex flex-wrap items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                        <span>
                          {goal.status === 'collected'
                            ? 'Collected & completed'
                            : isCovered
                            ? 'Target 100% covered!'
                            : `Remaining: ${formatMoney(bd.remaining_amount ?? 0, currency)} • Need ${formatMoney(
                                bd.planned_monthly_contribution ?? 0,
                                currency
                              )}/mo`}
                        </span>
                        {goal.next_deduction_date && goal.status === 'active' && (
                          <span>Next auto-deduct: {goal.next_deduction_date}</span>
                        )}
                      </div>
                    </div>

                    {/* Add Funds / Trigger Auto-Deduct */}
                    {goal.status !== 'collected' && !isCovered && (
                      <div className="fin-subcard p-3 space-y-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <input
                            type="number"
                            min="1"
                            step="any"
                            value={depositInputs[goal.id] || ''}
                            onChange={(e) =>
                              setDepositInputs((prev) => ({ ...prev, [goal.id]: e.target.value }))
                            }
                            placeholder={`Add money (${currency})`}
                            className="flex-1 min-w-[120px] px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-xs tabular-nums"
                          />
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => handleGenerateUpiQr(goal)}
                            className="px-3 py-1.5 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold inline-flex items-center gap-1 disabled:opacity-50"
                          >
                            <QrCode className="w-3.5 h-3.5" />
                            Add Funds (QR Pay)
                          </button>
                          {goal.funding_mode === 'auto_deduct' && goal.auto_deduct_authorized && (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => handleTriggerAutoDeduct(goal.id)}
                              className="px-2.5 py-1.5 rounded-lg bg-[#5367FF] hover:bg-[#4255E8] text-white text-[11px] font-bold inline-flex items-center gap-1 disabled:opacity-50"
                            >
                              <CalendarClock className="w-3.5 h-3.5" />
                              Deduct Monthly Now
                            </button>
                          )}
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {[500, 1000, bd.planned_monthly_contribution, bd.remaining_amount].map(
                            (chip, idx) =>
                              chip > 0 && (
                                <button
                                  key={`${chip}-${idx}`}
                                  type="button"
                                  disabled={isBusy}
                                  onClick={() => handleGenerateUpiQr(goal, chip)}
                                  className="px-2 py-0.5 rounded-md bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-[10px] font-semibold text-slate-600 dark:text-slate-300 hover:border-[#00B386]"
                                >
                                  +{formatMoney(chip, currency)}
                                  {idx === 2 ? ' (1 mo share)' : idx === 3 ? ' (Remaining)' : ''}
                                </button>
                              )
                          )}
                        </div>

                        {/* Gateway Options: Razorpay Checkout / AutoPay Mandate */}
                        <div className="pt-2 border-t border-[#E5E9F0] dark:border-[#1E293B] flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => handleRazorpayOneTimePay(goal)}
                            className="px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#00B386]/40 text-[#009E76] dark:text-[#00D09C] hover:bg-[#E5F8F3]/60 text-[11px] font-bold inline-flex items-center gap-1 disabled:opacity-50"
                          >
                            <CreditCard className="w-3.5 h-3.5" />
                            Razorpay Pay
                          </button>

                          {goal.gateway_mandate_status === 'active' ||
                          goal.gateway_mandate_status === 'created' ? (
                            <div className="inline-flex items-center gap-1.5 ml-auto">
                              <span className="px-2 py-1 rounded-md bg-[#E5F8F3] dark:bg-[#00B386]/20 text-[#009E76] dark:text-[#00D09C] text-[10px] font-bold">
                                AutoPay {goal.gateway_mandate_status}
                              </span>
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() => handleCancelMandate(goal)}
                                className="text-[10px] font-semibold text-rose-500 hover:underline"
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => handleSetupRazorpayMandate(goal)}
                              className="px-2.5 py-1.5 rounded-lg bg-[#5367FF] hover:bg-[#4255E8] text-white text-[11px] font-bold inline-flex items-center gap-1 disabled:opacity-50"
                            >
                              <CalendarClock className="w-3.5 h-3.5" />
                              Enable Real UPI AutoPay
                            </button>
                          )}
                        </div>

                        {/* Inline Scannable UPI QR & UTR Verification Box */}
                        {upiPanels[goal.id]?.open && (
                          <div className="mt-2 p-3 rounded-xl bg-white dark:bg-[#121823] border border-amber-300 dark:border-amber-500/40 space-y-2.5">
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300 font-bold">
                                Pending Admin Verification — credited once Admin approves UTR
                              </span>
                              <button
                                type="button"
                                onClick={() =>
                                  setUpiPanels((prev) => ({
                                    ...prev,
                                    [goal.id]: { ...prev[goal.id], open: false },
                                  }))
                                }
                                className="text-[11px] font-semibold text-slate-400 hover:text-rose-500"
                              >
                                Cancel (Not Paid)
                              </button>
                            </div>

                            <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-center">
                              <div className="sm:col-span-4 flex flex-col items-center justify-center">
                                {upiPanels[goal.id].qrDataUrl && (
                                  <img
                                    src={upiPanels[goal.id].qrDataUrl}
                                    alt="UPI Goal Payment QR"
                                    className="w-32 h-32 rounded-lg border border-slate-200 p-1 bg-white"
                                  />
                                )}
                                <a
                                  href={upiPanels[goal.id].upiUri}
                                  className="mt-1.5 inline-flex items-center gap-1 text-[10px] font-bold text-[#5367FF] hover:underline"
                                >
                                  Open UPI App <ExternalLink className="w-3 h-3" />
                                </a>
                              </div>
                              <div className="sm:col-span-8 space-y-2 text-xs">
                                <div className="text-[11px] text-slate-600 dark:text-slate-300">
                                  Scan with GPay / PhonePe / Paytm to pay{' '}
                                  <strong className="text-[#111827] dark:text-white">
                                    {formatMoney(upiPanels[goal.id].amount, currency)}
                                  </strong>{' '}
                                  to <code className="text-[#5367FF]">{upiPanels[goal.id].upiId}</code>
                                </div>
                                <div className="flex flex-wrap gap-2">
                                  <input
                                    type="text"
                                    value={upiPanels[goal.id].utr || ''}
                                    onChange={(e) =>
                                      setUpiPanels((prev) => ({
                                        ...prev,
                                        [goal.id]: { ...prev[goal.id], utr: e.target.value },
                                      }))
                                    }
                                    placeholder="Enter 12-digit UTR / Ref ID"
                                    className="flex-1 min-w-[140px] px-2.5 py-1.5 rounded-lg bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs"
                                  />
                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    onClick={() => handleConfirmUpiPayment(goal)}
                                    className="px-3 py-1.5 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold"
                                  >
                                    Submit for Admin Approval
                                  </button>
                                </div>
                              </div>
                            </div>
                          </div>
                        )}

                        {/* Pending / Rejected Admin Payment Requests */}
                        {(goal.payment_requests || []).some((r) => r.status !== 'approved') && (
                          <div className="space-y-1.5 pt-2 border-t border-[#E5E9F0] dark:border-[#1E293B]">
                            {goal.payment_requests
                              .filter((r) => r.status !== 'approved')
                              .slice(0, 4)
                              .map((req) => (
                                <div
                                  key={req.id}
                                  className={`flex flex-wrap items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-[11px] ${
                                    req.status === 'pending'
                                      ? 'bg-amber-50 dark:bg-amber-500/10 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-500/30'
                                      : 'bg-rose-50 dark:bg-rose-500/10 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-500/30'
                                  }`}
                                >
                                  <span>
                                    <strong>
                                      {req.status === 'pending' ? 'Pending Admin Verification' : 'Rejected'}
                                    </strong>{' '}
                                    • UTR <code>{req.utr}</code>
                                    {req.admin_note ? ` — ${req.admin_note}` : ''}
                                  </span>
                                  <span className="font-bold tabular-nums">
                                    {formatMoney(req.amount, currency)}
                                  </span>
                                </div>
                              ))}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Withdraw / Lock Enforcement Panel */}
                    {goal.current_amount > 0 && (
                      <div
                        className={`p-3 rounded-xl border ${
                          isLocked
                            ? 'bg-amber-50/70 dark:bg-amber-500/10 border-amber-200 dark:border-amber-500/30'
                            : isCovered
                            ? 'bg-[#E5F8F3]/70 dark:bg-[#00B386]/15 border-[#00B386]/40'
                            : 'bg-rose-50/50 dark:bg-rose-500/10 border-rose-200 dark:border-rose-500/30'
                        }`}
                      >
                        {isLocked ? (
                          <div className="flex items-center justify-between gap-2 text-xs text-amber-800 dark:text-amber-300">
                            <span className="flex items-center gap-2 font-semibold">
                              <Lock className="w-4 h-4 shrink-0" />
                              Vault Locked: Collect {formatMoney(bd.remaining_amount ?? 0, currency)}{' '}
                              more to unlock withdrawal.
                            </span>
                          </div>
                        ) : isCovered ? (
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-bold text-[#009E76] dark:text-[#00D09C] flex items-center gap-1.5">
                              <Unlock className="w-4 h-4" />
                              Target 100% reached! Ready to collect.
                            </span>
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => handleWithdraw(goal, true)}
                              className="px-3 py-1.5 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold inline-flex items-center gap-1.5"
                            >
                              <ArrowDownCircle className="w-3.5 h-3.5" />
                              Collect All ({formatMoney(goal.current_amount, currency)})
                            </button>
                          </div>
                        ) : (
                          <div className="space-y-2">
                            <div className="text-[11px] font-bold text-rose-700 dark:text-rose-300 flex items-center gap-1.5">
                              <ShieldAlert className="w-3.5 h-3.5" />
                              Emergency Access Available
                            </div>
                            <div className="flex flex-wrap items-center gap-2">
                              <input
                                type="number"
                                min="1"
                                max={goal.current_amount}
                                step="any"
                                value={withdrawInputs[goal.id] || ''}
                                onChange={(e) =>
                                  setWithdrawInputs((prev) => ({
                                    ...prev,
                                    [goal.id]: e.target.value,
                                  }))
                                }
                                placeholder="Partial amount"
                                className="w-28 px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-xs tabular-nums"
                              />
                              <input
                                type="text"
                                value={emergencyNotes[goal.id] || ''}
                                onChange={(e) =>
                                  setEmergencyNotes((prev) => ({
                                    ...prev,
                                    [goal.id]: e.target.value,
                                  }))
                                }
                                placeholder="Emergency reason (optional)"
                                className="flex-1 min-w-[120px] px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-xs"
                              />
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() => handleWithdraw(goal, false)}
                                className="px-2.5 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-800 text-white text-[11px] font-bold"
                              >
                                Withdraw
                              </button>
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() => handleWithdraw(goal, true)}
                                className="px-2.5 py-1.5 rounded-lg bg-[#EB5B3C] hover:bg-rose-600 text-white text-[11px] font-bold"
                              >
                                Take All ({formatMoney(goal.current_amount, currency)})
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Expandable Breakdown & Ledger */}
                  <div className="pt-2 border-t border-[#F1F5F9] dark:border-[#1E293B]">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedGoals((prev) => ({ ...prev, [goal.id]: !prev[goal.id] }))
                      }
                      className="w-full flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-300 hover:text-[#00B386]"
                    >
                      <span>
                        Breakdown &amp; Activity ({bd.affordability_status || 'Active'} •{' '}
                        {goal.ledger?.length || 0} entries)
                      </span>
                      {isExpanded ? (
                        <ChevronUp className="w-4 h-4" />
                      ) : (
                        <ChevronDown className="w-4 h-4" />
                      )}
                    </button>

                    {isExpanded && (
                      <div className="mt-3 space-y-3 text-xs">
                        <div className="p-2.5 rounded-lg bg-[#F8FAFC] dark:bg-[#0E141F] space-y-1">
                          <div className="font-semibold text-[#111827] dark:text-white">
                            {bd.summary}
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                            Weekly pace: {formatMoney(bd.weekly_required ?? 0, currency)}/wk •
                            Daily: {formatMoney(bd.daily_required ?? 0, currency)}/day
                          </div>
                        </div>

                        {bd.expense_limits?.length > 0 && (
                          <div className="space-y-1">
                            <div className="text-[11px] font-bold text-amber-700 dark:text-amber-300">
                              Suggested Expense Cuts to Hit Goal:
                            </div>
                            {bd.expense_limits.map((lim) => (
                              <div
                                key={lim.category}
                                className="flex justify-between text-[11px] px-2 py-1 rounded bg-amber-50/70 dark:bg-amber-500/10"
                              >
                                <span>
                                  {lim.category} (-{lim.limit_pct}%)
                                </span>
                                <span className="font-bold text-[#00B386] tabular-nums">
                                  +{formatMoney(lim.monthly_saved, currency)}/mo
                                </span>
                              </div>
                            ))}
                          </div>
                        )}

                        {goal.ledger?.length > 0 && (
                          <div className="space-y-1.5">
                            <div className="text-[11px] font-semibold text-slate-500">
                              Recent Vault Activity
                            </div>
                            <div className="max-h-36 overflow-y-auto space-y-1 pr-1">
                              {goal.ledger.map((item) => {
                                const meta = ledgerLabel(item.entry_type);
                                const isOut =
                                  item.entry_type === 'emergency_withdraw' ||
                                  item.entry_type === 'goal_collect';
                                return (
                                  <div
                                    key={item.id}
                                    className="flex items-center justify-between gap-2 text-[11px] px-2 py-1.5 rounded-lg bg-[#F8FAFC] dark:bg-[#0E141F]"
                                  >
                                    <div className="flex items-center gap-2 min-w-0">
                                      <span
                                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold shrink-0 ${meta.badge}`}
                                      >
                                        {meta.text}
                                      </span>
                                      <span className="truncate text-slate-500 dark:text-slate-400">
                                        {item.note}
                                      </span>
                                    </div>
                                    <span
                                      className={`font-bold tabular-nums shrink-0 ${
                                        isOut ? 'text-[#EB5B3C]' : 'text-[#00B386]'
                                      }`}
                                    >
                                      {isOut ? '-' : '+'}
                                      {formatMoney(item.amount, currency)}
                                    </span>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

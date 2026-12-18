import React, { useEffect, useRef, useState } from 'react';
import {
  UploadCloud,
  FileSpreadsheet,
  Lock,
  PlusCircle,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  CalendarRange,
  GitMerge,
  Loader2,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { api } from '../api';
import { playCoinDrop } from '../utils/sound';
import PasswordInput from './PasswordInput';

const PIPELINE_STAGES = [
  'Uploading & parsing statement rows',
  'Checking date gaps & overlapping duplicates',
  'Running smart categorization & vendor rules',
  'Computing AI Finance Score, cashflow & charts',
];

const CATEGORIZE_CHIPS = [
  'Food',
  'Groceries',
  'Shopping',
  'Travel',
  'Trade',
  'Entertainment',
  'Hotel',
  'Fast Food',
  'Bills',
  'People',
  'Rent',
  'Income',
];

const COACH_TIPS = [
  'Tip: Once you classify one unknown merchant, Finco auto-learns the Vendor Rule for matching past & future rows.',
  '50 / 30 / 20 Benchmark: Keep essentials ≤ 50% of income and savings ≥ 20% to reach Grade A AI Score.',
  'Smart Guard: Overlapping statement dates are deduplicated automatically so your monthly averages never double-count.',
  'Security: You can export a full JSON/CSV backup or generate an offline Recovery Key anytime from your Profile menu.',
];

function formatFileSize(bytes) {
  if (!bytes || bytes <= 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function UploadSection({ onUploadComplete, hasTransactions }) {
  const fileRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadMeta, setUploadMeta] = useState({ name: '', size: '', uploadPct: 0, syncing: false });
  const [elapsedMs, setElapsedMs] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [gapPrompt, setGapPrompt] = useState(null);
  const [passwordPrompt, setPasswordPrompt] = useState(null);
  const [filePassword, setFilePassword] = useState('');

  useEffect(() => {
    if (!uploading) {
      setElapsedMs(0);
      return;
    }
    const startedAt = Date.now();
    const timer = setInterval(() => {
      setElapsedMs(Date.now() - startedAt);
    }, 100);
    return () => clearInterval(timer);
  }, [uploading]);

  const [showManual, setShowManual] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [txDate, setTxDate] = useState(new Date().toISOString().slice(0, 10));
  const [txTime, setTxTime] = useState(() => new Date().toTimeString().slice(0, 8));
  const [description, setDescription] = useState('');
  const [merchant, setMerchant] = useState('');
  const [amount, setAmount] = useState('');
  const [txType, setTxType] = useState('debit');

  async function processFile(file, mode = 'auto', password = '') {
    if (!file) return;
    setError('');
    setResult(null);
    setUploadMeta({
      name: file.name || 'statement',
      size: formatFileSize(file.size),
      uploadPct: 0,
      syncing: false,
    });
    setUploading(true);
    try {
      const res = await api.uploadFile(
        file,
        mode,
        (pct) => setUploadMeta((prev) => ({ ...prev, uploadPct: pct })),
        password
      );
      if (res?.status === 'password_required') {
        setPasswordPrompt({
          file,
          reason: res.reason,
          message: res.message,
        });
        if (res.reason !== 'wrong_password') {
          setFilePassword('');
        }
        return;
      }
      setPasswordPrompt(null);
      setFilePassword('');
      if (res?.status === 'needs_confirmation') {
        setGapPrompt({ kind: 'file', file, password, info: res });
        return;
      }
      setGapPrompt(null);
      setUploadMeta((prev) => ({ ...prev, uploadPct: 100, syncing: true }));
      setResult(res);
      playCoinDrop();
      await onUploadComplete();
    } catch (err) {
      setError(err.message || 'Upload failed');
    } finally {
      setUploading(false);
    }
  }

  async function handleUnlockSubmit(e) {
    e.preventDefault();
    if (!passwordPrompt?.file || !filePassword) return;
    await processFile(passwordPrompt.file, 'auto', filePassword);
  }

  async function handleGapDecision(mode) {
    if (!gapPrompt) return;
    const pending = gapPrompt;
    setGapPrompt(null);
    if (pending.file) {
      await processFile(pending.file, mode, pending.password || '');
    }
  }

  async function handleManualSubmit(e) {
    e.preventDefault();
    setError('');
    setUploading(true);
    try {
      const tx = await api.addManualTransaction({
        tx_date: txDate,
        tx_time: txTime,
        description,
        merchant,
        amount: parseFloat(amount),
        tx_type: txType,
      });
      setResult({
        filename: 'Manual Entry',
        total_processed: 1,
        categorised_count: tx.group_status === 'categorised' ? 1 : 0,
        uncategorised_count: tx.group_status === 'uncategorised' ? 1 : 0,
      });
      setDescription('');
      setMerchant('');
      setAmount('');
      onUploadComplete();
    } catch (err) {
      setError(err.message || 'Failed to add transaction');
    } finally {
      setUploading(false);
    }
  }

  async function handleResetAll() {
    setConfirmReset(false);
    setUploading(true);
    try {
      await api.resetTransactions();
      setResult(null);
      onUploadComplete();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="fin-card p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-[#111827] dark:text-white flex items-center gap-2">
            <UploadCloud className="w-5 h-5 text-[#00B386]" />
            Import Bank / Card Statement
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Works with any bank or UPI statement (CSV, Excel, PDF, or JSON) — automatically detects{' '}
            <code className="px-1.5 py-0.5 rounded bg-[#F1F5F9] dark:bg-[#0B0F17] text-[#111827] dark:text-slate-200 font-semibold">
              Date / Transaction Date
            </code>
            ,{' '}
            <code className="px-1.5 py-0.5 rounded bg-[#F1F5F9] dark:bg-[#0B0F17] text-[#111827] dark:text-slate-200 font-semibold">
              Remarks / Narration / Description
            </code>
            , and{' '}
            <code className="px-1.5 py-0.5 rounded bg-[#F1F5F9] dark:bg-[#0B0F17] text-[#111827] dark:text-slate-200 font-semibold">
              Withdraw / Deposit / Amount
            </code>
            .
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowManual((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#EEF0FF] dark:bg-[#5367FF]/15 text-[#5367FF] dark:text-indigo-300 text-xs font-semibold transition"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            {showManual ? 'Close Entry' : 'Add Entry'}
          </button>
          {hasTransactions && (
            <button
              type="button"
              onClick={() => setConfirmReset((v) => !v)}
              disabled={uploading}
              title="Reset all transactions for a new upload"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-[#EB5B3C] text-xs font-semibold transition"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Reset for New
            </button>
          )}
        </div>
      </div>

      {confirmReset && (
        <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 text-[#EB5B3C] shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-[#111827] dark:text-white">
                Reset for new transactions — are you sure?
              </p>
              <p className="text-slate-600 dark:text-slate-300 mt-0.5">
                This clears your current transactions so you can upload a new statement. A recovery snapshot is saved automatically.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleResetAll}
              disabled={uploading}
              className="px-3.5 py-2 rounded-xl bg-[#EB5B3C] hover:bg-rose-600 text-white font-bold transition disabled:opacity-50"
            >
              Yes, Reset All
            </button>
            <button
              type="button"
              onClick={() => setConfirmReset(false)}
              className="px-3.5 py-2 rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 font-semibold transition"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Dropzone / Live Categorization Stage Panel */}
      {uploading ? (
        <div className="border border-[#00B386]/40 bg-gradient-to-br from-[#F8FAFC] via-white to-[#E5F8F3]/60 dark:from-[#0E141F] dark:via-[#121823] dark:to-[#00B386]/10 rounded-xl p-5 space-y-4">
          {(() => {
            const stageIdx = uploadMeta.syncing
              ? 3
              : uploadMeta.uploadPct < 100
              ? 0
              : elapsedMs < 900
              ? 1
              : elapsedMs < 3200
              ? 2
              : 3;
            const visualPct = uploadMeta.syncing
              ? 94
              : uploadMeta.uploadPct < 100
              ? Math.max(8, Math.round(uploadMeta.uploadPct * 0.35))
              : Math.min(88, 35 + Math.round((1 - Math.exp(-elapsedMs / 1800)) * 53));
            const activeChipIdx = Math.floor(elapsedMs / 350) % CATEGORIZE_CHIPS.length;
            const activeTipIdx = Math.floor(elapsedMs / 2600) % COACH_TIPS.length;

            return (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-10 h-10 rounded-full bg-[#00B386]/15 text-[#00B386] flex items-center justify-center shrink-0">
                      <Loader2 className="w-5 h-5 animate-spin" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm font-bold text-[#111827] dark:text-white truncate">
                        Categorizing {uploadMeta.name || 'statement'}
                        {uploadMeta.size ? ` (${uploadMeta.size})` : ''}
                      </p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        {PIPELINE_STAGES[stageIdx]}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 text-xs font-bold tabular-nums">
                    <span className="px-2.5 py-1 rounded-full bg-white dark:bg-[#0B0F17] border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300">
                      {(elapsedMs / 1000).toFixed(1)}s
                    </span>
                    <span className="px-2.5 py-1 rounded-full bg-[#00B386]/15 text-[#00B386]">
                      {visualPct}%
                    </span>
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="h-2 w-full rounded-full bg-slate-200/80 dark:bg-slate-800 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-[#5367FF] via-[#00B386] to-[#00D09C] transition-all duration-300"
                    style={{ width: `${visualPct}%` }}
                  />
                </div>

                {/* 4-Stage Pipeline Checklist */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                  {PIPELINE_STAGES.map((label, idx) => {
                    const done = idx < stageIdx;
                    const active = idx === stageIdx;
                    return (
                      <div
                        key={label}
                        className={`px-3 py-2 rounded-lg border text-[11px] flex items-center gap-2 transition ${
                          done
                            ? 'bg-[#E5F8F3]/70 dark:bg-[#00B386]/15 border-[#00B386]/30 text-[#065F46] dark:text-[#A7F3D0] font-semibold'
                            : active
                            ? 'bg-white dark:bg-[#121823] border-[#5367FF]/50 text-[#111827] dark:text-white font-semibold shadow-sm'
                            : 'bg-slate-50/70 dark:bg-[#0B0F17]/50 border-slate-200/70 dark:border-slate-800 text-slate-400'
                        }`}
                      >
                        {done ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#00B386] shrink-0" />
                        ) : active ? (
                          <Loader2 className="w-3.5 h-3.5 text-[#5367FF] animate-spin shrink-0" />
                        ) : (
                          <span className="w-2 h-2 rounded-full bg-slate-300 dark:bg-slate-700 shrink-0 ml-0.5 mr-1" />
                        )}
                        <span className="truncate">{label}</span>
                      </div>
                    );
                  })}
                </div>

                {/* Live Category Stream + Rotating Pro Tip */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pt-1 text-[11px]">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-slate-400 font-semibold mr-1">Matching:</span>
                    {CATEGORIZE_CHIPS.map((cat, idx) => (
                      <span
                        key={cat}
                        className={`px-2 py-0.5 rounded-full font-semibold transition-all duration-200 ${
                          idx === activeChipIdx
                            ? 'bg-[#00B386] text-white scale-105 shadow-sm'
                            : 'bg-white/80 dark:bg-[#0B0F17] text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-800'
                        }`}
                      >
                        {cat}
                      </span>
                    ))}
                  </div>
                  <div className="text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-[#5367FF] shrink-0" />
                    <span>{COACH_TIPS[activeTipIdx]}</span>
                  </div>
                </div>
              </>
            );
          })()}
        </div>
      ) : (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const file = e.dataTransfer.files?.[0];
            processFile(file);
          }}
          onClick={() => fileRef.current?.click()}
          className={`cursor-pointer border border-dashed rounded-xl p-5 text-center transition ${
            dragging
              ? 'border-[#00B386] bg-[#E5F8F3]/60 dark:bg-[#00B386]/10'
              : 'border-[#CBD5E1] dark:border-[#334155] hover:border-[#00B386] bg-[#F8FAFC] dark:bg-[#0E141F]'
          }`}
        >
          <input
            ref={fileRef}
            type="file"
            accept=".csv,.xlsx,.xls,.pdf,.json"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              processFile(file);
              e.target.value = '';
            }}
          />
          <div className="w-10 h-10 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#00B386] flex items-center justify-center mx-auto mb-2">
            <FileSpreadsheet className="w-5 h-5" />
          </div>
          <p className="text-sm font-semibold text-[#111827] dark:text-white">
            Drop CSV, Excel, PDF, or JSON statement here, or click to upload
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Password-protected Excel &amp; PDF files prompt for a password automatically; normal files open directly.
          </p>
        </div>
      )}

      {/* Manual entry form */}
      {showManual && (
        <form
          onSubmit={handleManualSubmit}
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3 p-4 fin-subcard"
        >
          <input
            type="date"
            required
            value={txDate}
            onChange={(e) => setTxDate(e.target.value)}
            className="px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
          />
          <input
            type="time"
            step="1"
            value={txTime}
            onChange={(e) => setTxTime(e.target.value)}
            className="px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
          />
          <input
            type="text"
            required
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Description (e.g. Uber Ride or POS 9912)"
            className="lg:col-span-2 px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
          />
          <input
            type="text"
            value={merchant}
            onChange={(e) => setMerchant(e.target.value)}
            placeholder="Merchant (optional)"
            className="px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
          />
          <div className="flex gap-2">
            <input
              type="number"
              step="0.01"
              min="0.01"
              required
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="Amount"
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
            />
            <select
              value={txType}
              onChange={(e) => setTxType(e.target.value)}
              className="px-2 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
            >
              <option value="debit">Debit</option>
              <option value="credit">Credit</option>
            </select>
          </div>
          <button
            type="submit"
            disabled={uploading}
            className="px-4 py-2 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white font-bold text-xs transition"
          >
            Classify &amp; Add
          </button>
        </form>
      )}

      {passwordPrompt && (
        <form
          onSubmit={handleUnlockSubmit}
          className="p-4 rounded-xl bg-[#EEF0FF]/70 dark:bg-[#5367FF]/10 border border-[#5367FF]/30 space-y-3 text-xs"
        >
          <div className="flex items-start gap-2.5">
            <Lock className="w-4 h-4 text-[#5367FF] shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-[#111827] dark:text-white">
                Password Required: {passwordPrompt.file?.name}
              </p>
              <p
                className={`mt-0.5 font-medium ${
                  passwordPrompt.reason === 'wrong_password'
                    ? 'text-[#EB5B3C]'
                    : 'text-slate-600 dark:text-slate-300'
                }`}
              >
                {passwordPrompt.message}
              </p>
            </div>
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <div className="flex-1">
              <PasswordInput
                required
                autoFocus
                toggleLabel="file password"
                value={filePassword}
                onChange={(e) => setFilePassword(e.target.value)}
                placeholder="Enter Excel or PDF password"
                className="w-full pl-3 pr-9 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
              />
            </div>
            <button
              type="submit"
              disabled={uploading || !filePassword}
              className="px-4 py-2 rounded-lg bg-[#5367FF] hover:bg-indigo-600 text-white font-bold transition disabled:opacity-50"
            >
              {uploading ? 'Unlocking...' : 'Unlock & Import'}
            </button>
            <button
              type="button"
              onClick={() => {
                setPasswordPrompt(null);
                setFilePassword('');
              }}
              className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 text-slate-600 dark:text-slate-300 font-semibold"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {gapPrompt && (
        <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-300 dark:border-amber-700/60 space-y-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
            <div className="space-y-1 text-xs">
              <p className="font-bold text-slate-900 dark:text-white text-sm">
                Large Date Gap Detected ({gapPrompt.info.gap_days} days / ~{gapPrompt.info.gap_months_approx} months)
              </p>
              <p className="text-slate-600 dark:text-slate-300">
                Mixing distant time periods blends monthly income, spending, AI score, and loan averages together. Choose how to import{' '}
                <strong>{gapPrompt.info.filename}</strong>:
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1.5">
                <div className="px-3 py-2 rounded-lg bg-white/80 dark:bg-[#121823] border border-amber-200 dark:border-slate-700">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
                    <CalendarRange className="w-3 h-3" /> Existing Data
                  </div>
                  <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                    {gapPrompt.info.existing_range?.min_date} to {gapPrompt.info.existing_range?.max_date}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {gapPrompt.info.existing_range?.count} transactions
                  </div>
                </div>
                <div className="px-3 py-2 rounded-lg bg-white/80 dark:bg-[#121823] border border-amber-200 dark:border-slate-700">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
                    <CalendarRange className="w-3 h-3 text-[#00B386]" /> New Upload
                  </div>
                  <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                    {gapPrompt.info.new_range?.min_date} to {gapPrompt.info.new_range?.max_date}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {gapPrompt.info.new_range?.count} transactions
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button
              type="button"
              disabled={uploading}
              onClick={() => handleGapDecision('replace')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold transition disabled:opacity-50"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Start Fresh (Keep Rules &amp; Goals)
            </button>
            <button
              type="button"
              disabled={uploading}
              onClick={() => handleGapDecision('merge')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#5367FF] hover:bg-indigo-600 text-white text-xs font-bold transition disabled:opacity-50"
            >
              <GitMerge className="w-3.5 h-3.5" />
              Merge Both Periods
            </button>
            <button
              type="button"
              disabled={uploading}
              onClick={() => setGapPrompt(null)}
              className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-white/60 dark:hover:bg-slate-800 transition"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 p-3 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-[#EB5B3C] text-xs font-medium">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-xl bg-[#E5F8F3] dark:bg-[#00B386]/15 border border-[#00B386]/30 text-xs">
          <div className="flex items-center gap-2 text-[#065F46] dark:text-[#A7F3D0]">
            <CheckCircle2 className="w-4 h-4 text-[#00B386] shrink-0" />
            <span>
              Processed <strong>{result.total_processed}</strong> new transaction(s) from{' '}
              <strong>{result.filename}</strong>
              {result.replaced_count > 0
                ? ` (replaced ${result.replaced_count} previous row(s))`
                : ''}
              {result.skipped_duplicates > 0
                ? ` · skipped ${result.skipped_duplicates} overlapping duplicate(s)`
                : ''}
              :
            </span>
          </div>
          <div className="flex items-center gap-2 font-bold">
            <span className="px-2.5 py-1 rounded-full bg-white dark:bg-[#121823] text-[#00B386] border border-[#00B386]/30">
              {result.categorised_count} Categorised
            </span>
            <span className="px-2.5 py-1 rounded-full bg-amber-50 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300 border border-amber-300/60 dark:border-amber-500/30">
              {result.uncategorised_count} Uncategorised
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

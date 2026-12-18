import React, { useEffect, useState } from 'react';
import { parseUtcDate } from '../utils/date';
import {
  BrainCircuit,
  CheckCircle2,
  Database,
  Download,
  MessageSquare,
  QrCode,
  RefreshCw,
  Shield,
  Trash2,
  UserPlus,
  Users,
  XCircle,
} from 'lucide-react';
import { api } from '../api';
import { formatMoney } from '../utils/format';
import PasswordInput from './PasswordInput';

export default function AdminConsole({
  user = null,
  currency = '$',
  onGlobalChange,
  focusSection = null,
}) {
  const isSuperAdmin = user?.role === 'super_admin';
  const [overview, setOverview] = useState(null);
  const [mlStatus, setMlStatus] = useState(null);
  const [goalPayments, setGoalPayments] = useState({ counts: {}, items: [] });
  const [paymentFilter, setPaymentFilter] = useState('pending');
  const [reviewNotes, setReviewNotes] = useState({});
  const [reviewingId, setReviewingId] = useState(null);
  const [inquiries, setInquiries] = useState({ counts: {}, items: [] });
  const [inquiryFilter, setInquiryFilter] = useState('open');
  const [inquiryReplies, setInquiryReplies] = useState({});
  const [updatingInquiryId, setUpdatingInquiryId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [retraining, setRetraining] = useState(false);
  const [threshold, setThreshold] = useState(0.42);
  const [retrainMessage, setRetrainMessage] = useState('');
  const [backingUpDb, setBackingUpDb] = useState(false);
  const [backupMessage, setBackupMessage] = useState('');
  const [showCreateUser, setShowCreateUser] = useState(false);
  const [createForm, setCreateForm] = useState({
    full_name: '',
    email: '',
    password: '',
    role: 'admin',
  });
  const [creatingUser, setCreatingUser] = useState(false);
  const [confirmDeleteUserId, setConfirmDeleteUserId] = useState(null);
  const [deletingUserId, setDeletingUserId] = useState(null);
  const [userActionMsg, setUserActionMsg] = useState('');
  const [userActionErr, setUserActionErr] = useState('');

  async function loadAdminData() {
    setLoading(true);
    try {
      const [ov, ml, gp, inq] = await Promise.all([
        api.getAdminOverview(),
        api.getMlStatus(),
        api.getAdminGoalPayments('all').catch(() => ({ counts: {}, items: [] })),
        api.getAdminInquiries('all').catch(() => ({ counts: {}, items: [] })),
      ]);
      setOverview(ov);
      setMlStatus(ml);
      setGoalPayments(gp);
      setInquiries(inq);
      if (ml?.current_model?.confidence_threshold) {
        setThreshold(ml.current_model.confidence_threshold);
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAdminData();
  }, []);

  useEffect(() => {
    if (!focusSection?.section || loading) return;
    const el = document.getElementById(`admin-section-${focusSection.section}`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [focusSection, loading]);

  async function handleRetrain() {
    setRetraining(true);
    setRetrainMessage('');
    try {
      const res = await api.retrainMl({
        confidence_threshold: Number(threshold),
        reclassify_existing: true,
      });
      setRetrainMessage(
        `Classifier updated (${res.model.version}) — Accuracy ${(
          res.model.accuracy * 100
        ).toFixed(1)}%, Reclassified ${res.reclassified_transactions} existing transaction(s).`
      );
      await loadAdminData();
      if (onGlobalChange) await onGlobalChange();
    } finally {
      setRetraining(false);
    }
  }

  async function handleToggleRole(u) {
    setUserActionMsg('');
    setUserActionErr('');
    const nextRole = u.role === 'admin' ? 'user' : 'admin';
    try {
      await api.updateUserRole(u.id, { role: nextRole });
      setUserActionMsg(
        nextRole === 'admin'
          ? `${u.full_name} is now an Admin.`
          : `Revoked Admin role for ${u.full_name} (now User).`
      );
      await loadAdminData();
      if (onGlobalChange) await onGlobalChange();
    } catch (err) {
      setUserActionErr(err.message || 'Could not update role.');
    }
  }

  async function handleToggleActive(u) {
    setUserActionMsg('');
    setUserActionErr('');
    try {
      await api.updateUserRole(u.id, { is_active: !u.is_active });
      setUserActionMsg(
        !u.is_active ? `Re-enabled ${u.full_name}.` : `Revoked access for ${u.full_name}.`
      );
      await loadAdminData();
      if (onGlobalChange) await onGlobalChange();
    } catch (err) {
      setUserActionErr(err.message || 'Could not update account status.');
    }
  }

  async function handleCreateUser(e) {
    e.preventDefault();
    setUserActionMsg('');
    setUserActionErr('');
    setCreatingUser(true);
    try {
      const res = await api.createAdminUser(createForm);
      setUserActionMsg(
        `Created ${res.user?.role || createForm.role} account for ${res.user?.email} (Recovery key: ${res.recovery_code}).`
      );
      setCreateForm({ full_name: '', email: '', password: '', role: 'admin' });
      setShowCreateUser(false);
      await loadAdminData();
      if (onGlobalChange) await onGlobalChange();
    } catch (err) {
      setUserActionErr(err.message || 'Could not create account.');
    } finally {
      setCreatingUser(false);
    }
  }

  async function handleDeleteUser(u) {
    setUserActionMsg('');
    setUserActionErr('');
    setDeletingUserId(u.id);
    try {
      await api.deleteAdminUser(u.id);
      setConfirmDeleteUserId(null);
      setUserActionMsg(`Deleted ${u.role} account ${u.email} and all its data.`);
      await loadAdminData();
      if (onGlobalChange) await onGlobalChange();
    } catch (err) {
      setUserActionErr(err.message || 'Could not delete account.');
    } finally {
      setDeletingUserId(null);
    }
  }

  async function handleReviewPayment(item, action) {
    setReviewingId(item.id);
    try {
      const note = (reviewNotes[item.id] || '').trim();
      if (action === 'approve') {
        await api.approveAdminGoalPayment(item.id, note);
      } else {
        await api.rejectAdminGoalPayment(item.id, note);
      }
      await loadAdminData();
      if (onGlobalChange) await onGlobalChange();
    } finally {
      setReviewingId(null);
    }
  }

  async function handleUpdateInquiry(item, nextStatus) {
    setUpdatingInquiryId(item.id);
    try {
      const replyText =
        inquiryReplies[item.id] !== undefined
          ? inquiryReplies[item.id]
          : item.admin_reply || '';
      await api.updateAdminInquiry(item.id, {
        status: nextStatus,
        admin_reply: replyText,
      });
      await loadAdminData();
      if (onGlobalChange) await onGlobalChange();
    } finally {
      setUpdatingInquiryId(null);
    }
  }

  if (loading && !overview) {
    return (
      <div className="p-10 text-center text-slate-500 text-sm">Loading Admin Console...</div>
    );
  }

  const stats = overview?.stats || {};
  const model = mlStatus?.current_model || {};

  async function handleDownloadDbBackup() {
    setBackingUpDb(true);
    setBackupMessage('');
    try {
      await api.downloadProtectedFile('/admin/backup/database', 'finco_db_backup.db');
    } catch (err) {
      setBackupMessage(err.message || 'Backup failed');
    } finally {
      setBackingUpDb(false);
    }
  }

  function jumpToSection(sec) {
    const el = document.getElementById(`admin-section-${sec}`);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  return (
    <div className="space-y-6">
      <div className="fin-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#5367FF]">
              <Shield className="w-3.5 h-3.5" />
              Admin Dashboard
            </div>
            <h2 className="text-lg sm:text-xl font-extrabold text-[#111827] dark:text-white mt-0.5">
              Payments, Support &amp; Accounts
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Verify UPI goal payments, reply to user questions, keep expense categories up to date, and manage accounts.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={loadAdminData}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0B0F17] text-xs font-semibold text-slate-700 dark:text-slate-200 hover:border-[#00B386] transition disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
            <button
              type="button"
              onClick={handleDownloadDbBackup}
              disabled={backingUpDb}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-xs font-bold transition disabled:opacity-50"
            >
              <Download className="w-3.5 h-3.5" />
              {backingUpDb ? 'Creating Backup...' : 'DB Backup'}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-[#F1F5F9] dark:border-[#1E293B]">
          {[
            { id: 'payments', label: `UPI Payments (${goalPayments.counts?.pending ?? 0} pending)` },
            { id: 'inquiries', label: `Support Inquiries (${inquiries.counts?.open ?? 0} open)` },
            { id: 'classifier', label: 'Classifier Engine' },
            { id: 'users', label: `Users & Access (${stats.total_users ?? 0})` },
          ].map((sec) => (
            <button
              key={sec.id}
              type="button"
              onClick={() => jumpToSection(sec.id)}
              className="px-3 py-1.5 rounded-full text-[11px] font-semibold bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 hover:border-[#5367FF] hover:text-[#5367FF] transition"
            >
              {sec.label}
            </button>
          ))}
        </div>

        {backupMessage && (
          <div className="p-2.5 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-700/50 text-xs text-amber-800 dark:text-amber-300">
            {backupMessage}
          </div>
        )}
      </div>

      {/* Admin KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="fin-card p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center justify-between font-medium">
            <span>Registered Users</span>
            <Users className="w-4 h-4 text-[#5367FF]" />
          </div>
          <div className="text-2xl font-extrabold text-[#111827] dark:text-white tabular-nums mt-1">
            {stats.total_users ?? 0}
          </div>
        </div>
        <div className="fin-card p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center justify-between font-medium">
            <span>Pending UPI Reviews</span>
            <QrCode className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-2xl font-extrabold text-amber-500 tabular-nums mt-1">
            {goalPayments.counts?.pending ?? 0}
          </div>
        </div>
        <div className="fin-card p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center justify-between font-medium">
            <span>System Transactions</span>
            <Database className="w-4 h-4 text-cyan-500" />
          </div>
          <div className="text-2xl font-extrabold text-[#111827] dark:text-white tabular-nums mt-1">
            {stats.total_transactions ?? 0}
          </div>
        </div>
        <div className="fin-card p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">
            Classification Accuracy
          </div>
          <div className="text-2xl font-extrabold text-[#00B386] tabular-nums mt-1">
            {((model.accuracy || 0) * 100).toFixed(1)}%
          </div>
        </div>
      </div>

      {/* Goal UPI QR Payment Verification Queue */}
      <div id="admin-section-payments" className="fin-card p-6 space-y-4 scroll-mt-20">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
              <QrCode className="w-4 h-4 text-[#5367FF]" />
              Goal UPI Payment Verifications
              {(goalPayments.counts?.pending ?? 0) > 0 && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300">
                  {goalPayments.counts.pending} Pending
                </span>
              )}
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Verify received UPI UTR numbers before crediting user goal balances.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              { id: 'pending', label: `Pending (${goalPayments.counts?.pending ?? 0})` },
              { id: 'approved', label: `Approved (${goalPayments.counts?.approved ?? 0})` },
              { id: 'rejected', label: `Rejected (${goalPayments.counts?.rejected ?? 0})` },
              { id: 'all', label: `All (${goalPayments.counts?.total ?? 0})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setPaymentFilter(tab.id)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition ${
                  paymentFilter === tab.id
                    ? 'bg-[#5367FF] text-white'
                    : 'bg-[#F8FAFC] dark:bg-[#0E141F] text-slate-600 dark:text-slate-300 border border-[#E5E9F0] dark:border-[#1E293B]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {(goalPayments.items || []).filter(
          (item) => paymentFilter === 'all' || item.status === paymentFilter
        ).length === 0 ? (
          <div className="text-xs text-slate-500 py-3">
            No {paymentFilter === 'all' ? '' : paymentFilter} goal UPI payment submissions right now.
          </div>
        ) : (
          <div className="space-y-2.5">
            {(goalPayments.items || [])
              .filter((item) => paymentFilter === 'all' || item.status === paymentFilter)
              .map((item) => (
                <div
                  key={item.id}
                  className="fin-subcard p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-[#111827] dark:text-white">
                        {item.user_name}
                      </span>
                      <span className="text-[11px] text-slate-500">({item.user_email})</span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          item.status === 'approved'
                            ? 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]'
                            : item.status === 'rejected'
                            ? 'bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300'
                            : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300'
                        }`}
                      >
                        {item.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-600 dark:text-slate-300">
                      Goal: <strong>{item.goal_title}</strong> • UTR:{' '}
                      <code className="px-1.5 py-0.5 rounded bg-white dark:bg-[#121823] text-[#5367FF] font-bold">
                        {item.utr}
                      </code>
                      {item.admin_note ? ` • Note: ${item.admin_note}` : ''}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-extrabold text-[#111827] dark:text-white tabular-nums mr-1">
                      {formatMoney(item.amount, currency)}
                    </span>
                    {item.status === 'pending' && (
                      <>
                        <input
                          type="text"
                          value={reviewNotes[item.id] || ''}
                          onChange={(e) =>
                            setReviewNotes((prev) => ({ ...prev, [item.id]: e.target.value }))
                          }
                          placeholder="Verification note (optional)"
                          className="w-40 px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-[11px]"
                        />
                        <button
                          type="button"
                          disabled={reviewingId === item.id}
                          onClick={() => handleReviewPayment(item, 'approve')}
                          className="px-3 py-1.5 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white text-[11px] font-bold inline-flex items-center gap-1 disabled:opacity-50"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Approve &amp; Credit
                        </button>
                        <button
                          type="button"
                          disabled={reviewingId === item.id}
                          onClick={() => handleReviewPayment(item, 'reject')}
                          className="px-3 py-1.5 rounded-lg bg-rose-500 hover:bg-rose-600 text-white text-[11px] font-bold inline-flex items-center gap-1 disabled:opacity-50"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          Reject
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
          </div>
        )}
      </div>

      {/* User Support Inquiries Queue */}
      <div id="admin-section-inquiries" className="fin-card p-6 space-y-4 scroll-mt-20">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-[#00B386]" />
              User &amp; Guest Support Inquiries
              {(inquiries.counts?.open ?? 0) > 0 && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300">
                  {inquiries.counts.open} Open
                </span>
              )}
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Questions submitted from the Login page or user Help &amp; FAQ section.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              { id: 'open', label: `Open (${inquiries.counts?.open ?? 0})` },
              { id: 'in_progress', label: `In Progress (${inquiries.counts?.in_progress ?? 0})` },
              { id: 'resolved', label: `Resolved (${inquiries.counts?.resolved ?? 0})` },
              { id: 'all', label: `All (${inquiries.counts?.total ?? 0})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setInquiryFilter(tab.id)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition ${
                  inquiryFilter === tab.id
                    ? 'bg-[#00B386] text-white'
                    : 'bg-[#F8FAFC] dark:bg-[#0E141F] text-slate-600 dark:text-slate-300 border border-[#E5E9F0] dark:border-[#1E293B]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {(inquiries.items || []).filter(
          (item) => inquiryFilter === 'all' || item.status === inquiryFilter
        ).length === 0 ? (
          <div className="text-xs text-slate-500 py-3">
            No {inquiryFilter === 'all' ? '' : inquiryFilter.replace('_', ' ')} inquiries right now.
          </div>
        ) : (
          <div className="space-y-3">
            {(inquiries.items || [])
              .filter((item) => inquiryFilter === 'all' || item.status === inquiryFilter)
              .map((item) => {
                const draftReply =
                  inquiryReplies[item.id] !== undefined
                    ? inquiryReplies[item.id]
                    : item.admin_reply || '';
                return (
                  <div key={item.id} className="fin-subcard p-4 space-y-2.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-[#111827] dark:text-white">
                          {item.subject}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                          {item.category}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                            item.account_type === 'registered'
                              ? 'bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300'
                              : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                          }`}
                        >
                          {item.account_type}
                        </span>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          item.status === 'resolved'
                            ? 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]'
                            : item.status === 'in_progress'
                            ? 'bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300'
                            : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300'
                        }`}
                      >
                        {item.status.replace('_', ' ')}
                      </span>
                    </div>

                    <div className="text-[11px] text-slate-500 dark:text-slate-400">
                      From <strong className="text-slate-700 dark:text-slate-200">{item.name}</strong>{' '}
                      ({item.email})
                      {item.created_at
                        ? ` · ${parseUtcDate(item.created_at)?.toLocaleString() || ''}`
                        : ''}
                    </div>

                    <p className="text-slate-700 dark:text-slate-200 whitespace-pre-wrap bg-white dark:bg-[#121823] p-3 rounded-lg border border-[#E5E9F0] dark:border-[#1E293B]">
                      {item.message}
                    </p>

                    <div className="flex flex-col sm:flex-row sm:items-center gap-2 pt-1">
                      <input
                        type="text"
                        value={draftReply}
                        onChange={(e) =>
                          setInquiryReplies((prev) => ({ ...prev, [item.id]: e.target.value }))
                        }
                        placeholder="Write a reply for the user..."
                        className="flex-1 px-3 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-[11px] text-[#111827] dark:text-white"
                      />
                      <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                        {item.status !== 'in_progress' && (
                          <button
                            type="button"
                            disabled={updatingInquiryId === item.id}
                            onClick={() => handleUpdateInquiry(item, 'in_progress')}
                            className="px-2.5 py-1.5 rounded-lg bg-[#5367FF] hover:bg-indigo-600 text-white text-[11px] font-bold disabled:opacity-50"
                          >
                            In Progress
                          </button>
                        )}
                        {item.status !== 'resolved' ? (
                          <button
                            type="button"
                            disabled={updatingInquiryId === item.id}
                            onClick={() => handleUpdateInquiry(item, 'resolved')}
                            className="px-2.5 py-1.5 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white text-[11px] font-bold inline-flex items-center gap-1 disabled:opacity-50"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            Resolve &amp; Save Reply
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={updatingInquiryId === item.id}
                            onClick={() => handleUpdateInquiry(item, 'open')}
                            className="px-2.5 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-[11px] font-bold disabled:opacity-50"
                          >
                            Reopen
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
          </div>
        )}
      </div>

      {/* ML Model Management & Retraining */}
      <div id="admin-section-classifier" className="fin-card p-6 space-y-4 scroll-mt-20">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="text-base font-bold text-[#111827] dark:text-white flex items-center gap-2">
              <BrainCircuit className="w-5 h-5 text-[#00B386]" />
              Smart Classification Engine &amp; Active Learning ({model.version})
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Adaptive transaction classifier. Tune confidence threshold for Uncategorised
              routing and retrain using user feedback labels.
            </p>
          </div>
          <button
            type="button"
            onClick={handleRetrain}
            disabled={retraining}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white font-bold text-xs transition shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${retraining ? 'animate-spin' : ''}`} />
            {retraining ? 'Updating Classifier...' : 'Retrain Classifier'}
          </button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="fin-subcard p-3">
            <div className="text-slate-500 dark:text-slate-400">CV Accuracy</div>
            <div className="text-lg font-extrabold text-[#00B386] tabular-nums mt-0.5">
              {((model.accuracy || 0) * 100).toFixed(1)}%
            </div>
          </div>
          <div className="fin-subcard p-3">
            <div className="text-slate-500 dark:text-slate-400">Training Samples</div>
            <div className="text-lg font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
              {model.training_samples ?? 0}
            </div>
          </div>
          <div className="fin-subcard p-3">
            <div className="text-slate-500 dark:text-slate-400">User Feedback Labels</div>
            <div className="text-lg font-extrabold text-[#5367FF] tabular-nums mt-0.5">
              {mlStatus?.pending_feedback_count ?? 0}
            </div>
          </div>
          <div className="fin-subcard p-3">
            <div className="text-slate-500 dark:text-slate-400 font-semibold">
              Uncategorised Threshold ({Math.round(threshold * 100)}%)
            </div>
            <input
              type="range"
              min="0.2"
              max="0.8"
              step="0.02"
              value={threshold}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
              className="w-full mt-2 accent-[#00B386]"
            />
          </div>
        </div>

        {retrainMessage && (
          <div className="p-3 rounded-xl bg-[#E5F8F3] dark:bg-[#00B386]/15 border border-[#00B386]/30 text-[#009E76] dark:text-[#00D09C] text-xs font-semibold">
            {retrainMessage}
          </div>
        )}
      </div>

      {/* User Access Control */}
      <div id="admin-section-users" className="fin-card p-6 space-y-4 scroll-mt-20">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-[#111827] dark:text-white flex items-center gap-2">
              <Shield className="w-4 h-4 text-[#00B386]" />
              User &amp; Admin Access Control
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {isSuperAdmin
                ? 'Super Admin controls: make, promote, revoke, or delete Admins and Users.'
                : 'Read-only directory. Only Super Admin (finco@superadmin.in) can make, revoke, or delete Admins and Users.'}
            </p>
          </div>
          {isSuperAdmin && (
            <button
              type="button"
              onClick={() => {
                setShowCreateUser((v) => !v);
                setUserActionErr('');
              }}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#5367FF] hover:bg-indigo-600 text-white text-xs font-bold transition shadow-sm"
            >
              <UserPlus className="w-3.5 h-3.5" />
              {showCreateUser ? 'Close Form' : 'Make Admin / User'}
            </button>
          )}
        </div>

        {userActionMsg && (
          <div className="p-3 rounded-xl bg-[#E5F8F3] dark:bg-[#00B386]/15 border border-[#00B386]/30 text-[#009E76] dark:text-[#00D09C] text-xs font-semibold">
            {userActionMsg}
          </div>
        )}
        {userActionErr && (
          <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-500/15 border border-rose-200 dark:border-rose-500/30 text-[#EB5B3C] text-xs font-semibold">
            {userActionErr}
          </div>
        )}

        {isSuperAdmin && showCreateUser && (
          <form
            onSubmit={handleCreateUser}
            className="fin-subcard p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end"
          >
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Full Name
              </label>
              <input
                type="text"
                required
                value={createForm.full_name}
                onChange={(e) => setCreateForm((f) => ({ ...f, full_name: e.target.value }))}
                placeholder="e.g. Riya Sharma"
                className="fin-input text-xs py-2"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Email
              </label>
              <input
                type="email"
                required
                value={createForm.email}
                onChange={(e) => setCreateForm((f) => ({ ...f, email: e.target.value }))}
                placeholder="name@finco.in"
                className="fin-input text-xs py-2"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Password
              </label>
              <PasswordInput
                required
                minLength={6}
                value={createForm.password}
                onChange={(e) => setCreateForm((f) => ({ ...f, password: e.target.value }))}
                placeholder="Min 6 characters"
                className="fin-input text-xs py-2 pr-9"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Role
              </label>
              <select
                value={createForm.role}
                onChange={(e) => setCreateForm((f) => ({ ...f, role: e.target.value }))}
                className="fin-input text-xs py-2"
              >
                <option value="admin">Admin</option>
                <option value="user">User</option>
              </select>
            </div>
            <button
              type="submit"
              disabled={creatingUser}
              className="px-4 py-2 rounded-xl bg-[#00B386] hover:bg-[#009E76] disabled:opacity-60 text-white text-xs font-bold transition"
            >
              {creatingUser ? 'Creating...' : `Create ${createForm.role === 'admin' ? 'Admin' : 'User'}`}
            </button>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#E5E9F0] dark:border-[#1E293B] text-[11px] uppercase text-slate-500 dark:text-slate-400 font-semibold">
                <th className="py-2.5 px-3">User</th>
                <th className="py-2.5 px-3">Role</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9] dark:divide-[#1E293B]">
              {(overview?.users || []).map((u) => (
                <tr key={u.id} className="hover:bg-[#F8FAFC] dark:hover:bg-[#1A2232]/40">
                  <td className="py-2.5 px-3">
                    <div className="font-bold text-[#111827] dark:text-white">{u.full_name}</div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400">{u.email}</div>
                  </td>
                  <td className="py-2.5 px-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                        u.role === 'super_admin'
                          ? 'bg-amber-50 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'
                          : u.role === 'admin'
                            ? 'bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300'
                            : 'bg-[#F1F5F9] text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                      }`}
                    >
                      {u.role === 'super_admin' ? 'super admin' : u.role}
                    </span>
                  </td>
                  <td className="py-2.5 px-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                        u.is_active
                          ? 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/15 dark:text-[#00D09C]'
                          : 'bg-rose-50 text-[#EB5B3C] dark:bg-rose-500/15'
                      }`}
                    >
                      {u.is_active ? 'Active' : 'Disabled'}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    {u.role === 'super_admin' ? (
                      <span className="text-[11px] font-semibold text-amber-600 dark:text-amber-300">
                        Protected
                      </span>
                    ) : !isSuperAdmin ? (
                      <span className="text-[11px] font-medium text-slate-400">
                        Super Admin only
                      </span>
                    ) : (
                      <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleToggleRole(u)}
                          className="px-2.5 py-1 rounded-lg bg-[#F1F5F9] dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-[#111827] dark:text-slate-200 font-semibold transition"
                        >
                          {u.role === 'admin' ? 'Revoke Admin' : 'Make Admin'}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleToggleActive(u)}
                          className={`px-2.5 py-1 rounded-lg font-semibold transition ${
                            u.is_active
                              ? 'bg-rose-50 dark:bg-rose-500/15 text-[#EB5B3C]'
                              : 'bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76]'
                          }`}
                        >
                          {u.is_active ? 'Disable' : 'Enable'}
                        </button>
                        {confirmDeleteUserId === u.id ? (
                          <>
                            <button
                              type="button"
                              disabled={deletingUserId === u.id}
                              onClick={() => handleDeleteUser(u)}
                              className="px-2.5 py-1 rounded-lg bg-[#EB5B3C] text-white font-bold transition disabled:opacity-60"
                            >
                              {deletingUserId === u.id ? 'Deleting...' : 'Confirm Delete'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteUserId(null)}
                              className="px-2 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-semibold"
                            >
                              Cancel
                            </button>
                          </>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteUserId(u.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-50 dark:bg-rose-500/15 hover:bg-rose-100 text-[#EB5B3C] font-semibold transition"
                            title={`Delete ${u.role} account`}
                          >
                            <Trash2 className="w-3 h-3" />
                            Delete
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

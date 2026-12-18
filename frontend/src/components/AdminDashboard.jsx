import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { parseUtcDate } from '../utils/date';
import {
  Activity,
  ArrowRight,
  BrainCircuit,
  Calendar,
  FileSpreadsheet,
  KeyRound,
  LayoutDashboard,
  MessageSquare,
  QrCode,
  RefreshCw,
  Sparkles,
  Users,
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
import { api } from '../api';

export default function AdminDashboard({
  user,
  theme = 'light',
  onNavigate,
  onOpenPortalSection,
  onOpenProfile,
}) {
  const [overview, setOverview] = useState(null);
  const [mlStatus, setMlStatus] = useState(null);
  const [goalPayments, setGoalPayments] = useState({ counts: {} });
  const [inquiries, setInquiries] = useState({ counts: {} });
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, ml, gp, inq] = await Promise.all([
        api.getAdminOverview().catch(() => null),
        api.getMlStatus().catch(() => null),
        api.getAdminGoalPayments('all').catch(() => ({ counts: {} })),
        api.getAdminInquiries('all').catch(() => ({ counts: {} })),
      ]);
      if (ov) setOverview(ov);
      if (ml) setMlStatus(ml);
      setGoalPayments(gp);
      setInquiries(inq);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const stats = overview?.stats || {};
  const users = overview?.users || [];
  const batches = overview?.recent_batches || [];
  const model = mlStatus?.current_model || {};

  const activeUsersCount = useMemo(
    () => users.filter((u) => u.is_active).length,
    [users]
  );
  const totalTx = Number(stats.total_transactions || 0);
  const totalCat = Number(stats.total_categorised || 0);
  const totalUncat = Number(stats.total_uncategorised || 0);
  const catPct = totalTx > 0 ? Math.round((totalCat / totalTx) * 100) : 0;

  const userActivityChart = useMemo(
    () =>
      users
        .filter((u) => u.total_transactions > 0 || (u.role !== 'admin' && u.role !== 'super_admin'))
        .slice(0, 8)
        .map((u) => ({
          name: (u.full_name || u.email || 'User').split(' ')[0],
          categorised: u.categorised_count || 0,
          uncategorised: u.uncategorised_count || 0,
        })),
    [users]
  );

  const isDark = theme === 'dark';
  const gridColor = isDark ? '#1E293B' : '#E2E8F0';
  const axisColor = isDark ? '#94A3B8' : '#64748B';
  const tooltipBg = isDark ? '#121824' : '#FFFFFF';
  const tooltipBorder = isDark ? '#1E293B' : '#E5E9F0';
  const firstName = (user?.full_name || user?.email || 'Admin').split(' ')[0];

  return (
    <div className="space-y-6">
      {/* Admin Home Header + Profile Snapshot */}
      <div className="fin-card p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-5">
        <div className="space-y-2.5 max-w-2xl">
          <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#5367FF] bg-[#EEF0FF] dark:bg-[#5367FF]/20 px-2.5 py-1 rounded-full">
            <Activity className="w-3.5 h-3.5" />
            Finco Admin Home
          </div>
          <h2 className="text-2xl font-extrabold text-[#111827] dark:text-white tracking-tight">
            Welcome back, {firstName}
          </h2>
          <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 leading-relaxed">
            Monitor platform health, user classification coverage, and upload activity—then jump into
            the Admin Dashboard to approve payments, resolve inquiries, and manage access.
          </p>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button
              type="button"
              onClick={() => onNavigate('admin')}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold bg-[#5367FF] hover:bg-indigo-600 text-white shadow-sm transition"
            >
              <LayoutDashboard className="w-3.5 h-3.5" />
              Open Dashboard
            </button>
            <button
              type="button"
              onClick={loadData}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#E5E9F0] dark:border-[#1E293B] bg-white dark:bg-[#0B0F17] text-xs font-semibold text-slate-600 dark:text-slate-300 hover:border-[#00B386] disabled:opacity-50 transition"
              title="Refresh Admin Home"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>

        <div className="w-full lg:w-[340px] shrink-0 rounded-2xl border border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0B0F17]/80 p-4 space-y-2.5 text-xs">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="font-extrabold text-sm text-[#111827] dark:text-white truncate">
                {user?.full_name || 'System Administrator'}
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                {user?.email}
              </div>
            </div>
            <button
              type="button"
              onClick={() => onOpenProfile && onOpenProfile('profile')}
              className="text-[11px] font-semibold text-[#5367FF] hover:underline shrink-0"
            >
              Edit Profile
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2 pt-1">
            <div className="rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] p-2">
              <div className="text-[10px] font-semibold text-slate-400 uppercase flex items-center gap-1">
                <Calendar className="w-3 h-3" />
                Joined
              </div>
              <div className="mt-0.5 font-bold text-[#111827] dark:text-white">
                {user?.created_at
                  ? parseUtcDate(user.created_at)?.toLocaleDateString(undefined, { month: 'short', year: 'numeric' }) || 'Active'
                  : 'Active'}
              </div>
            </div>
            <div className="rounded-xl bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] p-2">
              <div className="text-[10px] font-semibold text-slate-400 uppercase flex items-center gap-1">
                <KeyRound className="w-3 h-3 text-amber-500" />
                Recovery
              </div>
              <button
                type="button"
                onClick={() => onOpenProfile && onOpenProfile('security')}
                className="mt-0.5 font-bold text-[#5367FF] hover:underline text-left"
              >
                {user?.has_recovery_code ? 'Protected' : 'Set up →'}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* 5-Column Platform KPI Strip */}
      <div className="fin-card p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-5 xl:gap-0 xl:divide-x divide-[#F1F5F9] dark:divide-[#1E293B]">
        <div className="xl:pr-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <Users className="w-3.5 h-3.5 text-[#5367FF]" />
            Total Users
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#111827] dark:text-white">
            {stats.total_users ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {activeUsersCount} active account(s)
          </p>
        </div>

        <div className="xl:px-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <FileSpreadsheet className="w-3.5 h-3.5 text-[#00B386]" />
            Platform Transactions
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#111827] dark:text-white">
            {totalTx.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            {catPct}% categorised ({totalUncat.toLocaleString()} pending)
          </p>
        </div>

        <button
          type="button"
          onClick={() => onOpenPortalSection('payments')}
          className="xl:px-4 text-left group"
        >
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5">
              <QrCode className="w-3.5 h-3.5 text-amber-500" />
              Pending UPI Reviews
            </span>
            <ArrowRight className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 text-[#5367FF] transition" />
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-amber-500">
            {goalPayments.counts?.pending ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {goalPayments.counts?.total ?? 0} total submission(s)
          </p>
        </button>

        <button
          type="button"
          onClick={() => onOpenPortalSection('inquiries')}
          className="xl:px-4 text-left group"
        >
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5">
              <MessageSquare className="w-3.5 h-3.5 text-[#00B386]" />
              Open Inquiries
            </span>
            <ArrowRight className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 text-[#00B386] transition" />
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#00B386]">
            {inquiries.counts?.open ?? 0}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {inquiries.counts?.resolved ?? 0} resolved • {inquiries.counts?.total ?? 0} total
          </p>
        </button>

        <button
          type="button"
          onClick={() => onOpenPortalSection('classifier')}
          className="xl:pl-4 text-left group"
        >
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5">
              <BrainCircuit className="w-3.5 h-3.5 text-[#5367FF]" />
              Classifier Accuracy
            </span>
            <ArrowRight className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 text-[#5367FF] transition" />
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-[#5367FF]">
            {((model.accuracy || 0) * 100).toFixed(1)}%
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {model.training_samples ?? 0} training samples
          </p>
        </button>
      </div>

      {/* Charts & Recent Uploads */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="fin-card p-5 lg:col-span-7 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#00B386]" />
                User Transaction Volume &amp; Classification
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Categorised vs. Uncategorised rows across user workspaces
              </p>
            </div>
          </div>

          {userActivityChart.length > 0 ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={userActivityChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} vertical={false} />
                  <XAxis dataKey="name" stroke={axisColor} tick={{ fontSize: 11 }} />
                  <YAxis stroke={axisColor} tick={{ fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: tooltipBg,
                      borderColor: tooltipBorder,
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <Bar dataKey="categorised" name="Categorised" fill="#00B386" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="uncategorised" name="Uncategorised" fill="#F59E0B" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-48 flex items-center justify-center text-xs text-slate-400">
              No user statement uploads yet.
            </div>
          )}
        </div>

        <div className="fin-card p-5 lg:col-span-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-[#111827] dark:text-white">
                Recent Statement Uploads
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Latest files imported across all accounts
              </p>
            </div>
          </div>

          {batches.length === 0 ? (
            <div className="text-xs text-slate-400 py-8 text-center">
              No upload batches recorded yet.
            </div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
              {batches.slice(0, 8).map((b) => (
                <div
                  key={b.id}
                  className="fin-subcard p-3 flex items-center justify-between gap-3 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-bold text-[#111827] dark:text-white truncate">
                      {b.filename}
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400">
                      User #{b.user_id}
                      {b.created_at ? ` · ${parseUtcDate(b.created_at)?.toLocaleDateString() || ''}` : ''}
                    </div>
                  </div>
                  <div className="text-right shrink-0 tabular-nums">
                    <div className="font-bold text-[#00B386]">{b.categorised_count} cat</div>
                    <div className="text-[11px] text-amber-600 dark:text-amber-400">
                      {b.uncategorised_count} uncat
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* User Metrics Summary Table */}
      <div className="fin-card p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-[#111827] dark:text-white">
            User Workspace Health Summary
          </h3>
          <button
            type="button"
            onClick={() => onOpenPortalSection('users')}
            className="text-xs font-semibold text-[#5367FF] hover:underline inline-flex items-center gap-1"
          >
            Manage Roles &amp; Access
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#E5E9F0] dark:border-[#1E293B] text-[11px] uppercase text-slate-500 dark:text-slate-400 font-semibold">
                <th className="py-2.5 px-3">Account</th>
                <th className="py-2.5 px-3">Role</th>
                <th className="py-2.5 px-3">Transactions</th>
                <th className="py-2.5 px-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9] dark:divide-[#1E293B] tabular-nums">
              {users.map((u) => {
                const isAdminAcct = u.role === 'admin' || u.role === 'super_admin';
                return (
                  <tr key={u.id}>
                    <td className="py-2.5 px-3">
                      <div className="font-bold text-[#111827] dark:text-white">{u.full_name}</div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">{u.email}</div>
                    </td>
                    <td className="py-2.5 px-3 uppercase text-[10px] font-bold">
                      {u.role === 'super_admin' ? 'SUPER ADMIN' : u.role}
                    </td>
                    <td className="py-2.5 px-3">
                      {isAdminAcct ? (
                        <span className="text-slate-400">—</span>
                      ) : (
                        <>
                          {u.total_transactions}{' '}
                          <span className="text-slate-400">
                            ({u.categorised_count} / {u.uncategorised_count})
                          </span>
                        </>
                      )}
                    </td>
                    <td className="py-2.5 px-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          u.is_active
                            ? 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/15 dark:text-[#00D09C]'
                            : 'bg-rose-50 text-[#EB5B3C]'
                        }`}
                      >
                        {u.is_active ? 'Active' : 'Disabled'}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

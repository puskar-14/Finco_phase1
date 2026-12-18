import React, { useEffect, useRef, useState } from 'react';
import { parseUtcDate } from '../utils/date';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Database,
  Download,
  FileJson,
  FileSpreadsheet,
  KeyRound,
  Lock,
  LogOut,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  User as UserIcon,
  X,
} from 'lucide-react';
import { api, setToken } from '../api';
import PasswordInput from './PasswordInput';

export default function ProfileModal({
  open,
  initialSection = 'security',
  user,
  onClose,
  onUserUpdated,
  onWorkspaceRestored,
  onLogout,
  onLogoutAllDevices,
}) {
  const [section, setSection] = useState(initialSection);
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [incomeOverride, setIncomeOverride] = useState(
    user?.monthly_income_override ? String(user.monthly_income_override) : ''
  );
  const [existingEmi, setExistingEmi] = useState(
    user?.existing_monthly_emi ? String(user.existing_monthly_emi) : '0'
  );

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [logoutOtherDevices, setLogoutOtherDevices] = useState(true);

  const [generatedKey, setGeneratedKey] = useState('');
  const [copiedKey, setCopiedKey] = useState(false);
  const [twoFactorAction, setTwoFactorAction] = useState(null); // 'enable' | 'disable' | null
  const [twoFactorStep, setTwoFactorStep] = useState(null); // null | 'confirm_email' | 'verify_code'
  const [twoFactorEmail, setTwoFactorEmail] = useState('');
  const [twoFactorOtp, setTwoFactorOtp] = useState('');
  const [twoFactorDeliveryMsg, setTwoFactorDeliveryMsg] = useState('');

  const [snapshots, setSnapshots] = useState([]);
  const [confirmResetTx, setConfirmResetTx] = useState(false);
  const [deleteStep, setDeleteStep] = useState(0); // 0 = idle, 1 = confirm sure, 2 = type delete
  const [deleteConfirmText, setDeleteConfirmText] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const restoreInputRef = useRef(null);

  const isSuperAdmin = user?.role === 'super_admin';
  const isAdmin = user?.role === 'admin' || isSuperAdmin;

  useEffect(() => {
    if (!open || !user) return;
    const roleIsAdmin = user.role === 'admin' || user.role === 'super_admin';
    const nextSec =
      user.role === 'admin' && initialSection === 'backup'
        ? 'security'
        : initialSection || 'security';
    setSection(nextSec);
    setFullName(user.full_name || '');
    setIncomeOverride(user.monthly_income_override ? String(user.monthly_income_override) : '');
    setExistingEmi(user.existing_monthly_emi ? String(user.existing_monthly_emi) : '0');
    setMessage('');
    setError('');
    setCopiedKey(false);
    setTwoFactorAction(null);
    setTwoFactorStep(null);
    setTwoFactorEmail('');
    setTwoFactorOtp('');
    setTwoFactorDeliveryMsg('');
    setConfirmResetTx(false);
    setDeleteStep(0);
    setDeleteConfirmText('');
    if (!roleIsAdmin) {
      api
        .getBackupSnapshots()
        .then((res) => setSnapshots(res.snapshots || []))
        .catch(() => {});
    } else {
      setSnapshots([]);
    }
  }, [open, user, initialSection]);

  if (!open || !user) return null;

  async function handleSaveProfile(e) {
    e.preventDefault();
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const payload = isAdmin
        ? { full_name: fullName.trim() }
        : {
            full_name: fullName.trim(),
            monthly_income_override: incomeOverride ? parseFloat(incomeOverride) : 0,
            existing_monthly_emi: existingEmi ? parseFloat(existingEmi) : 0,
          };
      const updated = await api.updateProfile(payload);
      await onUserUpdated(updated);
      setMessage('Profile settings updated.');
    } catch (err) {
      setError(err.message || 'Failed to update profile');
    } finally {
      setBusy(false);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    setError('');
    setMessage('');
    if (newPassword.length < 4) {
      setError('New password must be at least 4 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }
    setBusy(true);
    try {
      const res = await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
        logout_other_devices: logoutOtherDevices,
      });
      if (res.access_token) {
        setToken(res.access_token);
      }
      if (res.user) {
        await onUserUpdated(res.user);
      }
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setMessage(
        logoutOtherDevices
          ? 'Password changed and all other active sessions were signed out.'
          : 'Password changed successfully.'
      );
    } catch (err) {
      setError(err.message || 'Failed to change password');
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateRecoveryKey() {
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const res = await api.regenerateRecoveryCode();
      setGeneratedKey(res.recovery_code || '');
      setCopiedKey(false);
      if (res.user) {
        await onUserUpdated(res.user);
      }
      setMessage('New recovery key generated. Copy and store it somewhere safe offline.');
    } catch (err) {
      setError(err.message || 'Failed to generate recovery key');
    } finally {
      setBusy(false);
    }
  }

  async function handleCopyKey() {
    if (!generatedKey) return;
    try {
      await navigator.clipboard.writeText(generatedKey);
      setCopiedKey(true);
      setTimeout(() => setCopiedKey(false), 2000);
    } catch {
      // ignore clipboard errors
    }
  }

  async function handleDownload(path, fallback) {
    setError('');
    setMessage('');
    setBusy(true);
    try {
      await api.downloadProtectedFile(path, fallback);
      setMessage(`Downloaded ${fallback}.`);
    } catch (err) {
      setError(err.message || 'Download failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleRestoreJsonFile(file) {
    if (!file) return;
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const res = await api.restoreJsonBackup(file);
      setMessage(
        `Restored ${res.restored_transactions} transaction(s), ${res.restored_rules} vendor rule(s), and ${res.restored_goals} goal(s) (skipped ${res.skipped_duplicate_transactions} duplicates).`
      );
      if (onWorkspaceRestored) await onWorkspaceRestored();
    } catch (err) {
      setError(err.message || 'Restore failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleRestoreSnapshot(snapId) {
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const res = await api.restoreSnapshot(snapId, 'merge');
      setMessage(
        `Recovered ${res.restored_transactions} transaction(s) from snapshot #${snapId} (skipped ${res.skipped_duplicates} duplicate(s)).`
      );
      if (onWorkspaceRestored) await onWorkspaceRestored();
    } catch (err) {
      setError(err.message || 'Snapshot recovery failed');
    } finally {
      setBusy(false);
    }
  }

  function handleStart2FA(action) {
    setError('');
    setMessage('');
    setTwoFactorAction(action);
    setTwoFactorStep('confirm_email');
    setTwoFactorEmail('');
    setTwoFactorOtp('');
    setTwoFactorDeliveryMsg('');
  }

  async function handleSend2FACode(e) {
    if (e) e.preventDefault();
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const targetAction = twoFactorAction || (user.two_factor_enabled ? 'disable' : 'enable');
      const res =
        targetAction === 'enable'
          ? await api.requestEnable2FA(twoFactorEmail.trim())
          : await api.requestDisable2FA(twoFactorEmail.trim());
      setTwoFactorStep('verify_code');
      setTwoFactorOtp('');
      setTwoFactorDeliveryMsg(
        res.message || `A 6-digit verification code has been sent to ${res.email || twoFactorEmail}.`
      );
    } catch (err) {
      setError(err.message || 'Could not send verification code');
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify2FA(e) {
    e.preventDefault();
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const targetAction = twoFactorAction || (user.two_factor_enabled ? 'disable' : 'enable');
      const res =
        targetAction === 'enable'
          ? await api.verifyEnable2FA(twoFactorOtp)
          : await api.verifyDisable2FA(twoFactorOtp);
      if (res.user) {
        await onUserUpdated(res.user);
      }
      setMessage(
        res.two_factor_enabled
          ? 'Two-factor authentication is now active on your account.'
          : 'Two-factor authentication has been turned off.'
      );
      setTwoFactorAction(null);
      setTwoFactorStep(null);
      setTwoFactorEmail('');
      setTwoFactorOtp('');
      setTwoFactorDeliveryMsg('');
    } catch (err) {
      setError(err.message || 'Verification failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleLogoutAllClick() {
    if (
      !window.confirm(
        'Log out from ALL browsers and devices? Any active session on other devices will be immediately signed out.'
      )
    ) {
      return;
    }
    setBusy(true);
    try {
      await onLogoutAllDevices();
    } catch (err) {
      setError(err.message || 'Failed to revoke all sessions');
      setBusy(false);
    }
  }

  async function handleResetTransactions() {
    setError('');
    setMessage('');
    setBusy(true);
    try {
      await api.resetTransactions();
      setConfirmResetTx(false);
      const snapRes = await api.getBackupSnapshots().catch(() => ({ snapshots: [] }));
      setSnapshots(snapRes.snapshots || []);
      if (onWorkspaceRestored) await onWorkspaceRestored();
      setMessage('All transactions cleared for a fresh upload. A recovery snapshot was saved.');
    } catch (err) {
      setError(err.message || 'Failed to reset transactions');
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteAccountFinal(e) {
    if (e) e.preventDefault();
    if (deleteConfirmText.trim().toLowerCase() !== 'delete') {
      setError('Please type "delete" to confirm permanent account and data deletion.');
      return;
    }
    setError('');
    setMessage('');
    setBusy(true);
    try {
      await api.deleteAccount(deleteConfirmText.trim());
      onLogout();
    } catch (err) {
      setError(err.message || 'Failed to delete account');
      setBusy(false);
    }
  }

  const accountDangerZone = (
    <div className="p-4 rounded-xl bg-rose-50/70 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-bold text-[#EB5B3C] flex items-center gap-1.5">
            <Trash2 className="w-4 h-4" />
            Delete Account &amp; All Data
          </h3>
          <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
            Permanently remove your account, transactions, vendor rules, savings goals, chat history, and snapshots.
          </p>
        </div>

        {deleteStep === 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setError('');
              setMessage('');
              setDeleteStep(1);
            }}
            className="px-3.5 py-2 rounded-xl bg-[#EB5B3C] hover:bg-rose-600 text-white text-xs font-bold transition disabled:opacity-50"
          >
            Delete Account &amp; Data
          </button>
        )}
      </div>

      {deleteStep === 1 && (
        <div className="p-3 rounded-xl bg-white dark:bg-[#121823] border border-rose-200 dark:border-rose-500/30 space-y-2.5 text-xs">
          <p className="font-bold text-[#111827] dark:text-white">
            Confirmation 1 of 2: Are you sure you want to permanently delete your account and all financial data?
          </p>
          <p className="text-slate-500 dark:text-slate-400">
            This action cannot be undone. Next, you will be asked to type <code className="font-bold text-[#EB5B3C]">delete</code> to confirm.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setDeleteStep(2)}
              className="px-3.5 py-1.5 rounded-lg bg-[#EB5B3C] hover:bg-rose-600 text-white font-bold transition"
            >
              Yes, Continue
            </button>
            <button
              type="button"
              onClick={() => {
                setDeleteStep(0);
                setDeleteConfirmText('');
              }}
              className="px-3.5 py-1.5 rounded-lg border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 font-semibold"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {deleteStep === 2 && (
        <form
          onSubmit={handleDeleteAccountFinal}
          className="p-3 rounded-xl bg-white dark:bg-[#121823] border border-rose-300 dark:border-rose-500/40 space-y-2.5 text-xs"
        >
          <p className="font-bold text-[#EB5B3C]">
            Confirmation 2 of 2: Type <code className="px-1.5 py-0.5 rounded bg-rose-50 dark:bg-rose-500/15">delete</code> below to confirm.
          </p>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              autoFocus
              value={deleteConfirmText}
              onChange={(e) => setDeleteConfirmText(e.target.value)}
              placeholder='Type "delete"'
              className="flex-1 px-3 py-2 rounded-lg bg-[#F8FAFC] dark:bg-[#0B0F17] border border-rose-200 dark:border-rose-500/30 text-xs text-[#111827] dark:text-white focus:outline-none focus:border-[#EB5B3C]"
            />
            <button
              type="submit"
              disabled={busy || deleteConfirmText.trim().toLowerCase() !== 'delete'}
              className="px-4 py-2 rounded-lg bg-[#EB5B3C] hover:bg-rose-600 text-white font-bold transition disabled:opacity-40"
            >
              {busy ? 'Deleting...' : 'Permanently Delete'}
            </button>
            <button
              type="button"
              onClick={() => {
                setDeleteStep(0);
                setDeleteConfirmText('');
              }}
              className="px-3 py-2 rounded-lg border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 font-semibold"
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[90vh] overflow-y-auto fin-card p-6 space-y-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-start justify-between gap-4 border-b border-[#F1F5F9] dark:border-[#1E293B] pb-4">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-tr from-[#00B386] to-[#5367FF] text-white flex items-center justify-center shrink-0">
              {user.role === 'admin' || user.role === 'super_admin' ? (
                <ShieldCheck className="w-5 h-5" />
              ) : (
                <UserIcon className="w-5 h-5" />
              )}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base sm:text-lg font-extrabold text-[#111827] dark:text-white truncate">
                  {user.full_name}
                </h2>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-[#00B386]/10 text-[#00B386]">
                  {user.role === 'super_admin' ? 'Super Admin' : user.role}
                </span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
                  Session v{user.token_version || 1}
                </span>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 truncate">{user.email}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Section Tabs */}
        <div
          className={`grid gap-1.5 p-1 rounded-xl bg-[#F1F5F9] dark:bg-[#0B0F17] ${
            user.role === 'admin' ? 'grid-cols-2' : 'grid-cols-3'
          }`}
        >
          {[
            { id: 'security', label: 'Password & Sessions', icon: Lock },
            ...(user.role === 'super_admin'
              ? [{ id: 'backup', label: 'Platform Backup', icon: Database }]
              : user.role === 'user'
                ? [{ id: 'backup', label: 'Data Backup & Recovery', icon: Database }]
                : []),
            { id: 'profile', label: 'Profile Info', icon: UserIcon },
          ].map((item) => {
            const Icon = item.icon;
            const active = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setSection(item.id);
                  setError('');
                  setMessage('');
                  setConfirmResetTx(false);
                  setTwoFactorAction(null);
                  setTwoFactorStep(null);
                  setTwoFactorEmail('');
                  setTwoFactorOtp('');
                  setTwoFactorDeliveryMsg('');
                  setDeleteStep(0);
                  setDeleteConfirmText('');
                }}
                className={`inline-flex items-center justify-center gap-1.5 py-2 px-2 rounded-lg text-xs font-semibold transition ${
                  active
                    ? 'bg-white dark:bg-[#1E293B] text-[#111827] dark:text-white shadow-sm'
                    : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </div>

        {error && (
          <div className="flex items-center gap-2 p-3 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-[#EB5B3C] text-xs font-medium">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {message && (
          <div className="flex items-center gap-2 p-3 rounded-xl bg-[#E5F8F3] dark:bg-[#00B386]/15 border border-[#00B386]/30 text-[#065F46] dark:text-[#A7F3D0] text-xs font-medium">
            <CheckCircle2 className="w-4 h-4 text-[#00B386] shrink-0" />
            <span>{message}</span>
          </div>
        )}

        {/* TAB 1: Password Reset & Sessions */}
        {section === 'security' && (
          <div className="space-y-5">
            {/* Change Password Form */}
            <form onSubmit={handleChangePassword} className="fin-subcard p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
                  <KeyRound className="w-4 h-4 text-[#5367FF]" />
                  Change / Reset Password
                </h3>
                <span className="text-[11px] text-slate-400">Encrypted</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <PasswordInput
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="Current password"
                  className="w-full pl-3 pr-9 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
                />
                <PasswordInput
                  required
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="New password"
                  className="w-full pl-3 pr-9 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
                />
                <PasswordInput
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Confirm new password"
                  className="w-full pl-3 pr-9 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
                />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={logoutOtherDevices}
                    onChange={(e) => setLogoutOtherDevices(e.target.checked)}
                    className="rounded border-slate-300 text-[#00B386]"
                  />
                  Sign out all other devices on change
                </label>

                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-2 rounded-xl bg-[#5367FF] hover:bg-indigo-600 text-white text-xs font-bold transition disabled:opacity-50"
                >
                  Update Password
                </button>
              </div>
            </form>

            {/* Offline Recovery Key */}
            <div className="fin-subcard p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 text-amber-500" />
                    Account Recovery Key (For Forgotten Password)
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    Status:{' '}
                    <strong className={user.has_recovery_code ? 'text-[#00B386]' : 'text-amber-500'}>
                      {user.has_recovery_code ? 'Configured' : 'Not generated yet'}
                    </strong>{' '}
                    · Use this key on the Login screen if you ever forget your password.
                  </p>
                </div>

                <button
                  type="button"
                  disabled={busy}
                  onClick={handleGenerateRecoveryKey}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold transition disabled:opacity-50"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  {user.has_recovery_code ? 'Rotate Recovery Key' : 'Generate Recovery Key'}
                </button>
              </div>

              {generatedKey && (
                <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-300 dark:border-amber-700/50 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-[10px] font-bold uppercase tracking-wider text-amber-700 dark:text-amber-400">
                      Save This Key Now (Shown Once)
                    </div>
                    <code className="text-sm font-extrabold tracking-wider text-slate-900 dark:text-white">
                      {generatedKey}
                    </code>
                  </div>
                  <button
                    type="button"
                    onClick={handleCopyKey}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-amber-300 dark:border-slate-700 text-xs font-bold text-slate-700 dark:text-slate-200"
                  >
                    {copiedKey ? <Check className="w-3.5 h-3.5 text-[#00B386]" /> : <Copy className="w-3.5 h-3.5" />}
                    {copiedKey ? 'Copied' : 'Copy'}
                  </button>
                </div>
              )}
            </div>

            {/* Two-Factor Authentication (Email One-Time Code) */}
            <div className="fin-subcard p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
                    <ShieldCheck
                      className={`w-4 h-4 ${
                        user.two_factor_enabled ? 'text-[#00B386]' : 'text-[#5367FF]'
                      }`}
                    />
                    Two-Factor Authentication (Email Code)
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        user.two_factor_enabled
                          ? 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]'
                          : 'bg-slate-200/70 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                      }`}
                    >
                      {user.two_factor_enabled ? 'Enabled' : 'Off'}
                    </span>
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    Require a 6-digit one-time code sent to <strong>{user.email}</strong> on every login.
                  </p>
                </div>

                {!twoFactorStep && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleStart2FA(user.two_factor_enabled ? 'disable' : 'enable')}
                    className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold transition disabled:opacity-50 ${
                      user.two_factor_enabled
                        ? 'border border-rose-200 dark:border-rose-500/30 bg-rose-50 dark:bg-rose-500/15 text-[#EB5B3C]'
                        : 'bg-[#5367FF] hover:bg-indigo-600 text-white'
                    }`}
                  >
                    {user.two_factor_enabled ? 'Disable 2FA' : 'Activate 2FA'}
                  </button>
                )}
              </div>

              {twoFactorStep === 'confirm_email' && (
                <form
                  onSubmit={handleSend2FACode}
                  className="p-3 rounded-xl bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] space-y-2.5 text-xs"
                >
                  <p className="text-slate-600 dark:text-slate-300 font-medium">
                    Confirm your registered email address to receive a one-time verification code:
                  </p>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      type="email"
                      required
                      autoFocus
                      value={twoFactorEmail}
                      onChange={(e) => setTwoFactorEmail(e.target.value)}
                      placeholder="Re-enter your account email"
                      className="flex-1 px-3 py-2 rounded-lg bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
                    />
                    <button
                      type="submit"
                      disabled={busy || !twoFactorEmail.trim()}
                      className="px-4 py-2 rounded-lg bg-[#5367FF] hover:bg-indigo-600 text-white font-bold transition disabled:opacity-50"
                    >
                      {busy ? 'Sending...' : 'Send Code to Email'}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setTwoFactorAction(null);
                        setTwoFactorStep(null);
                        setTwoFactorEmail('');
                      }}
                      className="px-3 py-2 rounded-lg text-slate-500 font-semibold"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              )}

              {twoFactorStep === 'verify_code' && (
                <form
                  onSubmit={handleVerify2FA}
                  className="p-3 rounded-xl bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] space-y-2.5 text-xs"
                >
                  <div className="text-[#065F46] dark:text-[#A7F3D0] font-semibold">
                    {twoFactorDeliveryMsg}
                  </div>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      type="text"
                      required
                      autoFocus
                      maxLength={10}
                      value={twoFactorOtp}
                      onChange={(e) => setTwoFactorOtp(e.target.value)}
                      placeholder="Enter 6-digit code from your email"
                      className="flex-1 px-3 py-2 rounded-lg bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs font-bold tracking-widest text-[#111827] dark:text-white"
                    />
                    <button
                      type="submit"
                      disabled={busy || !twoFactorOtp.trim()}
                      className="px-4 py-2 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white font-bold transition disabled:opacity-50"
                    >
                      {twoFactorAction === 'enable' ? 'Verify & Activate' : 'Verify & Disable'}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleSend2FACode()}
                      className="px-3 py-2 rounded-lg border border-[#E2E8F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 font-semibold"
                    >
                      Resend
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setTwoFactorAction(null);
                        setTwoFactorStep(null);
                        setTwoFactorEmail('');
                        setTwoFactorOtp('');
                        setTwoFactorDeliveryMsg('');
                      }}
                      className="px-3 py-2 rounded-lg text-slate-500 font-semibold"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              )}
            </div>

            {/* Session Controls: Logout & Logout All Devices */}
            <div className="fin-subcard p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h3 className="text-sm font-bold text-[#111827] dark:text-white">
                  Session &amp; Stolen-Device Controls
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Lost a phone or shared computer? Revoke every active token immediately.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={onLogout}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#121823] text-xs font-bold text-slate-700 dark:text-slate-200 hover:border-slate-400 transition"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  Logout
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleLogoutAllClick}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#EB5B3C] hover:bg-rose-600 text-white text-xs font-bold transition disabled:opacity-50"
                >
                  <ShieldAlert className="w-3.5 h-3.5" />
                  Logout All Devices
                </button>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: Data Backup & Recovery (User) / Platform Backup (Super Admin) */}
        {section === 'backup' && (isSuperAdmin || !isAdmin) && (
          <div className="space-y-4">
            {isSuperAdmin ? (
              <div className="fin-subcard p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-1.5">
                      <Database className="w-4 h-4 text-[#5367FF]" />
                      Platform Disaster-Recovery Backup
                    </h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                      Super Admin export of platform accounts, categories, goals metadata, UPI payment logs, and support inquiries.
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      handleDownload('/admin/backup/platform-export', 'finco_platform_backup.json')
                    }
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#5367FF] hover:bg-indigo-600 text-white text-xs font-bold transition disabled:opacity-50"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Download Platform Backup (JSON)
                  </button>
                </div>
                <p className="text-[11px] text-slate-400">
                  Account creation, role changes, and deletions are managed exclusively by Super Admin from Dashboard → User &amp; Admin Access Control.
                </p>
              </div>
            ) : (
              <>
                <div className="fin-subcard p-4 space-y-3">
                  <h3 className="text-sm font-bold text-[#111827] dark:text-white">
                    Export &amp; Restore Personal Financial Data
                  </h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Download an offline backup of all your transactions, custom vendor rules, and goals, or restore from a saved JSON backup anytime.
                  </p>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleDownload('/backup/export', 'finco_backup.json')}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold transition disabled:opacity-50"
                    >
                      <FileJson className="w-3.5 h-3.5" />
                      Download Full Backup (JSON)
                    </button>

                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleDownload('/backup/export-csv', 'finco_transactions.csv')}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#121823] text-xs font-bold text-slate-700 dark:text-slate-200 hover:border-[#00B386] transition"
                    >
                      <FileSpreadsheet className="w-3.5 h-3.5 text-[#00B386]" />
                      Export Transactions (CSV)
                    </button>

                    <input
                      ref={restoreInputRef}
                      type="file"
                      accept=".json"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        handleRestoreJsonFile(f);
                        e.target.value = '';
                      }}
                    />
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => restoreInputRef.current?.click()}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#5367FF] hover:bg-indigo-600 text-white text-xs font-bold transition disabled:opacity-50"
                    >
                      <Upload className="w-3.5 h-3.5" />
                      Restore JSON Backup
                    </button>
                  </div>
                </div>

                <div className="fin-subcard p-4 space-y-3">
                  <div>
                    <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-1.5">
                      <RotateCcw className="w-4 h-4 text-amber-500" />
                      Recent Pre-Reset / Pre-Replace Snapshots
                    </h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Finco automatically saves up to 3 recovery snapshots whenever you Reset or Start Fresh on upload.
                    </p>
                  </div>

                  {snapshots.length > 0 ? (
                    <div className="space-y-2">
                      {snapshots.map((snap) => (
                        <div
                          key={snap.id}
                          className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
                        >
                          <div>
                            <span className="font-bold text-slate-900 dark:text-white">
                              Snapshot #{snap.id}
                            </span>{' '}
                            · <span>{snap.row_count} transactions</span> ·{' '}
                            <span className="text-slate-500">
                              {snap.reason === 'upload_replace' ? 'Before Start Fresh' : 'Before Reset'}
                            </span>
                            <div className="text-[11px] text-slate-400">
                              {snap.created_at ? parseUtcDate(snap.created_at)?.toLocaleString() || '' : ''}
                            </div>
                          </div>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleRestoreSnapshot(snap.id)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#00B386]/10 text-[#00B386] hover:bg-[#00B386] hover:text-white font-bold transition"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            Restore
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-xs text-slate-400 py-2">
                      No automatic reset/replace snapshots saved yet.
                    </div>
                  )}
                </div>

                {/* Reset for New Transactions */}
                <div className="fin-subcard p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-[#111827] dark:text-white">
                        Reset for New Transactions
                      </h3>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        Clear all current transactions to start fresh with a new statement (saves a snapshot first).
                      </p>
                    </div>
                    {!confirmResetTx && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setError('');
                          setMessage('');
                          setConfirmResetTx(true);
                        }}
                        className="px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold transition disabled:opacity-50"
                      >
                        Reset Transactions
                      </button>
                    )}
                  </div>
                  {confirmResetTx && (
                    <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-700/50 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-bold text-[#111827] dark:text-white">
                        Are you sure you want to reset all transactions for a new upload?
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={handleResetTransactions}
                          className="px-3 py-1.5 rounded-lg bg-[#EB5B3C] hover:bg-rose-600 text-white font-bold disabled:opacity-50"
                        >
                          Yes, Reset All
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmResetTx(false)}
                          className="px-3 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 font-semibold"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {accountDangerZone}
              </>
            )}
          </div>
        )}

        {/* TAB 3: Profile Info */}
        {section === 'profile' && (
          <div className="space-y-4">
          <form onSubmit={handleSaveProfile} className="fin-subcard p-4 space-y-3">
            <h3 className="text-sm font-bold text-[#111827] dark:text-white">
              {isAdmin ? 'Administrator Account Details' : 'Account & Income Preferences'}
            </h3>
            <div className={`grid grid-cols-1 ${isAdmin ? 'sm:grid-cols-2' : 'sm:grid-cols-3'} gap-3`}>
              <div>
                <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
                />
              </div>
              {isAdmin ? (
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                    Access Role
                  </label>
                  <div className="px-3 py-2 rounded-lg bg-slate-100 dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs font-bold text-[#111827] dark:text-white">
                    {isSuperAdmin ? 'Super Admin (Full Governance)' : 'Admin (Operations & Support)'}
                  </div>
                </div>
              ) : (
                <>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                      Monthly Income Override
                    </label>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={incomeOverride}
                      onChange={(e) => setIncomeOverride(e.target.value)}
                      placeholder="Auto-detect"
                      className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500 mb-1">
                      Existing Monthly EMI
                    </label>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={existingEmi}
                      onChange={(e) => setExistingEmi(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white"
                    />
                  </div>
                </>
              )}
            </div>
            <div className="flex justify-end pt-1">
              <button
                type="submit"
                disabled={busy}
                className="px-4 py-2 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold transition disabled:opacity-50"
              >
                Save Profile
              </button>
            </div>
          </form>
          {isAdmin ? (
            <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-xs text-slate-500 dark:text-slate-400">
              {isSuperAdmin
                ? 'Protected Super Admin account: cannot be self-deleted. Use Dashboard → User & Admin Access Control to create, revoke, or delete Admin and User accounts.'
                : 'Admin account lifecycle (role promotion, revocation, or deletion) is managed exclusively by Super Admin (finco@superadmin.in).'}
            </div>
          ) : (
            accountDangerZone
          )}
          </div>
        )}
      </div>
    </div>
  );
}

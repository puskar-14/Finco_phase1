import React, { useEffect, useRef, useState } from 'react';
import {
  Bell,
  Calendar,
  CheckCheck,
  CheckCircle2,
  FileSpreadsheet,
  MessageSquare,
  QrCode,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  UserCheck,
  X,
} from 'lucide-react';

import { parseUtcDate } from '../utils/date';

function notificationIcon(kind) {
  switch (kind) {
    case 'goal_completed':
      return { Icon: Target, cls: 'text-[#00B386] bg-[#E5F8F3] dark:bg-[#00B386]/15' };
    case 'goal_payment':
    case 'admin_payment_review':
      return { Icon: QrCode, cls: 'text-[#5367FF] bg-[#EEF0FF] dark:bg-[#5367FF]/15' };
    case 'goal_reminder':
      return { Icon: Calendar, cls: 'text-orange-600 bg-orange-50 dark:bg-orange-500/15 dark:text-orange-300' };
    case 'inquiry_update':
    case 'inquiry_new':
      return { Icon: MessageSquare, cls: 'text-amber-600 bg-amber-50 dark:bg-amber-500/15 dark:text-amber-300' };
    case 'statement_upload':
      return { Icon: FileSpreadsheet, cls: 'text-cyan-600 bg-cyan-50 dark:bg-cyan-500/15 dark:text-cyan-300' };
    case 'profile_update':
      return { Icon: UserCheck, cls: 'text-emerald-600 bg-emerald-50 dark:bg-emerald-500/15 dark:text-emerald-300' };
    case 'admin_audit':
      return { Icon: ShieldCheck, cls: 'text-[#5367FF] bg-[#EEF0FF] dark:bg-[#5367FF]/20 dark:text-indigo-300' };
    default:
      return { Icon: Sparkles, cls: 'text-[#00B386] bg-[#E5F8F3] dark:bg-[#00B386]/15' };
  }
}

function formatTimeAgo(isoStr) {
  const dt = parseUtcDate(isoStr);
  if (!dt) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - dt.getTime()) / 1000));
  if (diffSec < 60) return 'Just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return dt.toLocaleDateString();
}

export default function NotificationBell({
  notificationsData,
  toastNotification,
  onDismissToast,
  onMarkRead,
  onMarkAllRead,
  onClearAll,
  onNavigateTab,
}) {
  const [open, setOpen] = useState(false);
  const panelRef = useRef(null);

  const items = notificationsData?.items || [];
  const unreadCount = Number(notificationsData?.unread_count || 0);

  useEffect(() => {
    if (!open) return;
    function handleOutside(e) {
      if (panelRef.current && !panelRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    function handleKey(e) {
      if (e.key === 'Escape') setOpen(false);
    }
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKey);
    };
  }, [open]);

  function handleTogglePanel() {
    const nextOpen = !open;
    setOpen(nextOpen);
    if (nextOpen) {
      if (unreadCount > 0 && onMarkAllRead) {
        onMarkAllRead();
      }
      if (toastNotification && onDismissToast) {
        onDismissToast();
      }
    }
  }

  async function handleItemClick(notif) {
    setOpen(false);
    if (!notif.is_read && onMarkRead) {
      await onMarkRead(notif.id);
    }
    if (notif.target_tab && onNavigateTab) {
      onNavigateTab(notif.target_tab);
    }
  }

  return (
    <>
      <div className="relative" ref={panelRef}>
        <button
          type="button"
          onClick={handleTogglePanel}
          title={unreadCount > 0 ? `${unreadCount} unread notification(s)` : 'Notifications'}
          className={`relative p-2 rounded-full border transition ${
            open
              ? 'bg-[#E5F8F3] dark:bg-[#00B386]/15 border-[#00B386] text-[#009E76] dark:text-[#00D09C]'
              : 'bg-[#F8FAFC] dark:bg-[#0B0F17] border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 hover:border-[#00B386]'
          }`}
        >
          <Bell className="w-4 h-4" />
          {unreadCount > 0 && (
            <span className="absolute -top-1 -right-1 min-w-[17px] h-[17px] px-1 rounded-full bg-[#EB5B3C] text-white text-[10px] font-extrabold flex items-center justify-center tabular-nums shadow-sm">
              {unreadCount > 9 ? '9+' : unreadCount}
            </span>
          )}
        </button>

        {open && (
          <div className="absolute right-0 mt-2 w-80 sm:w-96 fin-card shadow-2xl border border-[#E5E9F0] dark:border-[#1E293B] z-50 overflow-hidden">
            <div className="px-4 py-3 border-b border-[#F1F5F9] dark:border-[#1E293B] flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-extrabold text-[#111827] dark:text-white">
                  Notifications
                </span>
                {unreadCount > 0 && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C] tabular-nums">
                    {unreadCount} new
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2 text-[11px]">
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={onMarkAllRead}
                    className="inline-flex items-center gap-1 font-semibold text-[#5367FF] hover:underline"
                  >
                    <CheckCheck className="w-3.5 h-3.5" />
                    Mark read
                  </button>
                )}
                {items.length > 0 && (
                  <button
                    type="button"
                    onClick={onClearAll}
                    title="Clear all notifications"
                    className="inline-flex items-center gap-1 font-semibold text-slate-400 hover:text-[#EB5B3C]"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Clear
                  </button>
                )}
              </div>
            </div>

            <div className="max-h-80 overflow-y-auto divide-y divide-[#F1F5F9] dark:divide-[#1E293B]">
              {items.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400 space-y-1">
                  <CheckCircle2 className="w-6 h-6 mx-auto text-slate-300 dark:text-slate-600" />
                  <p className="font-semibold">No notification received yet.</p>
                  <p className="text-[11px]">
                    Updates on approvals, inquiries, role changes, goals, and uploads will appear here.
                  </p>
                </div>
              ) : (
                items.map((notif) => {
                  const { Icon, cls } = notificationIcon(notif.kind);
                  return (
                    <button
                      key={notif.id}
                      type="button"
                      onClick={() => handleItemClick(notif)}
                      className={`w-full px-4 py-3 text-left flex items-start gap-3 transition hover:bg-[#F8FAFC] dark:hover:bg-[#1E293B]/50 ${
                        notif.is_read ? 'opacity-75' : 'bg-[#E5F8F3]/25 dark:bg-[#00B386]/5'
                      }`}
                    >
                      <div className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 mt-0.5 ${cls}`}>
                        <Icon className="w-4 h-4" />
                      </div>
                      <div className="flex-1 min-w-0 space-y-0.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-[#111827] dark:text-white truncate">
                            {notif.title}
                          </span>
                          {!notif.is_read && (
                            <span className="w-2 h-2 rounded-full bg-[#00B386] shrink-0" />
                          )}
                        </div>
                        <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-snug line-clamp-2">
                          {notif.message}
                        </p>
                        <div className="text-[10px] text-slate-400 pt-0.5">
                          {formatTimeAgo(notif.created_at)}
                        </div>
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </div>
        )}
      </div>

      {/* Live Toast Banner for Newly Arrived Notification */}
      {toastNotification && (
        <div className="fixed bottom-5 left-5 z-50 max-w-sm fin-card p-3.5 shadow-2xl border border-[#00B386]/40 flex items-start gap-3">
          {(() => {
            const { Icon, cls } = notificationIcon(toastNotification.kind);
            return (
              <div className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 ${cls}`}>
                <Icon className="w-4 h-4" />
              </div>
            );
          })()}
          <div className="flex-1 min-w-0 text-xs">
            <div className="font-bold text-[#111827] dark:text-white truncate">
              {toastNotification.title}
            </div>
            <p className="text-[11px] text-slate-600 dark:text-slate-300 mt-0.5 line-clamp-2">
              {toastNotification.message}
            </p>
            {toastNotification.target_tab && (
              <button
                type="button"
                onClick={async () => {
                  const target = toastNotification.target_tab;
                  const id = toastNotification.id;
                  onDismissToast();
                  if (!toastNotification.is_read && onMarkRead) await onMarkRead(id);
                  if (onNavigateTab) onNavigateTab(target);
                }}
                className="mt-1 text-[11px] font-bold text-[#5367FF] hover:underline"
              >
                View update →
              </button>
            )}
          </div>
          <button
            type="button"
            onClick={onDismissToast}
            className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-0.5"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
    </>
  );
}

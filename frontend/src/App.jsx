import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  BarChart3,
  Bot,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Database,
  HelpCircle,
  Home,
  KeyRound,
  LayoutDashboard,
  ListFilter,
  LogOut,
  Moon,
  PiggyBank,
  Play,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Sun,
  Target,
  TrendingUp,
  User as UserIcon,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { api, getToken, setToken } from './api';
import {
  isSoundEnabled,
  setSoundEnabled,
  playSoftClick,
  playSuccessChime,
} from './utils/sound';
import WaitingLounge from './components/WaitingLounge';
import AuthView from './components/AuthView';
import HomeOverview from './components/HomeOverview';
import Dashboard from './components/Dashboard';
import TransactionsPanel from './components/TransactionsPanel';
import ExpenseCharts from './components/ExpenseCharts';
import AiFinanceScore from './components/AiFinanceScore';
import LoanAdvisor from './components/LoanAdvisor';
import GoalsPlanner from './components/GoalsPlanner';
import AiChatbot from './components/AiChatbot';
import AdminConsole from './components/AdminConsole';
import AdminDashboard from './components/AdminDashboard';
import ProfileModal from './components/ProfileModal';
import MotionIntro from './components/MotionIntro';
import HelpFaqSection from './components/HelpFaqSection';
import NotificationBell from './components/NotificationBell';

export default function App() {
  const [showIntro, setShowIntro] = useState(true);
  const [introMode, setIntroMode] = useState('startup');
  const [introRunKey, setIntroRunKey] = useState(0);
  const handleIntroComplete = useCallback(() => setShowIntro(false), []);

  const [theme, setTheme] = useState(() => localStorage.getItem('finai_theme') || 'light');
  const [soundOn, setSoundOn] = useState(() => isSoundEnabled());
  const [currency, setCurrency] = useState(() => localStorage.getItem('finai_currency') || '$');
  const [user, setUser] = useState(null);
  const [bootstrapping, setBootstrapping] = useState(true);
  const [activeTab, setActiveTab] = useState(
    () => sessionStorage.getItem('finai_active_tab') || 'overview'
  );
  const [txParams, setTxParams] = useState(() => {
    try {
      const saved = sessionStorage.getItem('finai_tx_params');
      if (saved) return JSON.parse(saved);
    } catch {
      // ignore parse errors
    }
    return {
      group_status: 'all',
      sort_order: 'asc',
      category: 'all',
      search: '',
      page: 1,
      page_size: 50,
    };
  });
  const [sortOrder, setSortOrder] = useState(txParams.sort_order || 'asc');

  const [categories, setCategories] = useState([]);
  const [transactionsData, setTransactionsData] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [goalsData, setGoalsData] = useState(null);
  const [notificationsData, setNotificationsData] = useState({ unread_count: 0, items: [] });
  const [toastNotification, setToastNotification] = useState(null);
  const lastSeenNotifIdRef = useRef(0);
  const [loadingData, setLoadingData] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const [profileSection, setProfileSection] = useState('security');
  const [adminPortalSection, setAdminPortalSection] = useState(null);
  const profileMenuRef = useRef(null);
  const slideNavRef = useRef(null);

  function scrollSlideNav(direction) {
    if (!slideNavRef.current) return;
    slideNavRef.current.scrollBy({ left: direction * 220, behavior: 'smooth' });
  }

  useEffect(() => {
    function handleGlobalClick(e) {
      const btn = e.target?.closest?.('button, [role="button"]');
      if (!btn || btn.disabled || btn.dataset.noClickSound === 'true') return;
      playSoftClick();
    }
    document.addEventListener('click', handleGlobalClick, true);
    return () => document.removeEventListener('click', handleGlobalClick, true);
  }, []);

  useEffect(() => {
    if (!showProfileMenu) return;
    function handleOutside(e) {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target)) {
        setShowProfileMenu(false);
      }
    }
    function handleKey(e) {
      if (e.key === 'Escape') setShowProfileMenu(false);
    }
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKey);
    };
  }, [showProfileMenu]);

  function openProfileSection(sec) {
    setShowProfileMenu(false);
    setProfileSection(sec);
    setShowProfile(true);
  }

  useEffect(() => {
    sessionStorage.setItem('finai_active_tab', activeTab);
  }, [activeTab]);

  useEffect(() => {
    try {
      sessionStorage.setItem('finai_tx_params', JSON.stringify(txParams));
    } catch {
      // ignore
    }
  }, [txParams]);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    localStorage.setItem('finai_theme', theme);
  }, [theme]);

  useEffect(() => {
    localStorage.setItem('finai_currency', currency);
  }, [currency]);

  const fetchNotifications = useCallback(async (showToastOnNew = false) => {
    const reqToken = getToken();
    if (!reqToken) return;
    try {
      const res = await api.getNotifications(40);
      if (getToken() !== reqToken) return;
      setNotificationsData(res);
      const newestUnread = (res?.items || []).find((n) => !n.is_read);
      if (newestUnread) {
        if (
          showToastOnNew &&
          lastSeenNotifIdRef.current > 0 &&
          newestUnread.id > lastSeenNotifIdRef.current
        ) {
          setToastNotification(newestUnread);
        }
        if (newestUnread.id > lastSeenNotifIdRef.current) {
          lastSeenNotifIdRef.current = newestUnread.id;
        }
      } else if ((res?.items || []).length > 0 && lastSeenNotifIdRef.current === 0) {
        lastSeenNotifIdRef.current = res.items[0].id;
      }
    } catch {
      // ignore transient notification polling errors
    }
  }, []);

  const loadWorkspace = useCallback(
    async (overrideParams = null) => {
      const reqToken = getToken();
      if (!reqToken) return;
      const effectiveParams = overrideParams && typeof overrideParams === 'object' ? overrideParams : txParams;
      setLoadingData(true);
      try {
        const [cats, txs, dash, goals, notifs] = await Promise.all([
          api.getCategories(),
          api.getTransactions(effectiveParams),
          api.getDashboard({ currency }),
          api.getGoals({ currency }).catch(() => null),
          api.getNotifications(40).catch(() => null),
        ]);
        if (getToken() !== reqToken) return;
        setCategories(cats);
        setTransactionsData(txs);
        setDashboard(dash);
        if (goals) setGoalsData(goals);
        if (notifs) {
          setNotificationsData(notifs);
          const newest = (notifs.items || [])[0];
          if (newest && lastSeenNotifIdRef.current === 0) {
            lastSeenNotifIdRef.current = newest.id;
          }
        }
      } catch (err) {
        console.error('Failed to load workspace:', err);
      } finally {
        setLoadingData(false);
      }
    },
    [txParams, currency]
  );

  useEffect(() => {
    if (user) {
      api.getDashboard({ currency }).then(setDashboard).catch(() => {});
      api.getGoals({ currency }).then(setGoalsData).catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currency]);

  useEffect(() => {
    if (user && (activeTab === 'overview' || activeTab === 'dashboard')) {
      api.getGoals({ currency }).then(setGoalsData).catch(() => {});
    }
    if (user) {
      fetchNotifications(true);
    }
  }, [activeTab, user, currency, fetchNotifications]);

  useEffect(() => {
    if (!user) return undefined;
    const timer = setInterval(() => {
      fetchNotifications(true);
    }, 25000);
    return () => clearInterval(timer);
  }, [user, fetchNotifications]);

  useEffect(() => {
    if (!toastNotification) return undefined;
    const timer = setTimeout(() => setToastNotification(null), 6000);
    return () => clearTimeout(timer);
  }, [toastNotification]);

  useEffect(() => {
    async function init() {
      const token = getToken();
      if (!token) {
        localStorage.removeItem('finco_cached_user');
        setBootstrapping(false);
        // Pre-warm backend & DB while user is on the login screen
        api.health().catch(() => {});
        return;
      }

      // Restore cached user immediately so skipping intro never flashes the login page
      try {
        const cached = localStorage.getItem('finco_cached_user');
        if (cached) setUser(JSON.parse(cached));
      } catch {
        // ignore parse errors
      }

      // Retry briefly on transient network/502 errors during backend startup
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          const me = await api.me();
          setUser(me);
          localStorage.setItem('finco_cached_user', JSON.stringify(me));
          await loadWorkspace(txParams);
          break;
        } catch (err) {
          if (err?.status === 401 || err?.status === 403) {
            setToken(null);
            localStorage.removeItem('finco_cached_user');
            setUser(null);
            break;
          }
          if (attempt < 2) {
            await new Promise((r) => setTimeout(r, 600));
          }
        }
      }
      setBootstrapping(false);
    }
    init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleTxParamsChange(patch) {
    const next = { ...txParams, ...patch };
    setTxParams(next);
    setSortOrder(next.sort_order);
    const txs = await api.getTransactions(next);
    setTransactionsData(txs);
  }

  function resetLocalSessionState() {
    setUser(null);
    setDashboard(null);
    setTransactionsData(null);
    setGoalsData(null);
    setNotificationsData({ unread_count: 0, items: [] });
    setToastNotification(null);
    lastSeenNotifIdRef.current = 0;
    setShowProfileMenu(false);
    setShowProfile(false);
    sessionStorage.removeItem('finai_active_tab');
    sessionStorage.removeItem('finai_tx_params');
    setActiveTab('overview');
  }

  function handleLogout() {
    setToken(null);
    localStorage.removeItem('finco_cached_user');
    resetLocalSessionState();
  }

  // Keep tabs synchronized if another tab switches account or logs out
  useEffect(() => {
    async function handleStorageChange(e) {
      if (e.key !== 'finai_token' || e.newValue === e.oldValue) return;
      if (!e.newValue) {
        resetLocalSessionState();
        return;
      }
      setNotificationsData({ unread_count: 0, items: [] });
      setToastNotification(null);
      lastSeenNotifIdRef.current = 0;
      setDashboard(null);
      setTransactionsData(null);
      setGoalsData(null);
      try {
        const me = await api.me();
        if (getToken() !== e.newValue) return;
        setUser(me);
        localStorage.setItem('finco_cached_user', JSON.stringify(me));
        setActiveTab('overview');
        loadWorkspace();
      } catch {
        // ignore transient sync error
      }
    }
    window.addEventListener('storage', handleStorageChange);
    return () => window.removeEventListener('storage', handleStorageChange);
  }, [loadWorkspace]);

  async function handleLogoutAllDevices() {
    try {
      await api.logoutAllDevices();
    } catch {
      // ignore if token already expired
    } finally {
      handleLogout();
    }
  }

  if (bootstrapping && !user) {
    return (
      <>
        {showIntro && (
          <MotionIntro key={introRunKey} theme={theme} onComplete={handleIntroComplete} />
        )}
        <div className="min-h-screen bg-[#F7F9FC] dark:bg-[#0B0F17] flex items-center justify-center py-8">
          <WaitingLounge
            title="Starting Finco Workspace"
            subtitle="Checking session & connecting to your financial coach..."
          />
        </div>
      </>
    );
  }

  if (!user) {
    return (
      <>
        {showIntro && (
          <MotionIntro key={introRunKey} theme={theme} onComplete={handleIntroComplete} />
        )}
        <AuthView
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
          onAuthSuccess={(loggedInUser) => {
            if (typeof window !== 'undefined' && window.location.hash) {
              window.history.replaceState(null, '', window.location.pathname + window.location.search);
            }
            setNotificationsData({ unread_count: 0, items: [] });
            setToastNotification(null);
            lastSeenNotifIdRef.current = 0;
            setUser(loggedInUser);
            localStorage.setItem('finco_cached_user', JSON.stringify(loggedInUser));
            setActiveTab('overview');
            loadWorkspace();
          }}
        />
      </>
    );
  }

  const isAdmin = user.role === 'admin' || user.role === 'super_admin';
  const adminHiddenTabs = new Set(['transactions', 'charts', 'goals', 'advisor', 'dashboard', 'help']);
  const currentTab = isAdmin && adminHiddenTabs.has(activeTab) ? 'overview' : activeTab;
  const navigateTab = (nextTab) => {
    if (isAdmin && adminHiddenTabs.has(nextTab)) {
      setActiveTab('admin');
      return;
    }
    setActiveTab(nextTab);
  };

  const tabs = isAdmin
    ? [
        { id: 'overview', label: 'Home', icon: Home },
        { id: 'admin', label: 'Dashboard', icon: LayoutDashboard },
        { id: 'chat', label: 'Ask AI', icon: Bot },
      ]
    : [
        { id: 'overview', label: 'Home', icon: Home },
        { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
        {
          id: 'transactions',
          label: 'Transactions',
          count: transactionsData?.counts?.total ?? 0,
          icon: ListFilter,
          badge: transactionsData?.counts?.uncategorised || 0,
        },
        { id: 'charts', label: 'Graphs & Spend', icon: BarChart3 },
        { id: 'goals', label: 'Goals', icon: Target },
        { id: 'advisor', label: 'AI Score', icon: PiggyBank },
        { id: 'chat', label: 'Ask AI', icon: Bot },
      ];

  const displayFirstName = (user.full_name || user.email || 'User').trim().split(/\s+/)[0];
  const userInitials = (user.full_name || user.email || 'U')
    .trim()
    .split(/\s+/)
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <>
      {showIntro && (
        <MotionIntro
          key={introRunKey}
          theme={theme}
          mode={introMode}
          dashboard={dashboard}
          goalsData={goalsData}
          user={user}
          currency={currency}
          onComplete={handleIntroComplete}
        />
      )}
      <div className="min-h-screen bg-[#F7F9FC] dark:bg-[#0B0F17] text-[#111827] dark:text-slate-100 flex flex-col">
      {/* Groww / Sahi Style Sticky Navbar */}
      <header className="sticky top-0 z-30 bg-white/95 dark:bg-[#121823]/95 backdrop-blur-md border-b border-[#E5E9F0] dark:border-[#1E293B]">
        <div className="max-w-[1440px] mx-auto px-3 sm:px-5 h-16 flex items-center justify-between gap-3">
          {/* Fixed Brand Logo */}
          <button
            type="button"
            onClick={() => setActiveTab('overview')}
            title="Go to Finco Home"
            className="flex items-center gap-2 shrink-0 cursor-pointer hover:opacity-90 transition"
          >
            <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-[#00B386] to-[#5367FF] flex items-center justify-center shadow-sm">
              <TrendingUp className="w-4 h-4 text-white" />
            </div>
            <span className="text-lg font-extrabold tracking-tight text-[#111827] dark:text-white">
              Fin<span className="text-[#00B386]">co</span>
            </span>
          </button>

          {/* Center Nav Tabs (Full Screen) */}
          <nav className="hidden xl:flex items-center gap-1 flex-1 min-w-0 overflow-x-auto [scrollbar-width:none] [-ms-overflow-style:none] [&::-webkit-scrollbar]:hidden">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const active = currentTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => navigateTab(tab.id)}
                  className={`relative inline-flex items-center gap-1 px-2 py-1.5 rounded-lg text-xs font-semibold transition whitespace-nowrap shrink-0 ${
                    active
                      ? 'text-[#00B386] bg-[#E5F8F3]/70 dark:bg-[#00B386]/15'
                      : 'text-slate-600 dark:text-slate-400 hover:text-[#111827] dark:hover:text-white hover:bg-slate-100/70 dark:hover:bg-slate-800/50'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  <span>{tab.label}</span>
                  {typeof tab.count === 'number' && (
                    <span className="text-[11px] opacity-75 tabular-nums">({tab.count})</span>
                  )}
                  {tab.badge > 0 && (
                    <span className="ml-0.5 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300 tabular-nums">
                      {tab.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Right: Currency, Summary, Theme, Short Profile */}
          <div className="flex items-center gap-1.5 shrink-0">
            <div className="hidden sm:flex items-center rounded-full bg-[#F1F5F9] dark:bg-[#0B0F17] p-0.5 border border-[#E5E9F0] dark:border-[#1E293B]">
              {['$', '₹'].map((sym) => (
                <button
                  key={sym}
                  type="button"
                  onClick={() => setCurrency(sym)}
                  className={`px-2 py-1 rounded-full text-[11px] font-bold transition ${
                    currency === sym
                      ? 'bg-white dark:bg-[#1E293B] text-[#111827] dark:text-white shadow-sm'
                      : 'text-slate-500 dark:text-slate-400'
                  }`}
                >
                  {sym}
                </button>
              ))}
            </div>

            {!isAdmin && (
              <button
                type="button"
                onClick={() => {
                  setIntroMode('summary');
                  setIntroRunKey((k) => k + 1);
                  setShowIntro(true);
                }}
                title="Watch Personalized Expense Summary"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-[#E5F8F3]/80 dark:bg-[#00B386]/15 border border-[#00B386]/30 text-[#009E76] dark:text-[#00D09C] hover:border-[#00B386] text-xs font-bold transition"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span className="hidden 2xl:inline">Summary</span>
              </button>
            )}

            <NotificationBell
              notificationsData={notificationsData}
              toastNotification={toastNotification}
              onDismissToast={() => setToastNotification(null)}
              onMarkRead={async (id) => {
                try {
                  const res = await api.markNotificationRead(id);
                  setNotificationsData((prev) => ({
                    unread_count: res.unread_count,
                    items: (prev.items || []).map((it) =>
                      it.id === id ? { ...it, is_read: true } : it
                    ),
                  }));
                } catch {
                  // ignore
                }
              }}
              onMarkAllRead={async () => {
                try {
                  await api.markAllNotificationsRead();
                  setNotificationsData((prev) => ({
                    unread_count: 0,
                    items: (prev.items || []).map((it) => ({ ...it, is_read: true })),
                  }));
                } catch {
                  // ignore
                }
              }}
              onClearAll={async () => {
                try {
                  await api.clearNotifications();
                  setNotificationsData({ unread_count: 0, items: [] });
                } catch {
                  // ignore
                }
              }}
              onNavigateTab={(tabId) => navigateTab(tabId)}
            />

            {!isAdmin && (
              <button
                type="button"
                onClick={() => setActiveTab('help')}
                title="Help & FAQ"
                className={`p-2 rounded-full border transition ${
                  activeTab === 'help'
                    ? 'bg-[#E5F8F3] dark:bg-[#00B386]/15 border-[#00B386] text-[#009E76] dark:text-[#00D09C]'
                    : 'bg-[#F8FAFC] dark:bg-[#0B0F17] border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 hover:border-[#00B386]'
                }`}
              >
                <HelpCircle className="w-4 h-4" />
              </button>
            )}

            <button
              type="button"
              data-no-click-sound="true"
              onClick={() => {
                const next = !soundOn;
                setSoundEnabled(next);
                setSoundOn(next);
                if (next) playSuccessChime();
              }}
              title={soundOn ? 'Click sounds ON (Mute)' : 'Click sounds OFF (Unmute)'}
              className="p-2 rounded-full bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 hover:border-[#00B386] transition"
            >
              {soundOn ? (
                <Volume2 className="w-4 h-4 text-[#00B386]" />
              ) : (
                <VolumeX className="w-4 h-4 text-slate-400" />
              )}
            </button>

            <button
              type="button"
              onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
              title={theme === 'light' ? 'Switch to Dark Mode' : 'Switch to Light Mode'}
              className="p-2 rounded-full bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 hover:border-[#00B386] transition"
            >
              {theme === 'dark' ? (
                <Sun className="w-4 h-4 text-amber-400" />
              ) : (
                <Moon className="w-4 h-4 text-[#5367FF]" />
              )}
            </button>

            <div className="relative" ref={profileMenuRef}>
              <button
                type="button"
                onClick={() => setShowProfileMenu((v) => !v)}
                title={`${user.full_name} (${user.role}) — Account Options`}
                className="flex items-center gap-1.5 pl-1 pr-2 py-1 rounded-full bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] hover:border-[#00B386] text-xs transition cursor-pointer"
              >
                <span
                  className={`w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-extrabold text-white shrink-0 ${
                    user.role === 'super_admin'
                      ? 'bg-gradient-to-tr from-amber-500 to-[#5367FF]'
                      : user.role === 'admin'
                        ? 'bg-[#5367FF]'
                        : 'bg-gradient-to-tr from-[#00B386] to-[#5367FF]'
                  }`}
                >
                  {userInitials}
                </span>
                <span className="font-semibold text-[#111827] dark:text-white hidden 2xl:inline max-w-[70px] truncate">
                  {displayFirstName}
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 text-slate-400 transition-transform ${
                    showProfileMenu ? 'rotate-180' : ''
                  }`}
                />
              </button>

              {showProfileMenu && (
                <div className="absolute right-0 mt-2 w-64 fin-card p-2 shadow-2xl border border-[#E5E9F0] dark:border-[#1E293B] z-50 space-y-1">
                  <div className="px-3 py-2 border-b border-[#F1F5F9] dark:border-[#1E293B]">
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-xs font-extrabold text-[#111827] dark:text-white truncate">
                        {user.full_name}
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] uppercase font-bold shrink-0 ${
                          user.role === 'super_admin'
                            ? 'bg-amber-50 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'
                            : user.role === 'admin'
                              ? 'bg-[#EEF0FF] text-[#5367FF] dark:bg-[#5367FF]/20 dark:text-indigo-300'
                              : 'bg-[#E5F8F3] text-[#009E76] dark:bg-[#00B386]/20 dark:text-[#00D09C]'
                        }`}
                      >
                        {user.role === 'super_admin' ? 'Super Admin' : user.role}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate mt-0.5">
                      {user.email}
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => openProfileSection('profile')}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-[#F8FAFC] dark:hover:bg-[#1E293B]/60 transition"
                  >
                    <UserIcon className="w-4 h-4 text-[#00B386] shrink-0" />
                    <div>
                      <div>Profile Info</div>
                      <div className="text-[10px] font-normal text-slate-400">
                        {isAdmin ? 'Display name & role details' : 'Name, income & EMI settings'}
                      </div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => openProfileSection('security')}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-[#F8FAFC] dark:hover:bg-[#1E293B]/60 transition"
                  >
                    <KeyRound className="w-4 h-4 text-[#5367FF] shrink-0" />
                    <div>
                      <div>Password Reset &amp; Recovery</div>
                      <div className="text-[10px] font-normal text-slate-400">
                        Change password or generate key
                      </div>
                    </div>
                  </button>

                  {(!isAdmin || user.role === 'super_admin') && (
                    <button
                      type="button"
                      onClick={() => openProfileSection('backup')}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-[#F8FAFC] dark:hover:bg-[#1E293B]/60 transition"
                    >
                      <Database className="w-4 h-4 text-amber-500 shrink-0" />
                      <div>
                        <div>
                          {user.role === 'super_admin' ? 'Platform Backup' : 'Data Backup & Snapshots'}
                        </div>
                        <div className="text-[10px] font-normal text-slate-400">
                          {user.role === 'super_admin'
                            ? 'Download full platform snapshot'
                            : 'Export JSON/CSV or undo reset'}
                        </div>
                      </div>
                    </button>
                  )}

                  {!isAdmin && (
                    <button
                      type="button"
                      onClick={() => {
                        setShowProfileMenu(false);
                        setActiveTab('help');
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-[#F8FAFC] dark:hover:bg-[#1E293B]/60 transition"
                    >
                      <HelpCircle className="w-4 h-4 text-[#00B386] shrink-0" />
                      <div>
                        <div>Help &amp; FAQ</div>
                        <div className="text-[10px] font-normal text-slate-400">
                          Guides &amp; send inquiry to Admin
                        </div>
                      </div>
                    </button>
                  )}

                  <div className="border-t border-[#F1F5F9] dark:border-[#1E293B] pt-1 space-y-1">
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-[#F8FAFC] dark:hover:bg-[#1E293B]/60 transition"
                    >
                      <LogOut className="w-4 h-4 text-slate-500 shrink-0" />
                      <span>Logout (This Device)</span>
                    </button>

                    <button
                      type="button"
                      onClick={async () => {
                        setShowProfileMenu(false);
                        if (
                          window.confirm(
                            'Log out from ALL browsers and devices? Active sessions elsewhere will be signed out immediately.'
                          )
                        ) {
                          await handleLogoutAllDevices();
                        }
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left text-xs font-bold text-[#EB5B3C] hover:bg-rose-50 dark:hover:bg-rose-500/10 transition"
                    >
                      <ShieldAlert className="w-4 h-4 shrink-0" />
                      <span>Logout All Devices</span>
                    </button>
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={handleLogout}
              title="Sign Out"
              className="p-2 rounded-full bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-500 hover:text-[#EB5B3C] transition"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Smaller / Split-Screen & Mobile Slide-Bar Nav Strip */}
        <div className="xl:hidden border-t border-[#F1F5F9] dark:border-[#1E293B]/80 max-w-7xl mx-auto px-2 sm:px-4 py-1.5 flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => scrollSlideNav(-1)}
            aria-label="Scroll navigation left"
            className="p-1 rounded-full bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-500 hover:text-[#00B386] hover:border-[#00B386] shrink-0 transition"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
          </button>

          <div
            ref={slideNavRef}
            className="flex-1 min-w-0 flex items-center gap-1.5 overflow-x-auto fin-slidebar pb-1.5"
          >
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const active = currentTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={(e) => {
                    navigateTab(tab.id);
                    e.currentTarget.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
                  }}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap shrink-0 transition ${
                    active
                      ? 'bg-[#00B386] text-white shadow-sm'
                      : 'bg-[#F1F5F9] dark:bg-[#0B0F17] text-slate-600 dark:text-slate-300 hover:text-[#111827] dark:hover:text-white'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  <span>{tab.label}</span>
                  {typeof tab.count === 'number' && (
                    <span className="text-[10px] opacity-80 tabular-nums">({tab.count})</span>
                  )}
                  {tab.badge > 0 && (
                    <span
                      className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold tabular-nums ${
                        active
                          ? 'bg-white/20 text-white'
                          : 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'
                      }`}
                    >
                      {tab.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={() => scrollSlideNav(1)}
            aria-label="Scroll navigation right"
            className="p-1 rounded-full bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E5E9F0] dark:border-[#1E293B] text-slate-500 hover:text-[#00B386] hover:border-[#00B386] shrink-0 transition"
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 space-y-6">
        {loadingData && !dashboard && (
          <WaitingLounge
            title="Loading Your Financial Dashboard"
            subtitle="Syncing smart predictions, categories & portfolio metrics..."
          />
        )}

        {currentTab === 'overview' &&
          (isAdmin ? (
            <AdminDashboard
              user={user}
              theme={theme}
              onNavigate={navigateTab}
              onOpenPortalSection={(section) => {
                setAdminPortalSection({ section, key: Date.now() });
                setActiveTab('admin');
              }}
              onOpenProfile={(sec) => openProfileSection(sec)}
            />
          ) : (
            <HomeOverview
              user={user}
              dashboard={dashboard}
              transactionsData={transactionsData}
              goalsData={goalsData}
              currency={currency}
              theme={theme}
              onNavigate={navigateTab}
              onOpenProfile={(sec) => openProfileSection(sec)}
              onWatchSummary={() => {
                setIntroMode('summary');
                setIntroRunKey((k) => k + 1);
                setShowIntro(true);
              }}
              onUploadComplete={() => loadWorkspace()}
            />
          ))}

        {!isAdmin && currentTab === 'dashboard' && (
          <Dashboard
            user={user}
            dashboard={dashboard}
            transactionsData={transactionsData}
            goalsData={goalsData}
            currency={currency}
            theme={theme}
            loadingData={loadingData}
            onNavigate={navigateTab}
            onRefresh={() => loadWorkspace()}
            onUploadComplete={() => loadWorkspace()}
          />
        )}

        {!isAdmin && currentTab === 'transactions' && (
          <TransactionsPanel
            transactionsData={transactionsData}
            categories={categories}
            dashboard={dashboard}
            txParams={txParams}
            onParamsChange={handleTxParamsChange}
            onRefresh={() => loadWorkspace()}
            currency={currency}
            theme={theme}
          />
        )}

        {!isAdmin && currentTab === 'charts' && (
          <ExpenseCharts dashboard={dashboard} currency={currency} theme={theme} />
        )}

        {!isAdmin && currentTab === 'goals' && <GoalsPlanner currency={currency} />}

        {!isAdmin && currentTab === 'advisor' && (
          <div className="space-y-6">
            <AiFinanceScore
              scoreData={dashboard?.ai_finance_score}
              currency={currency}
              totalTransactions={dashboard?.counts?.total ?? 0}
            />
            <LoanAdvisor
              initialLoanData={dashboard?.loan_recommendation}
              currency={currency}
            />
          </div>
        )}

        {currentTab === 'admin' && isAdmin && (
          <AdminConsole
            user={user}
            currency={currency}
            focusSection={adminPortalSection}
            onGlobalChange={() => loadWorkspace()}
          />
        )}

        {currentTab === 'chat' && <AiChatbot currency={currency} />}

        {!isAdmin && currentTab === 'help' && <HelpFaqSection user={user} />}
      </main>

      {activeTab !== 'chat' && (
        <button
          type="button"
          onClick={() => setActiveTab('chat')}
          className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-gradient-to-r from-[#5367FF] to-[#00B386] text-white text-xs font-bold shadow-lg hover:scale-[1.02] transition"
        >
          <Bot className="w-4 h-4" />
          Ask AI
        </button>
      )}
      </div>

      <ProfileModal
        open={showProfile}
        initialSection={profileSection}
        user={user}
        onClose={() => setShowProfile(false)}
        onUserUpdated={async (updatedUser) => {
          setUser(updatedUser);
          localStorage.setItem('finco_cached_user', JSON.stringify(updatedUser));
          await loadWorkspace();
        }}
        onWorkspaceRestored={() => loadWorkspace()}
        onLogout={handleLogout}
        onLogoutAllDevices={handleLogoutAllDevices}
      />
    </>
  );
}

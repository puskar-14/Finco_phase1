import React, { useEffect, useMemo, useState } from 'react';
import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import {
  ArrowUpDown,
  BarChart3,
  Check,
  ChevronLeft,
  ChevronRight,
  Filter,
  HelpCircle,
  Layers,
  Loader2,
  PieChart as PieIcon,
  Search,
  Sparkles,
  Tag,
  Trash2,
} from 'lucide-react';
import { api } from '../api';
import { playCoinDrop } from '../utils/sound';
import { formatMoney, getInitials } from '../utils/format';

export default function TransactionsPanel({
  transactionsData,
  categories,
  dashboard,
  txParams,
  onParamsChange,
  onRefresh,
  currency = '$',
  theme = 'light',
}) {
  const [searchInput, setSearchInput] = useState(txParams?.search || '');
  const [draftCats, setDraftCats] = useState({});
  const [customCats, setCustomCats] = useState({});
  const [draftNotes, setDraftNotes] = useState({});
  const [savingId, setSavingId] = useState(null);
  const [savingScope, setSavingScope] = useState(null);
  const [bulkSaving, setBulkSaving] = useState(false);
  const [ruleBanner, setRuleBanner] = useState('');
  const [promptError, setPromptError] = useState('');
  const [classifyPrompt, setClassifyPrompt] = useState(null);
  const [catChartMode, setCatChartMode] = useState('bar'); // 'bar' | 'donut'
  const [catMetric, setCatMetric] = useState('count'); // 'count' | 'amount'
  const [uncatChartMode, setUncatChartMode] = useState('donut'); // 'donut' | 'bar'

  const activeGroup = txParams?.group_status || 'all';
  const sortOrder = txParams?.sort_order || 'asc';
  const categoryFilter = txParams?.category || 'all';
  const page = transactionsData?.pagination?.page || txParams?.page || 1;
  const totalPages = transactionsData?.pagination?.total_pages || 1;
  const totalMatching = transactionsData?.pagination?.total_matching ?? (transactionsData?.items?.length || 0);
  const pageSize = txParams?.page_size || 50;

  // Debounce server-side search so typing doesn't spam queries on 50K rows
  useEffect(() => {
    const timer = setTimeout(() => {
      if (searchInput !== (txParams?.search || '')) {
        onParamsChange({ search: searchInput, page: 1 });
      }
    }, 250);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchInput]);

  const categoryNames = useMemo(() => categories.map((c) => c.name), [categories]);
  const categoryColors = useMemo(
    () => Object.fromEntries(categories.map((c) => [c.name, c.color])),
    [categories]
  );

  const displayedList = transactionsData?.items || [];
  const uncategorisedOnPage = useMemo(
    () => displayedList.filter((tx) => tx.group_status === 'uncategorised'),
    [displayedList]
  );

  const categorisedParams = dashboard?.categorised_parameters || [];
  const uncatProgress = dashboard?.uncategorised_progress || {
    pending_count: transactionsData?.counts?.uncategorised ?? 0,
    pending_amount: 0,
    pending_pct: (transactionsData?.counts?.uncategorised ?? 0) > 0 ? 100 : 0,
    classified_count: 0,
    classified_amount: 0,
    classified_pct: 0,
    total_review_pool: transactionsData?.counts?.uncategorised ?? 0,
    completion_pct: 0,
    series: [
      {
        status: 'Pending',
        count: transactionsData?.counts?.uncategorised ?? 0,
        amount: 0,
        pct: (transactionsData?.counts?.uncategorised ?? 0) > 0 ? 100 : 0,
        color: '#F59E0B',
      },
      { status: 'Classified', count: 0, amount: 0, pct: 0, color: '#00B386' },
    ],
  };
  const catDataKey = catMetric === 'amount' ? 'amount_pct' : 'count_pct';

  const isDark = theme === 'dark';
  const gridStroke = isDark ? '#1E293B' : '#F1F5F9';
  const axisStroke = isDark ? '#94A3B8' : '#64748B';
  const tooltipStyle = {
    backgroundColor: isDark ? '#121823' : '#FFFFFF',
    border: `1px solid ${isDark ? '#1E293B' : '#E5E9F0'}`,
    borderRadius: '12px',
    color: isDark ? '#F1F5F9' : '#111827',
    fontSize: '12px',
    boxShadow: '0 10px 25px -5px rgba(16,24,40,0.1)',
  };

  async function openClassifyPrompt(tx, targetCategory, notes = '', isFirstTime = true) {
    if (!targetCategory) return;
    setSavingId(tx.id);
    setPromptError('');
    setSavingScope(null);
    let matchInfo = { matching_count: 0, vendor_pattern: '', has_existing_rule: false };
    try {
      matchInfo = await api.getMatchingTransactionCount(tx.id);
    } catch {
      // fallback cleanly if match preview fails
    } finally {
      setSavingId(null);
    }
    setClassifyPrompt({
      tx,
      targetCategory,
      notes,
      isFirstTime,
      matchingCount: Number(matchInfo?.matching_count || 0),
      vendorPattern: matchInfo?.vendor_pattern || tx.merchant || tx.description,
      hasExistingRule: Boolean(matchInfo?.has_existing_rule),
    });
  }

  async function confirmClassify(applyToAll) {
    if (!classifyPrompt) return;
    const { tx, targetCategory, notes } = classifyPrompt;
    setPromptError('');
    setSavingId(tx.id);
    setSavingScope(applyToAll ? 'all' : 'one');
    try {
      const res = await api.classifyTransaction(tx.id, targetCategory, notes, applyToAll);
      setClassifyPrompt(null);
      setSavingId(null);
      setSavingScope(null);
      playCoinDrop();
      if (applyToAll) {
        if (res?.propagated_count > 0) {
          setRuleBanner(
            `Saved "${targetCategory}" and applied it to ${res.propagated_count} other matching "${res.vendor_pattern || tx.description}" transaction(s) — saved for future uploads too.`
          );
        } else if (res?.vendor_pattern) {
          setRuleBanner(
            `Saved "${targetCategory}" as the default rule for "${res.vendor_pattern}" (applied to future uploads too).`
          );
        }
      } else {
        setRuleBanner(
          `Updated only "${tx.description}" to "${targetCategory}". Other matching transactions and vendor rules were left unchanged.`
        );
      }
      await onRefresh();
    } catch (err) {
      setPromptError(err?.message || 'Could not update category. Please try again.');
    } finally {
      setSavingId(null);
      setSavingScope(null);
    }
  }

  async function handleClassify(tx) {
    const selected = draftCats[tx.id] || tx.predicted_category || categoryNames[0] || 'Food';
    const finalCat =
      selected === '__custom__' ? (customCats[tx.id] || '').trim() : selected;
    if (!finalCat) return;
    await openClassifyPrompt(tx, finalCat, draftNotes[tx.id] || '', true);
  }

  async function handleBulkClassifyPage() {
    const items = uncategorisedOnPage
      .map((tx) => {
        const selected = draftCats[tx.id] || tx.predicted_category;
        const finalCat =
          selected === '__custom__' ? (customCats[tx.id] || '').trim() : selected;
        return finalCat ? { id: tx.id, category: finalCat, user_notes: draftNotes[tx.id] || '' } : null;
      })
      .filter(Boolean);
    if (items.length === 0) return;
    setBulkSaving(true);
    try {
      const res = await api.bulkClassify(items);
      setRuleBanner(
        `Classified ${res.updated_count} transaction(s)${
          res.propagated_count > 0
            ? ` and auto-propagated to ${res.propagated_count} additional matching row(s)`
            : ''
        }.`
      );
      await onRefresh();
    } finally {
      setBulkSaving(false);
    }
  }

  async function handleDelete(txId) {
    await api.deleteTransaction(txId);
    await onRefresh();
  }

  return (
    <div className="space-y-5">
      {/* Segmented Group Selector Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <button
          type="button"
          onClick={() => onParamsChange({ group_status: 'all', page: 1 })}
          className={`fin-card p-4 text-left transition ${
            activeGroup === 'all'
              ? 'ring-2 ring-[#5367FF] border-[#5367FF]'
              : 'hover:border-slate-300 dark:hover:border-slate-700'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>All Transactions</span>
            <Layers className="w-4 h-4 text-[#5367FF]" />
          </div>
          <div className="text-2xl font-extrabold text-[#111827] dark:text-white tabular-nums mt-1">
            {(transactionsData?.counts?.total ?? 0).toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
            Sorted chronologically by date
          </div>
        </button>

        <button
          type="button"
          onClick={() => onParamsChange({ group_status: 'categorised', page: 1 })}
          className={`fin-card p-4 text-left transition ${
            activeGroup === 'categorised'
              ? 'ring-2 ring-[#00B386] border-[#00B386]'
              : 'hover:border-slate-300 dark:hover:border-slate-700'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-semibold text-[#009E76] dark:text-[#00D09C]">
            <span>Group 1 • Categorised Data</span>
            <Tag className="w-4 h-4 text-[#00B386]" />
          </div>
          <div className="text-2xl font-extrabold text-[#00B386] tabular-nums mt-1">
            {(transactionsData?.counts?.categorised ?? 0).toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
            Food, Travel, Hotel, Fast Food, Bills, People, Rent
          </div>
        </button>

        <button
          type="button"
          onClick={() => onParamsChange({ group_status: 'uncategorised', page: 1 })}
          className={`fin-card p-4 text-left transition ${
            activeGroup === 'uncategorised'
              ? 'ring-2 ring-amber-500 border-amber-500'
              : 'hover:border-slate-300 dark:hover:border-slate-700'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-semibold text-amber-600 dark:text-amber-400">
            <span>Group 2 • Uncategorised Parameter</span>
            <HelpCircle className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-2xl font-extrabold text-amber-500 tabular-nums mt-1">
            {(transactionsData?.counts?.uncategorised ?? 0).toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
            User-classifiable items that also improve future auto-classification
          </div>
        </button>
      </div>

      {/* Group 1 (100% Share by Parameter) & Group 2 (Pending vs Classified) Graphs */}
      {(transactionsData?.counts?.total ?? 0) > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Graph 1: Group 1 — Categorised Data by Parameter (Total = 100%) */}
          <div className="fin-card p-5 lg:col-span-7 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
                  <Tag className="w-4 h-4 text-[#00B386]" />
                  Group 1 • Categorised Data by Parameter
                  <span className="px-2 py-0.5 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76] dark:text-[#00D09C] text-[10px] font-bold tabular-nums">
                    Total: 100%
                  </span>
                </h3>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Share out of 100 across Bills, Food, Rent, Travel, Hotel, Fast Food, People &amp; more
                </p>
              </div>

              <div className="flex items-center gap-1.5">
                <div className="inline-flex p-0.5 rounded-lg bg-[#F1F5F9] dark:bg-[#0B0F17] text-[11px] font-semibold">
                  <button
                    type="button"
                    onClick={() => setCatMetric('count')}
                    className={`px-2 py-1 rounded-md transition ${
                      catMetric === 'count'
                        ? 'bg-white dark:bg-[#1E293B] text-[#111827] dark:text-white shadow-sm'
                        : 'text-slate-500 dark:text-slate-400'
                    }`}
                  >
                    Count %
                  </button>
                  <button
                    type="button"
                    onClick={() => setCatMetric('amount')}
                    className={`px-2 py-1 rounded-md transition ${
                      catMetric === 'amount'
                        ? 'bg-white dark:bg-[#1E293B] text-[#111827] dark:text-white shadow-sm'
                        : 'text-slate-500 dark:text-slate-400'
                    }`}
                  >
                    Amount %
                  </button>
                </div>

                <div className="inline-flex p-0.5 rounded-lg bg-[#F1F5F9] dark:bg-[#0B0F17]">
                  <button
                    type="button"
                    onClick={() => setCatChartMode('bar')}
                    title="Bar Chart"
                    className={`p-1.5 rounded-md transition ${
                      catChartMode === 'bar'
                        ? 'bg-white dark:bg-[#1E293B] text-[#00B386] shadow-sm'
                        : 'text-slate-500'
                    }`}
                  >
                    <BarChart3 className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setCatChartMode('donut')}
                    title="Donut Chart"
                    className={`p-1.5 rounded-md transition ${
                      catChartMode === 'donut'
                        ? 'bg-white dark:bg-[#1E293B] text-[#00B386] shadow-sm'
                        : 'text-slate-500'
                    }`}
                  >
                    <PieIcon className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>

            <div className="h-[200px] w-full fin-subcard p-2">
              {categorisedParams.length === 0 ? (
                <div className="h-full flex items-center justify-center text-xs text-slate-400">
                  No categorised items yet
                </div>
              ) : catChartMode === 'bar' ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={categorisedParams}
                    margin={{ top: 8, right: 12, left: -12, bottom: 8 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
                    <XAxis dataKey="category" stroke={axisStroke} tick={{ fontSize: 10 }} />
                    <YAxis
                      stroke={axisStroke}
                      tick={{ fontSize: 10 }}
                      domain={[0, 100]}
                      tickFormatter={(v) => `${v}%`}
                    />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(val, _name, props) => {
                        const row = props?.payload || {};
                        return [
                          `${Number(val).toFixed(1)}% (${(row.count || 0).toLocaleString()} tx • ${formatMoney(
                            row.amount || 0,
                            currency
                          )})`,
                          row.category || 'Category',
                        ];
                      }}
                    />
                    <Bar
                      dataKey={catDataKey}
                      radius={[6, 6, 0, 0]}
                      className="cursor-pointer"
                      onClick={(entry) => {
                        if (entry?.category) {
                          onParamsChange({
                            group_status: 'categorised',
                            category: entry.category,
                            page: 1,
                          });
                        }
                      }}
                    >
                      {categorisedParams.map((entry, idx) => (
                        <Cell key={idx} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={categorisedParams}
                      dataKey={catDataKey}
                      nameKey="category"
                      cx="50%"
                      cy="50%"
                      innerRadius={46}
                      outerRadius={76}
                      paddingAngle={2}
                      label={({ category, value }) =>
                        value >= 4 ? `${category} ${Number(value).toFixed(1)}%` : ''
                      }
                      onClick={(entry) => {
                        if (entry?.category) {
                          onParamsChange({
                            group_status: 'categorised',
                            category: entry.category,
                            page: 1,
                          });
                        }
                      }}
                    >
                      {categorisedParams.map((entry, idx) => (
                        <Cell key={idx} fill={entry.color} className="cursor-pointer" />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(val, _name, props) => {
                        const row = props?.payload || {};
                        return [
                          `${Number(val).toFixed(1)}% (${(row.count || 0).toLocaleString()} tx • ${formatMoney(
                            row.amount || 0,
                            currency
                          )})`,
                          row.category || 'Category',
                        ];
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </div>

            {/* Category Percentage Share Strip (sums to 100%) */}
            {categorisedParams.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {categorisedParams.map((c) => {
                  const pctVal = catMetric === 'amount' ? c.amount_pct : c.count_pct;
                  return (
                    <button
                      key={c.category}
                      type="button"
                      onClick={() =>
                        onParamsChange({
                          group_status: 'categorised',
                          category: c.category,
                          page: 1,
                        })
                      }
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full fin-subcard hover:border-[#00B386] text-[11px] font-semibold transition"
                    >
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ backgroundColor: c.color }}
                      />
                      <span className="text-[#111827] dark:text-slate-200">{c.category}</span>
                      <span className="text-slate-500 dark:text-slate-400 tabular-nums">
                        {Number(pctVal || 0).toFixed(1)}%
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Graph 2: Group 2 — Uncategorised Data (Pending vs Classified) */}
          <div className="fin-card p-5 lg:col-span-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-[#111827] dark:text-white flex items-center gap-2">
                  <HelpCircle className="w-4 h-4 text-amber-500" />
                  Group 2 • Uncategorised Data
                  <span className="px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300 text-[10px] font-bold">
                    Pending vs Classified
                  </span>
                </h3>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Uncategorised items pending review vs classified by user / rule
                </p>
              </div>

              <div className="inline-flex p-0.5 rounded-lg bg-[#F1F5F9] dark:bg-[#0B0F17]">
                <button
                  type="button"
                  onClick={() => setUncatChartMode('donut')}
                  title="Donut Chart"
                  className={`p-1.5 rounded-md transition ${
                    uncatChartMode === 'donut'
                      ? 'bg-white dark:bg-[#1E293B] text-[#00B386] shadow-sm'
                      : 'text-slate-500'
                  }`}
                >
                  <PieIcon className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setUncatChartMode('bar')}
                  title="Bar Chart"
                  className={`p-1.5 rounded-md transition ${
                    uncatChartMode === 'bar'
                      ? 'bg-white dark:bg-[#1E293B] text-[#00B386] shadow-sm'
                      : 'text-slate-500'
                  }`}
                >
                  <BarChart3 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="h-[155px] w-full fin-subcard p-2">
              <ResponsiveContainer width="100%" height="100%">
                {uncatChartMode === 'donut' ? (
                  <PieChart>
                    <Pie
                      data={uncatProgress.series}
                      dataKey="count"
                      nameKey="status"
                      cx="50%"
                      cy="50%"
                      innerRadius={40}
                      outerRadius={62}
                      paddingAngle={3}
                    >
                      {uncatProgress.series.map((entry, idx) => (
                        <Cell key={idx} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(val, name, props) => [
                        `${Number(val).toLocaleString()} tx (${props?.payload?.pct ?? 0}% • ${formatMoney(
                          props?.payload?.amount || 0,
                          currency
                        )})`,
                        name,
                      ]}
                    />
                  </PieChart>
                ) : (
                  <BarChart
                    data={uncatProgress.series}
                    layout="vertical"
                    margin={{ top: 8, right: 20, left: 10, bottom: 8 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} horizontal={false} />
                    <XAxis type="number" stroke={axisStroke} tick={{ fontSize: 10 }} domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
                    <YAxis type="category" dataKey="status" stroke={axisStroke} tick={{ fontSize: 11 }} width={72} />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(val, _name, props) => [
                        `${val}% (${Number(props?.payload?.count || 0).toLocaleString()} tx)`,
                        props?.payload?.status || 'Status',
                      ]}
                    />
                    <Bar dataKey="pct" radius={[0, 6, 6, 0]}>
                      {uncatProgress.series.map((entry, idx) => (
                        <Cell key={idx} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                )}
              </ResponsiveContainer>
            </div>

            {/* Pending vs Classified Summary Pills + 100% Progress Bar */}
            <div className="space-y-2">
              <div className="flex items-center justify-between text-[11px] font-semibold">
                <span className="text-slate-500 dark:text-slate-400">
                  Classified Share (Total: 100%)
                </span>
                <span className="text-[#00B386] tabular-nums">
                  {uncatProgress.classified_pct ?? uncatProgress.completion_pct}% Classified
                </span>
              </div>
              <div className="h-2 rounded-full bg-amber-400/30 dark:bg-amber-500/20 overflow-hidden">
                <div
                  className="h-full rounded-full bg-[#00B386] transition-all duration-500"
                  style={{ width: `${uncatProgress.classified_pct ?? uncatProgress.completion_pct}%` }}
                />
              </div>

              <div className="grid grid-cols-2 gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => onParamsChange({ group_status: 'uncategorised', category: 'all', page: 1 })}
                  className="fin-subcard px-3 py-2 text-left hover:border-amber-400 transition"
                >
                  <div className="flex items-center justify-between text-[11px] font-semibold text-amber-600 dark:text-amber-400">
                    <span className="flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-amber-500" />
                      Pending
                    </span>
                    <span className="tabular-nums">{uncatProgress.pending_pct ?? 0}%</span>
                  </div>
                  <div className="text-sm font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
                    {uncatProgress.pending_count.toLocaleString()}
                  </div>
                  <div className="text-[10px] text-slate-500 tabular-nums">
                    {formatMoney(uncatProgress.pending_amount, currency)}
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => onParamsChange({ group_status: 'categorised', category: 'all', page: 1 })}
                  className="fin-subcard px-3 py-2 text-left hover:border-[#00B386] transition"
                >
                  <div className="flex items-center justify-between text-[11px] font-semibold text-[#009E76] dark:text-[#00D09C]">
                    <span className="flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#00B386]" />
                      Classified
                    </span>
                    <span className="tabular-nums">
                      {uncatProgress.classified_pct ?? uncatProgress.completion_pct}%
                    </span>
                  </div>
                  <div className="text-sm font-extrabold text-[#111827] dark:text-white tabular-nums mt-0.5">
                    {(uncatProgress.classified_count ?? uncatProgress.completed_count).toLocaleString()}
                  </div>
                  <div className="text-[10px] text-slate-500 tabular-nums">
                    {formatMoney(
                      uncatProgress.classified_amount ?? uncatProgress.completed_amount,
                      currency
                    )}
                  </div>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Filters & Sort Toolbar */}
      <div className="fin-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 flex-1 min-w-[260px]">
          <div className="relative flex-1 min-w-[200px] max-w-sm">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search merchant or description..."
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs text-[#111827] dark:text-white focus:outline-none focus:border-[#00B386]"
            />
          </div>

          <div className="flex items-center gap-1.5">
            <Filter className="w-3.5 h-3.5 text-slate-400" />
            <select
              value={categoryFilter}
              onChange={(e) => onParamsChange({ category: e.target.value, page: 1 })}
              className="px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs font-medium text-[#111827] dark:text-slate-200"
            >
              <option value="all">All Categories</option>
              {categoryNames.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={pageSize}
            onChange={(e) => onParamsChange({ page_size: Number(e.target.value), page: 1 })}
            className="px-2.5 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs font-semibold text-slate-600 dark:text-slate-300"
          >
            <option value={50}>50 / page</option>
            <option value={100}>100 / page</option>
            <option value={250}>250 / page</option>
          </select>

          <button
            type="button"
            onClick={() =>
              onParamsChange({ sort_order: sortOrder === 'asc' ? 'desc' : 'asc', page: 1 })
            }
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] hover:border-[#00B386] text-[#111827] dark:text-slate-200 text-xs font-semibold transition"
          >
            <ArrowUpDown className="w-3.5 h-3.5 text-[#00B386]" />
            Date &amp; Time: {sortOrder === 'asc' ? 'Oldest → Newest' : 'Newest → Oldest'}
          </button>

          {activeGroup === 'uncategorised' && uncategorisedOnPage.length > 0 && (
            <button
              type="button"
              onClick={handleBulkClassifyPage}
              disabled={bulkSaving}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white text-xs font-bold transition disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              {bulkSaving ? 'Saving...' : `Classify Page (${uncategorisedOnPage.length})`}
            </button>
          )}
        </div>
      </div>

      {(bulkSaving || savingId !== null) && (
        <div className="p-3.5 rounded-xl bg-[#EEF0FF] dark:bg-[#5367FF]/15 border border-[#5367FF]/30 text-xs text-[#312E81] dark:text-indigo-200 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 font-semibold">
            <Loader2 className="w-4 h-4 text-[#5367FF] animate-spin shrink-0" />
            <span>
              {bulkSaving
                ? 'Categorizing page rows, propagating Vendor Rules across your ledger, and updating AI Score...'
                : 'Applying category, learning Vendor Rule for matching transactions, and syncing analytics...'}
            </span>
          </div>
          <div className="w-28 h-1.5 rounded-full bg-white/70 dark:bg-slate-800 overflow-hidden">
            <div className="h-full w-2/3 rounded-full bg-gradient-to-r from-[#5367FF] to-[#00B386] animate-pulse" />
          </div>
        </div>
      )}

      {ruleBanner && (
        <div className="p-3.5 rounded-xl bg-[#E5F8F3] dark:bg-[#00B386]/15 border border-[#00B386]/30 text-xs text-[#065F46] dark:text-[#A7F3D0] flex items-center justify-between gap-3 font-medium">
          <span>{ruleBanner}</span>
          <button
            type="button"
            onClick={() => setRuleBanner('')}
            className="text-[11px] font-bold underline shrink-0"
          >
            Dismiss
          </button>
        </div>
      )}

      {activeGroup === 'uncategorised' && (
        <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 text-xs text-amber-800 dark:text-amber-200">
          <strong>Uncategorised Parameter Review:</strong> Assign a category (or create a custom
          one) below to move items into <strong>Categorised Data</strong>, refresh graphs &amp; AI
          Score, and improve automatic categorization.
        </div>
      )}

      {/* Bank Statement / Order-Book Style Table */}
      <div className="fin-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0E141F] text-[11px] uppercase tracking-wider text-slate-500 dark:text-slate-400 font-semibold">
                <th className="py-3 px-4">Date &amp; Time</th>
                <th className="py-3 px-4">Transaction / Merchant</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Category / Assign</th>
                <th className="py-3 px-4">Confidence</th>
                <th className="py-3 px-4 text-right">Amount</th>
                <th className="py-3 px-4 text-right"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9] dark:divide-[#1E293B] text-xs">
              {displayedList.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    No transactions found. Upload a statement on Home to get started.
                  </td>
                </tr>
              ) : (
                displayedList.map((tx) => {
                  const isUncat = tx.group_status === 'uncategorised';
                  const selectedCat =
                    draftCats[tx.id] ??
                    (tx.category || tx.predicted_category || categoryNames[0] || 'Food');
                  const catColor = categoryColors[tx.category] || '#5367FF';

                  return (
                    <tr
                      key={tx.id}
                      className={`hover:bg-[#F8FAFC] dark:hover:bg-[#1A2232]/50 transition ${
                        isUncat ? 'bg-amber-50/40 dark:bg-amber-500/[0.03]' : ''
                      }`}
                    >
                      <td className="py-3.5 px-4 font-mono whitespace-nowrap tabular-nums">
                        <div className="text-[#111827] dark:text-slate-200 font-semibold">
                          {tx.tx_date}
                        </div>
                        {tx.tx_time && (
                          <div className="text-[11px] text-slate-400 dark:text-slate-500">
                            {tx.tx_time}
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-3">
                          <div
                            className="w-8 h-8 rounded-full flex items-center justify-center text-[11px] font-bold shrink-0"
                            style={{
                              backgroundColor: isUncat ? '#FEF3C7' : `${catColor}18`,
                              color: isUncat ? '#B45309' : catColor,
                            }}
                          >
                            {getInitials(tx.merchant || tx.description)}
                          </div>
                          <div>
                            <div className="font-semibold text-[#111827] dark:text-white">
                              {tx.description}
                            </div>
                            <div className="text-[11px] text-slate-500 dark:text-slate-400 flex items-center gap-2">
                              {tx.merchant && <span>{tx.merchant}</span>}
                              {tx.user_notes && (
                                <span className="text-[#5367FF] font-medium">
                                  • {tx.user_notes}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        {isUncat ? (
                          <span className="px-2.5 py-1 rounded-full bg-amber-100 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300 font-semibold text-[11px]">
                            Uncategorised
                          </span>
                        ) : (
                          <span className="px-2.5 py-1 rounded-full bg-[#E5F8F3] dark:bg-[#00B386]/15 text-[#009E76] dark:text-[#00D09C] font-semibold text-[11px]">
                            Categorised
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        {isUncat ? (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <select
                              value={selectedCat}
                              onChange={(e) =>
                                setDraftCats((prev) => ({ ...prev, [tx.id]: e.target.value }))
                              }
                              className="px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#0B0F17] border border-amber-300 dark:border-amber-500/40 text-xs text-[#111827] dark:text-white font-medium"
                            >
                              {categoryNames.map((c) => (
                                <option key={c} value={c}>
                                  {c}
                                </option>
                              ))}
                              <option value="__custom__">+ Custom...</option>
                            </select>
                            {selectedCat === '__custom__' && (
                              <input
                                type="text"
                                placeholder="Category name"
                                value={customCats[tx.id] || ''}
                                onChange={(e) =>
                                  setCustomCats((prev) => ({
                                    ...prev,
                                    [tx.id]: e.target.value,
                                  }))
                                }
                                className="w-28 px-2 py-1.5 rounded-lg bg-white dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
                              />
                            )}
                            <input
                              type="text"
                              placeholder="Note"
                              value={draftNotes[tx.id] || ''}
                              onChange={(e) =>
                                setDraftNotes((prev) => ({ ...prev, [tx.id]: e.target.value }))
                              }
                              className="w-24 px-2 py-1.5 rounded-lg bg-white dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
                            />
                            <button
                              type="button"
                              onClick={() => handleClassify(tx)}
                              disabled={savingId === tx.id}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#00B386] hover:bg-[#009E76] text-white font-bold transition"
                            >
                              <Check className="w-3.5 h-3.5" />
                              Save
                            </button>
                          </div>
                        ) : (
                          <div className="flex items-center gap-2">
                            <span
                              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold text-xs"
                              style={{
                                backgroundColor: `${catColor}15`,
                                color: catColor,
                              }}
                            >
                              <span
                                className="w-1.5 h-1.5 rounded-full"
                                style={{ backgroundColor: catColor }}
                              />
                              {tx.category}
                            </span>
                            <select
                              title="Reclassify transaction"
                              value={tx.category || ''}
                              disabled={savingId === tx.id}
                              onChange={(e) => {
                                const nextCat = e.target.value;
                                if (!nextCat || nextCat === tx.category) return;
                                openClassifyPrompt(tx, nextCat, tx.user_notes || '', false);
                              }}
                              className="px-1.5 py-1 rounded-lg bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-[11px] text-slate-500 dark:text-slate-400"
                            >
                              {categoryNames.map((c) => (
                                <option key={c} value={c}>
                                  → {c}
                                </option>
                              ))}
                            </select>
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <div className="w-14 h-1.5 rounded-full bg-[#E2E8F0] dark:bg-slate-800 overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                tx.confidence >= 0.7
                                  ? 'bg-[#00B386]'
                                  : tx.confidence >= 0.42
                                  ? 'bg-[#5367FF]'
                                  : 'bg-amber-500'
                              }`}
                              style={{ width: `${Math.round(tx.confidence * 100)}%` }}
                            />
                          </div>
                          <span className="text-slate-600 dark:text-slate-300 font-semibold tabular-nums">
                            {Math.round(tx.confidence * 100)}%
                          </span>
                          {tx.classification_source === 'user_rule' && (
                            <span className="text-[10px] text-[#00B386] font-semibold">
                              (auto-rule)
                            </span>
                          )}
                          {tx.classification_source === 'user_classified' && (
                            <span className="text-[10px] text-[#5367FF] font-semibold">
                              (user)
                            </span>
                          )}
                        </div>
                      </td>
                      <td
                        className={`py-3.5 px-4 text-right font-bold whitespace-nowrap tabular-nums ${
                          tx.tx_type === 'credit'
                            ? 'text-[#00B386]'
                            : 'text-[#111827] dark:text-white'
                        }`}
                      >
                        {tx.tx_type === 'credit' ? '+' : '-'}
                        {formatMoney(tx.amount, currency, true)}
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <button
                          type="button"
                          onClick={() => handleDelete(tx.id)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-[#EB5B3C] hover:bg-rose-50 dark:hover:bg-rose-500/10 transition"
                          title="Delete transaction"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <div className="px-4 py-3 border-t border-[#E5E9F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#0E141F] flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="text-slate-500 dark:text-slate-400 tabular-nums">
            Showing page <strong className="text-[#111827] dark:text-white">{page}</strong> of{' '}
            <strong className="text-[#111827] dark:text-white">{totalPages}</strong> (
            {totalMatching.toLocaleString()} matching row{totalMatching === 1 ? '' : 's'})
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => onParamsChange({ page: page - 1 })}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-[#111827] dark:text-slate-200 font-semibold disabled:opacity-40 transition"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              Prev
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => onParamsChange({ page: page + 1 })}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-white dark:bg-[#121823] border border-[#E2E8F0] dark:border-[#1E293B] text-[#111827] dark:text-slate-200 font-semibold disabled:opacity-40 transition"
            >
              Next
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Classification Scope Confirmation Modal (Just This One vs Apply to All) */}
      {classifyPrompt && (
        <div
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setClassifyPrompt(null)}
        >
          <div
            className="w-full max-w-md fin-card p-5 space-y-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-wider text-[#5367FF]">
                {classifyPrompt.isFirstTime ? 'First-Time Categorisation' : 'Update Category'}
              </div>
              <h3 className="text-base font-extrabold text-[#111827] dark:text-white">
                {classifyPrompt.isFirstTime
                  ? `Apply "${classifyPrompt.targetCategory}" to all matching payments?`
                  : `Change "${classifyPrompt.tx.description}" to "${classifyPrompt.targetCategory}"`}
              </h3>
              <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed pt-1">
                {classifyPrompt.matchingCount > 0 ? (
                  <>
                    Found <strong>{classifyPrompt.matchingCount}</strong> other{' '}
                    <code className="px-1 py-0.5 rounded bg-[#F1F5F9] dark:bg-[#0B0F17] text-[#5367FF] font-semibold">
                      {classifyPrompt.vendorPattern}
                    </code>{' '}
                    transaction{classifyPrompt.matchingCount === 1 ? '' : 's'}. Do you want to apply{' '}
                    <strong>{classifyPrompt.targetCategory}</strong> to all of them (and future
                    uploads), or update <strong>just this one</strong>?
                  </>
                ) : (
                  <>
                    Save <strong>{classifyPrompt.targetCategory}</strong> as the default rule for
                    future{' '}
                    <code className="px-1 py-0.5 rounded bg-[#F1F5F9] dark:bg-[#0B0F17] text-[#5367FF] font-semibold">
                      {classifyPrompt.vendorPattern}
                    </code>{' '}
                    uploads, or apply it to <strong>just this one</strong> transaction?
                  </>
                )}
              </p>
            </div>

            {promptError && (
              <div className="p-2.5 rounded-xl bg-rose-50 dark:bg-rose-500/15 border border-rose-200 dark:border-rose-500/30 text-xs font-medium text-[#EB5B3C]">
                {promptError}
              </div>
            )}

            <div className="flex flex-col gap-2 pt-1 text-xs">
              <button
                type="button"
                disabled={savingId === classifyPrompt.tx.id}
                onClick={() => confirmClassify(true)}
                className="w-full py-2.5 px-4 rounded-xl bg-[#00B386] hover:bg-[#009E76] text-white font-bold transition disabled:opacity-60 inline-flex items-center justify-center gap-2"
              >
                {savingId === classifyPrompt.tx.id && savingScope === 'all' && (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                )}
                {savingId === classifyPrompt.tx.id && savingScope === 'all'
                  ? 'Applying to all & learning rule...'
                  : classifyPrompt.matchingCount > 0
                  ? `Apply to All (${classifyPrompt.matchingCount + 1}) & Future Uploads`
                  : 'Apply & Remember for Future Uploads'}
              </button>

              <button
                type="button"
                disabled={savingId === classifyPrompt.tx.id}
                onClick={() => confirmClassify(false)}
                className="w-full py-2.5 px-4 rounded-xl bg-[#EEF0FF] dark:bg-[#5367FF]/20 text-[#5367FF] dark:text-indigo-300 hover:bg-[#5367FF] hover:text-white font-bold transition disabled:opacity-60 inline-flex items-center justify-center gap-2"
              >
                {savingId === classifyPrompt.tx.id && savingScope === 'one' && (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                )}
                {savingId === classifyPrompt.tx.id && savingScope === 'one'
                  ? 'Updating transaction...'
                  : 'Just This One Transaction'}
              </button>

              <button
                type="button"
                disabled={savingId === classifyPrompt.tx.id}
                onClick={() => setClassifyPrompt(null)}
                className="w-full py-2 px-4 rounded-xl border border-[#E5E9F0] dark:border-[#1E293B] text-slate-600 dark:text-slate-300 font-semibold hover:bg-[#F8FAFC] dark:hover:bg-[#1E293B]/60 transition"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

import React, { useState } from 'react';
import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  LineChart,
  Line,
  AreaChart,
  Area,
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import {
  BarChart3,
  PieChart as PieIcon,
  TrendingUp,
  Activity,
  Radar as RadarIcon,
  GitCompare,
} from 'lucide-react';
import { formatMoney } from '../utils/format';

const CHART_TYPES = [
  { id: 'bar', label: 'Bar', icon: BarChart3 },
  { id: 'pie', label: 'Donut', icon: PieIcon },
  { id: 'line', label: 'Line Trend', icon: TrendingUp },
  { id: 'area', label: 'Stacked Area', icon: Activity },
  { id: 'radar', label: 'Radar', icon: RadarIcon },
  { id: 'compare', label: 'Classified vs Unclassified', icon: GitCompare },
];

const DATA_MODES = [
  { id: 'all', label: 'All Expenses (Categorised + Uncategorised)' },
  { id: 'categorised_only', label: 'Categorised Data Only' },
  { id: 'uncategorised_only', label: 'Uncategorised Data Only' },
  { id: 'monthly_cashflow', label: 'Monthly Income vs Expense vs Savings' },
];

export default function ExpenseCharts({ dashboard, currency = '$', theme = 'light' }) {
  const [chartType, setChartType] = useState('bar');
  const [dataMode, setDataMode] = useState('all');

  const categoryBreakdown = dashboard?.category_breakdown || [];
  const dailySeries = dashboard?.daily_series || [];
  const monthlySeries = dashboard?.monthly_series || [];
  const classifiedVsUnclassified = dashboard?.classified_vs_unclassified || [];

  const filteredCategories = categoryBreakdown.filter((item) => {
    if (dataMode === 'categorised_only') return item.group_status === 'categorised';
    if (dataMode === 'uncategorised_only') return item.group_status === 'uncategorised';
    return true;
  });

  const hasData = categoryBreakdown.length > 0 || dailySeries.length > 0;

  if (!hasData) {
    return (
      <div className="fin-card p-10 text-center text-slate-500 dark:text-slate-400 text-sm">
        Upload transactions to unlock interactive Groww-style expense charts and classified vs
        unclassified breakdowns.
      </div>
    );
  }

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

  return (
    <div className="fin-card p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-base font-bold text-[#111827] dark:text-white">
            Expense &amp; Classification Analytics
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Choose the chart format that gives you the clearest view across categorised and
            uncategorised spending.
          </p>
        </div>

        <select
          value={dataMode}
          onChange={(e) => setDataMode(e.target.value)}
          className="px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#0B0F17] border border-[#E2E8F0] dark:border-[#1E293B] text-xs font-semibold text-[#111827] dark:text-slate-200 focus:outline-none focus:border-[#00B386]"
        >
          {DATA_MODES.map((m) => (
            <option key={m.id} value={m.id}>
              {m.label}
            </option>
          ))}
        </select>
      </div>

      {/* Segmented Chart Type Switcher */}
      <div className="inline-flex flex-wrap gap-1.5 p-1 rounded-xl bg-[#F1F5F9] dark:bg-[#0B0F17]">
        {CHART_TYPES.map((ct) => {
          const Icon = ct.icon;
          const active = chartType === ct.id;
          return (
            <button
              key={ct.id}
              type="button"
              onClick={() => setChartType(ct.id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                active
                  ? 'bg-white dark:bg-[#1E293B] text-[#00B386] shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-[#111827] dark:hover:text-white'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {ct.label}
            </button>
          );
        })}
      </div>

      {/* Chart Area */}
      <div className="h-[360px] w-full fin-subcard p-4">
        {chartType === 'bar' && dataMode !== 'monthly_cashflow' && (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={filteredCategories} margin={{ top: 10, right: 20, left: 0, bottom: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
              <XAxis dataKey="category" stroke={axisStroke} tick={{ fontSize: 11 }} />
              <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={tooltipStyle}
                formatter={(v) => [formatMoney(v, currency, true), 'Amount']}
              />
              <Legend />
              <Bar dataKey="amount" name={`Expense (${currency})`} radius={[8, 8, 0, 0]}>
                {filteredCategories.map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}

        {chartType === 'bar' && dataMode === 'monthly_cashflow' && (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={monthlySeries} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
              <XAxis dataKey="month" stroke={axisStroke} tick={{ fontSize: 11 }} />
              <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend />
              <Bar dataKey="income" name="Income" fill="#00B386" radius={[6, 6, 0, 0]} />
              <Bar dataKey="categorised_expense" name="Categorised Spend" fill="#5367FF" radius={[6, 6, 0, 0]} />
              <Bar dataKey="uncategorised_expense" name="Uncategorised Spend" fill="#F59E0B" radius={[6, 6, 0, 0]} />
              <Bar dataKey="savings" name="Net Savings" fill="#06B6D4" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}

        {chartType === 'pie' && (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={
                  dataMode === 'monthly_cashflow'
                    ? classifiedVsUnclassified.map((c) => ({
                        category: c.group,
                        amount: c.expense_amount,
                        color: c.color,
                      }))
                    : filteredCategories
                }
                dataKey="amount"
                nameKey="category"
                cx="50%"
                cy="50%"
                innerRadius={72}
                outerRadius={122}
                paddingAngle={3}
                label={({ category, percent }) => `${category} ${(percent * 100).toFixed(0)}%`}
              >
                {(dataMode === 'monthly_cashflow'
                  ? classifiedVsUnclassified
                  : filteredCategories
                ).map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={tooltipStyle}
                formatter={(v) => [formatMoney(v, currency, true), 'Amount']}
              />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        )}

        {chartType === 'line' && (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={dataMode === 'monthly_cashflow' ? monthlySeries : dailySeries}
              margin={{ top: 10, right: 20, left: 0, bottom: 10 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
              <XAxis
                dataKey={dataMode === 'monthly_cashflow' ? 'month' : 'date'}
                stroke={axisStroke}
                tick={{ fontSize: 11 }}
              />
              <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend />
              {dataMode !== 'uncategorised_only' && (
                <Line
                  type="monotone"
                  dataKey="categorised_expense"
                  name="Categorised Expense"
                  stroke="#00B386"
                  strokeWidth={2.5}
                  dot={dailySeries.length <= 60 ? { r: 3 } : false}
                />
              )}
              {dataMode !== 'categorised_only' && (
                <Line
                  type="monotone"
                  dataKey="uncategorised_expense"
                  name="Uncategorised Expense"
                  stroke="#F59E0B"
                  strokeWidth={2.5}
                  dot={dailySeries.length <= 60 ? { r: 3 } : false}
                />
              )}
              {dataMode === 'monthly_cashflow' && (
                <Line
                  type="monotone"
                  dataKey="savings"
                  name="Monthly Savings"
                  stroke="#5367FF"
                  strokeWidth={2.5}
                />
              )}
            </LineChart>
          </ResponsiveContainer>
        )}

        {chartType === 'area' && (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={dataMode === 'monthly_cashflow' ? monthlySeries : dailySeries}
              margin={{ top: 10, right: 20, left: 0, bottom: 10 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
              <XAxis
                dataKey={dataMode === 'monthly_cashflow' ? 'month' : 'date'}
                stroke={axisStroke}
                tick={{ fontSize: 11 }}
              />
              <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend />
              {dataMode !== 'uncategorised_only' && (
                <Area
                  type="monotone"
                  dataKey="categorised_expense"
                  stackId="1"
                  name="Categorised"
                  stroke="#00B386"
                  fill="#00B386"
                  fillOpacity={0.22}
                />
              )}
              {dataMode !== 'categorised_only' && (
                <Area
                  type="monotone"
                  dataKey="uncategorised_expense"
                  stackId="1"
                  name="Uncategorised"
                  stroke="#F59E0B"
                  fill="#F59E0B"
                  fillOpacity={0.28}
                />
              )}
            </AreaChart>
          </ResponsiveContainer>
        )}

        {chartType === 'radar' && (
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart cx="50%" cy="50%" outerRadius="75%" data={filteredCategories}>
              <PolarGrid stroke={gridStroke} />
              <PolarAngleAxis dataKey="category" stroke={axisStroke} tick={{ fontSize: 11 }} />
              <PolarRadiusAxis stroke={axisStroke} tick={{ fontSize: 10 }} />
              <Radar
                name="Category Spend"
                dataKey="amount"
                stroke="#5367FF"
                fill="#5367FF"
                fillOpacity={0.35}
              />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend />
            </RadarChart>
          </ResponsiveContainer>
        )}

        {chartType === 'compare' && (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={classifiedVsUnclassified} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
              <XAxis dataKey="group" stroke={axisStroke} />
              <YAxis yAxisId="left" stroke="#00B386" />
              <YAxis yAxisId="right" orientation="right" stroke="#5367FF" />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend />
              <Bar
                yAxisId="left"
                dataKey="expense_amount"
                name={`Total Expense (${currency})`}
                fill="#00B386"
                radius={[8, 8, 0, 0]}
              />
              <Bar
                yAxisId="right"
                dataKey="count"
                name="Transaction Count"
                fill="#5367FF"
                radius={[8, 8, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* Category Summary Chips */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2.5">
        {categoryBreakdown.map((c) => (
          <div key={c.category} className="fin-subcard p-3 flex flex-col gap-1">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-600 dark:text-slate-300 truncate">
                {c.category}
              </span>
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ backgroundColor: c.color }}
              />
            </div>
            <div className="text-sm font-extrabold text-[#111827] dark:text-white tabular-nums">
              {formatMoney(c.amount, currency)}
            </div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400">{c.count} tx(s)</div>
          </div>
        ))}
      </div>
    </div>
  );
}

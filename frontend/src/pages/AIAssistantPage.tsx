import { useEffect, useState } from 'react'
import { api } from '../lib/api'

interface Insights {
  invoicing: { total_invoices: number; total_sales: number; outstanding: number; collection_rate: number }
  purchasing: { total_purchases: number; total_purchase_value: number }
  master_data: { clients: number; products: number }
  top_clients: { name: string; total: number }[]
  recent_invoices: { invoice_number: string; date: string; total: number; status: string }[]
}
interface CashflowRow { month: string; sales: number; purchases: number; net: number }
interface Alert { type: string; severity: 'high' | 'medium' | 'low'; message: string }

const fmt = (n: number) => '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const fmtCompact = (n: number) => {
  if (n >= 1_00_000) return '₹' + (n / 1_00_000).toFixed(1) + 'L'
  if (n >= 1_000) return '₹' + (n / 1_000).toFixed(1) + 'K'
  return '₹' + n.toFixed(0)
}

const statusColor: Record<string, string> = {
  paid: 'bg-green-100 text-green-700',
  partial: 'bg-yellow-100 text-yellow-700',
  unpaid: 'bg-red-100 text-red-700',
  overdue: 'bg-red-200 text-red-800',
}

export function AIAssistantPage() {
  const [insights, setInsights] = useState<Insights | null>(null)
  const [cashflow, setCashflow] = useState<CashflowRow[]>([])
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const load = async () => {
      setLoading(true)
      try {
        const [ins, cf, al] = await Promise.all([
          api.get<Insights>('/ai-assistant/insights'),
          api.get<CashflowRow[]>('/ai-assistant/cashflow?months=6'),
          api.get<Alert[]>('/ai-assistant/alerts'),
        ])
        setInsights(ins)
        setCashflow(Array.isArray(cf) ? cf : [])
        setAlerts(Array.isArray(al) ? al : [])
      } catch { /* ignore */ }
      setLoading(false)
    }
    load()
  }, [])

  if (loading) return <div className="p-8 text-gray-500">Loading business insights…</div>

  if (!insights) return <div className="p-8 text-gray-400">No data available yet. Start by creating invoices and purchases.</div>

  const { invoicing, purchasing, master_data, top_clients, recent_invoices } = insights

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center gap-3 mb-6">
        <div className="w-10 h-10 rounded-xl bg-indigo-600 flex items-center justify-center">
          <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
          </svg>
        </div>
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Business Insights</h1>
          <p className="text-sm text-gray-500">Derived from your data — no external AI needed</p>
        </div>
      </div>

      {/* Alerts */}
      {alerts.length > 0 && (
        <div className="mb-6 space-y-2">
          {alerts.map((a, i) => (
            <div key={i} className={`flex items-start gap-3 p-4 rounded-xl border ${
              a.severity === 'high' ? 'bg-red-50 border-red-200' :
              a.severity === 'medium' ? 'bg-orange-50 border-orange-200' : 'bg-yellow-50 border-yellow-200'
            }`}>
              <span className="text-lg">{a.severity === 'high' ? '🚨' : a.severity === 'medium' ? '⚠️' : 'ℹ️'}</span>
              <div>
                <div className="font-medium text-sm">{a.message}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <KPICard label="Total Sales" value={fmtCompact(invoicing.total_sales)} sub={`${invoicing.total_invoices} invoices`} color="indigo" />
        <KPICard label="Outstanding" value={fmtCompact(invoicing.outstanding)} sub={`${invoicing.collection_rate.toFixed(0)}% collected`} color={invoicing.outstanding > 0 ? 'red' : 'green'} />
        <KPICard label="Total Purchases" value={fmtCompact(purchasing.total_purchase_value)} sub={`${purchasing.total_purchases} bills`} color="gray" />
        <KPICard label="Gross Margin" value={fmtCompact(invoicing.total_sales - purchasing.total_purchase_value)} sub={invoicing.total_sales > 0 ? `${(((invoicing.total_sales - purchasing.total_purchase_value) / invoicing.total_sales) * 100).toFixed(1)}% margin` : ''} color="green" />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        {/* Cashflow table */}
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b font-semibold">Monthly Cashflow (Last 6 months)</div>
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-xs font-semibold text-gray-500">
              <tr>
                <th className="px-4 py-2 text-left">Month</th>
                <th className="px-4 py-2 text-right">Sales</th>
                <th className="px-4 py-2 text-right">Purchases</th>
                <th className="px-4 py-2 text-right">Net</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {cashflow.length === 0 ? (
                <tr><td colSpan={4} className="px-4 py-6 text-center text-gray-400">No cashflow data</td></tr>
              ) : cashflow.map(r => (
                <tr key={r.month} className="hover:bg-gray-50">
                  <td className="px-4 py-2 font-medium">{r.month}</td>
                  <td className="px-4 py-2 text-right text-green-600">{fmtCompact(r.sales)}</td>
                  <td className="px-4 py-2 text-right text-red-500">{fmtCompact(r.purchases)}</td>
                  <td className={`px-4 py-2 text-right font-semibold ${r.net >= 0 ? 'text-green-700' : 'text-red-600'}`}>
                    {fmtCompact(r.net)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Top clients */}
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b font-semibold">Top Clients</div>
          {top_clients.length === 0 ? (
            <div className="p-6 text-center text-gray-400 text-sm">No client data yet</div>
          ) : (
            <div className="p-4 space-y-3">
              {top_clients.map((c, i) => {
                const max = top_clients[0].total
                const pct = max > 0 ? (c.total / max) * 100 : 0
                return (
                  <div key={i}>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="font-medium">{c.name}</span>
                      <span className="text-gray-600">{fmtCompact(c.total)}</span>
                    </div>
                    <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
                      <div className="h-full bg-indigo-500 rounded-full transition-all" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {/* Recent invoices */}
      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b font-semibold">Recent Invoices</div>
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-xs font-semibold text-gray-500 uppercase">
            <tr>{['Invoice #', 'Date', 'Amount', 'Status'].map(h => (
              <th key={h} className="px-4 py-3 text-left">{h}</th>
            ))}</tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {recent_invoices.length === 0 ? (
              <tr><td colSpan={4} className="px-4 py-8 text-center text-gray-400">No invoices yet</td></tr>
            ) : recent_invoices.map((inv, i) => (
              <tr key={i} className="hover:bg-gray-50">
                <td className="px-4 py-3 font-mono text-xs font-medium">{inv.invoice_number}</td>
                <td className="px-4 py-3 text-gray-600">{inv.date?.slice(0, 10)}</td>
                <td className="px-4 py-3 font-semibold">{fmt(inv.total)}</td>
                <td className="px-4 py-3">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium capitalize ${statusColor[inv.status] || 'bg-gray-100 text-gray-600'}`}>
                    {inv.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Master data footer */}
      <div className="mt-6 flex gap-4 text-xs text-gray-400">
        <span>{master_data.clients} clients</span>
        <span>·</span>
        <span>{master_data.products} products</span>
      </div>
    </div>
  )
}

function KPICard({ label, value, sub, color }: { label: string; value: string; sub: string; color: string }) {
  const colors: Record<string, string> = {
    indigo: 'text-indigo-600', green: 'text-green-600', red: 'text-red-600', gray: 'text-gray-700',
  }
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4">
      <div className="text-xs text-gray-500">{label}</div>
      <div className={`text-2xl font-bold mt-1 ${colors[color] || 'text-gray-900'}`}>{value}</div>
      {sub && <div className="text-xs text-gray-400 mt-0.5">{sub}</div>}
    </div>
  )
}

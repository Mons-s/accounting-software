import { useState, useEffect } from 'react'
import { api } from '../lib/api'

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}
function pct(n: number) { return n.toFixed(1) + '%' }

type Report = 'sales' | 'gst' | 'pl' | 'products'

function thisMonth() {
  const today = new Date()
  const start = new Date(today.getFullYear(), today.getMonth(), 1).toISOString().slice(0, 10)
  return { from: start, to: today.toISOString().slice(0, 10) }
}

export function ReportsPage() {
  const [report, setReport] = useState<Report>('sales')
  const def = thisMonth()
  const [from, setFrom] = useState(def.from)
  const [to, setTo]     = useState(def.to)
  const [data, setData] = useState<Record<string, unknown> | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => { load() }, [report, from, to])

  async function load() {
    setLoading(true)
    setData(null)
    try {
      const params = `from_date=${from}&to_date=${to}`
      const paths: Record<Report, string> = {
        sales:    `/reports/sales-summary?${params}`,
        gst:      `/reports/gst-summary?${params}`,
        pl:       `/reports/profit-loss?${params}`,
        products: `/reports/top-products?${params}`,
      }
      const result = await api.get<Record<string, unknown>>(paths[report])
      setData(result)
    } catch {
      // API error — data stays null, loading spinner ends
    } finally {
      setLoading(false)
    }
  }

  const TABS: { key: Report; label: string }[] = [
    { key: 'sales',    label: 'Sales Summary' },
    { key: 'gst',      label: 'GST Summary' },
    { key: 'pl',       label: 'Profit & Loss' },
    { key: 'products', label: 'Top Products' },
  ]

  return (
    <div className="p-6">
      <h1 className="text-xl font-bold text-slate-800 mb-6">Reports</h1>

      {/* Report tabs */}
      <div className="flex gap-1 mb-4 border-b border-slate-200">
        {TABS.map(t => (
          <button key={t.key} onClick={() => { setData(null); setReport(t.key) }}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              report === t.key ? 'border-indigo-600 text-indigo-600' : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Date range */}
      <div className="flex items-center gap-3 mb-6 bg-white border border-slate-100 rounded-xl px-4 py-3 shadow-sm w-fit">
        <label className="text-xs text-slate-500">From</label>
        <input type="date" value={from} onChange={e => setFrom(e.target.value)}
          className="border border-slate-200 rounded px-2 py-1 text-sm" />
        <label className="text-xs text-slate-500">To</label>
        <input type="date" value={to} onChange={e => setTo(e.target.value)}
          className="border border-slate-200 rounded px-2 py-1 text-sm" />
      </div>

      {loading && <div className="text-center text-slate-400 py-12">Loading…</div>}

      {!loading && data && report === 'sales' && <SalesReport data={data as unknown as SalesData} />}
      {!loading && data && report === 'gst'   && <GstReport   data={data as unknown as GstData} />}
      {!loading && data && report === 'pl'    && <PLReport     data={data as unknown as PLData} />}
      {!loading && data && report === 'products' && <ProductsReport data={data as unknown as ProductsData} />}
    </div>
  )
}

// ── Sales Summary ─────────────────────────────────────────────────────────────

interface SalesData {
  from_date: string; to_date: string
  totals: { invoice_count: number; subtotal: number; discount_amount: number; taxable_value: number; cgst_amount: number; sgst_amount: number; igst_amount: number; total_amount: number; paid_amount: number; pending_amount: number }
  daily: { date: string; total: number }[]
  top_clients: { client_id: string; name: string; total: number }[]
}

function SalesReport({ data }: { data: SalesData }) {
  const { totals, daily, top_clients } = data
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Invoices', value: totals.invoice_count.toString() },
          { label: 'Total Sales', value: fmt(totals.total_amount) },
          { label: 'Collected', value: fmt(totals.paid_amount) },
          { label: 'Pending', value: fmt(totals.pending_amount) },
        ].map(c => (
          <div key={c.label} className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs text-slate-500 mb-1">{c.label}</div>
            <div className="text-xl font-bold text-slate-800">{c.value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
          <div className="text-sm font-semibold text-slate-700 mb-3">Tax Breakdown</div>
          <table className="w-full text-sm">
            <tbody className="divide-y divide-slate-50">
              {[
                ['Subtotal', totals.subtotal],
                ['Discount', -totals.discount_amount],
                ['Taxable Value', totals.taxable_value],
                ['CGST', totals.cgst_amount],
                ['SGST', totals.sgst_amount],
                ['IGST', totals.igst_amount],
              ].map(([label, val]) => (
                <tr key={String(label)}>
                  <td className="py-1.5 text-slate-500">{String(label)}</td>
                  <td className="py-1.5 text-right font-medium">{fmt(Number(val))}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t border-slate-200">
                <td className="py-2 font-bold">Total</td>
                <td className="py-2 text-right font-bold">{fmt(totals.total_amount)}</td>
              </tr>
            </tfoot>
          </table>
        </div>

        <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
          <div className="text-sm font-semibold text-slate-700 mb-3">Top Clients</div>
          {top_clients.length === 0
            ? <div className="text-slate-400 text-sm">No data</div>
            : <table className="w-full text-sm">
              <tbody className="divide-y divide-slate-50">
                {top_clients.map(c => (
                  <tr key={c.client_id}>
                    <td className="py-1.5 text-slate-700">{c.name}</td>
                    <td className="py-1.5 text-right font-medium">{fmt(c.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          }
        </div>
      </div>

      {daily.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
          <div className="text-sm font-semibold text-slate-700 mb-3">Daily Sales</div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs text-slate-500 border-b border-slate-100">
                  <th className="text-left pb-2">Date</th>
                  <th className="text-right pb-2">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {daily.map(d => (
                  <tr key={d.date}>
                    <td className="py-1.5">{d.date}</td>
                    <td className="py-1.5 text-right font-medium">{fmt(d.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

// ── GST Summary ───────────────────────────────────────────────────────────────

interface GstData {
  from_date: string; to_date: string
  by_rate: { gst_rate: number; taxable_value: number; cgst: number; sgst: number; igst: number; total_tax: number }[]
  grand: { taxable_value: number; cgst: number; sgst: number; igst: number; total_tax: number }
}

function GstReport({ data }: { data: GstData }) {
  const { by_rate, grand } = data
  if (!by_rate || !grand) return null
  return (
    <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
      <div className="text-sm font-semibold text-slate-700 mb-3">GST Summary by Tax Rate</div>
      {by_rate.length === 0
        ? <div className="text-slate-400 text-sm">No confirmed/paid invoices in this period.</div>
        : <table className="w-full text-sm">
          <thead className="bg-slate-50 text-xs text-slate-500 border-b border-slate-100">
            <tr>
              <th className="text-left px-3 py-2">Rate</th>
              <th className="text-right px-3 py-2">Taxable Value</th>
              <th className="text-right px-3 py-2">CGST</th>
              <th className="text-right px-3 py-2">SGST</th>
              <th className="text-right px-3 py-2">IGST</th>
              <th className="text-right px-3 py-2">Total Tax</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {by_rate.map(r => (
              <tr key={r.gst_rate}>
                <td className="px-3 py-2 font-medium">{r.gst_rate}%</td>
                <td className="px-3 py-2 text-right">{fmt(r.taxable_value)}</td>
                <td className="px-3 py-2 text-right">{fmt(r.cgst)}</td>
                <td className="px-3 py-2 text-right">{fmt(r.sgst)}</td>
                <td className="px-3 py-2 text-right">{fmt(r.igst)}</td>
                <td className="px-3 py-2 text-right font-medium">{fmt(r.total_tax)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="border-t-2 border-slate-200 font-bold">
            <tr>
              <td className="px-3 py-2">Total</td>
              <td className="px-3 py-2 text-right">{fmt(grand.taxable_value)}</td>
              <td className="px-3 py-2 text-right">{fmt(grand.cgst)}</td>
              <td className="px-3 py-2 text-right">{fmt(grand.sgst)}</td>
              <td className="px-3 py-2 text-right">{fmt(grand.igst)}</td>
              <td className="px-3 py-2 text-right">{fmt(grand.total_tax)}</td>
            </tr>
          </tfoot>
        </table>
      }
    </div>
  )
}

// ── Profit & Loss ─────────────────────────────────────────────────────────────

interface PLData {
  from_date: string; to_date: string
  income: number; cogs: number; gross_profit: number; gp_pct: number
}

function PLReport({ data }: { data: PLData }) {
  return (
    <div className="bg-white rounded-xl border border-slate-100 p-6 shadow-sm max-w-md">
      <div className="text-sm font-semibold text-slate-700 mb-4">Profit & Loss — {data.from_date} to {data.to_date}</div>
      <table className="w-full text-sm">
        <tbody>
          <tr><td className="py-2 text-slate-600">Sales (Taxable Value)</td><td className="text-right font-medium">{fmt(data.income)}</td></tr>
          <tr><td className="py-2 text-slate-600">Cost of Goods (Purchases)</td><td className="text-right font-medium text-red-600">({fmt(data.cogs)})</td></tr>
          <tr className="border-t border-slate-200">
            <td className="py-2 font-bold text-slate-800">Gross Profit</td>
            <td className={`text-right font-bold text-lg ${data.gross_profit >= 0 ? 'text-green-700' : 'text-red-700'}`}>
              {fmt(data.gross_profit)}
            </td>
          </tr>
          <tr><td className="py-1 text-xs text-slate-400">GP Margin</td><td className="text-right text-xs text-slate-500">{pct(data.gp_pct)}</td></tr>
        </tbody>
      </table>
      <p className="text-xs text-slate-400 mt-4">Note: Gross profit uses taxable values only. Expenses, overheads, and depreciation are not included.</p>
    </div>
  )
}

// ── Top Products ──────────────────────────────────────────────────────────────

interface ProductsData {
  from_date: string; to_date: string
  products: { product_id: string | null; name: string; qty: number; total: number }[]
}

function ProductsReport({ data }: { data: ProductsData }) {
  return (
    <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
      <div className="text-sm font-semibold text-slate-700 mb-3">Top Products by Revenue</div>
      {data.products.length === 0
        ? <div className="text-slate-400 text-sm">No data</div>
        : <table className="w-full text-sm">
          <thead className="bg-slate-50 text-xs text-slate-500 border-b border-slate-100">
            <tr>
              <th className="text-left px-3 py-2">#</th>
              <th className="text-left px-3 py-2">Product</th>
              <th className="text-right px-3 py-2">Qty Sold</th>
              <th className="text-right px-3 py-2">Revenue</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {data.products.map((p, i) => (
              <tr key={p.product_id || p.name}>
                <td className="px-3 py-2 text-slate-400">{i + 1}</td>
                <td className="px-3 py-2">{p.name}</td>
                <td className="px-3 py-2 text-right">{p.qty}</td>
                <td className="px-3 py-2 text-right font-medium">{fmt(p.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    </div>
  )
}

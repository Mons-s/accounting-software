import { useEffect, useState } from 'react'
import { api } from '../lib/api'

interface Employee {
  id: string; employee_code: string; name: string; designation?: string; department?: string
  basic_salary: number; hra: number; da: number; other_allowances: number; gross_salary: number
  pf_applicable: number; esic_applicable: number; status: string
}
interface PayrollRun { id: string; month: string; employee_count: number; total_gross: number; total_net: number; processed_at: string }
interface Summary { total_employees: number; active_employees: number; monthly_gross_liability: number; payroll_runs: number; last_run_month?: string }

const fmt = (n: number) => '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const emptyEmp = { name: '', employee_code: '', designation: '', department: '', pan: '', uan: '', basic_salary: '', hra: '', da: '', other_allowances: '', pf_applicable: 0, esic_applicable: 0, joining_date: '' }

export function PayrollPage() {
  const [tab, setTab] = useState<'employees' | 'runs'>('employees')
  const [summary, setSummary] = useState<Summary | null>(null)
  const [employees, setEmployees] = useState<Employee[]>([])
  const [runs, setRuns] = useState<PayrollRun[]>([])
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState(emptyEmp)
  const [runMonth, setRunMonth] = useState(() => new Date().toISOString().slice(0, 7))
  const [processing, setProcessing] = useState(false)
  const [runResult, setRunResult] = useState<any>(null)

  const load = async () => {
    setLoading(true)
    try {
      const [sum, emps, r] = await Promise.all([
        api.get<Summary>('/payroll/summary'),
        api.get<Employee[]>('/payroll/employees'),
        api.get<PayrollRun[]>('/payroll/runs'),
      ])
      setSummary(sum)
      setEmployees(Array.isArray(emps) ? emps : [])
      setRuns(Array.isArray(r) ? r : [])
    } catch { /* ignore */ }
    setLoading(false)
  }

  useEffect(() => { load() }, [])

  const addEmployee = async () => {
    setErr('')
    try {
      await api.post('/payroll/employees', {
        ...form,
        basic_salary: parseFloat(form.basic_salary) || 0,
        hra: parseFloat(form.hra) || 0,
        da: parseFloat(form.da) || 0,
        other_allowances: parseFloat(form.other_allowances) || 0,
      })
      setForm(emptyEmp)
      setShowAdd(false)
      load()
    } catch (e: any) { setErr(e?.detail || 'Failed to add employee') }
  }

  const terminate = async (id: string) => {
    const d = prompt('Enter leaving date (YYYY-MM-DD):')
    if (!d) return
    try {
      await api.patch(`/payroll/employees/${id}/terminate?leaving_date=${d}`, {})
      load()
    } catch (e: any) { setErr(e?.detail || 'Failed') }
  }

  const processPayroll = async () => {
    setErr('')
    setProcessing(true)
    setRunResult(null)
    try {
      const activeEmps = employees.filter(e => e.status === 'Active')
      if (activeEmps.length === 0) { setErr('No active employees'); setProcessing(false); return }
      const items = activeEmps.map(e => ({
        employee_id: e.id,
        basic: e.basic_salary, hra: e.hra, da: e.da, other_allowances: e.other_allowances,
        pf_applicable: e.pf_applicable, esic_applicable: e.esic_applicable,
        tds_deduction: 0, other_deductions: 0,
      }))
      const result = await api.post('/payroll/runs', { month: runMonth, items })
      setRunResult(result)
      load()
    } catch (e: any) { setErr(e?.detail || 'Payroll processing failed') }
    setProcessing(false)
  }

  if (loading) return <div className="p-8 text-gray-500">Loading payroll…</div>

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Payroll</h1>

      {err && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{err}</div>}

      {/* Summary */}
      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          {[
            { label: 'Total Employees', value: String(summary.total_employees) },
            { label: 'Active', value: String(summary.active_employees), color: 'text-green-600' },
            { label: 'Monthly Liability', value: fmt(summary.monthly_gross_liability), color: 'text-indigo-600' },
            { label: 'Last Run', value: summary.last_run_month || 'Never' },
          ].map(k => (
            <div key={k.label} className="bg-white border border-gray-200 rounded-xl p-4">
              <div className="text-xs text-gray-500">{k.label}</div>
              <div className={`font-bold text-xl mt-1 ${k.color || 'text-gray-900'}`}>{k.value}</div>
            </div>
          ))}
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 bg-gray-100 rounded-xl p-1 w-fit mb-6">
        {(['employees', 'runs'] as const).map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-2 rounded-lg text-sm font-medium capitalize transition ${tab === t ? 'bg-white shadow text-indigo-600' : 'text-gray-600 hover:text-gray-900'}`}>
            {t}
          </button>
        ))}
      </div>

      {tab === 'employees' && (
        <>
          <div className="flex justify-between items-center mb-4">
            <div className="text-sm text-gray-500">{employees.length} employees</div>
            <button onClick={() => setShowAdd(true)}
              className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700">
              + Add Employee
            </button>
          </div>

          {/* Add form */}
          {showAdd && (
            <div className="bg-indigo-50 border border-indigo-200 rounded-xl p-5 mb-6">
              <h3 className="font-semibold mb-4">Add Employee</h3>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {[
                  { key: 'name', label: 'Full Name', type: 'text' },
                  { key: 'employee_code', label: 'Employee Code', type: 'text', placeholder: 'Auto-generated' },
                  { key: 'designation', label: 'Designation', type: 'text' },
                  { key: 'department', label: 'Department', type: 'text' },
                  { key: 'pan', label: 'PAN', type: 'text' },
                  { key: 'uan', label: 'UAN', type: 'text' },
                  { key: 'basic_salary', label: 'Basic Salary (₹)', type: 'number' },
                  { key: 'hra', label: 'HRA (₹)', type: 'number' },
                  { key: 'da', label: 'DA (₹)', type: 'number' },
                  { key: 'other_allowances', label: 'Other Allowances (₹)', type: 'number' },
                  { key: 'joining_date', label: 'Joining Date', type: 'date' },
                ].map(f => (
                  <div key={f.key}>
                    <label className="text-xs font-medium text-gray-600">{f.label}</label>
                    <input type={f.type} placeholder={f.placeholder} value={(form as any)[f.key]}
                      onChange={e => setForm(p => ({ ...p, [f.key]: e.target.value }))}
                      className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
                  </div>
                ))}
                <div className="col-span-2 flex gap-4">
                  <label className="flex items-center gap-2 text-sm cursor-pointer">
                    <input type="checkbox" checked={!!form.pf_applicable}
                      onChange={e => setForm(p => ({ ...p, pf_applicable: e.target.checked ? 1 : 0 }))} />
                    PF Applicable (12%)
                  </label>
                  <label className="flex items-center gap-2 text-sm cursor-pointer">
                    <input type="checkbox" checked={!!form.esic_applicable}
                      onChange={e => setForm(p => ({ ...p, esic_applicable: e.target.checked ? 1 : 0 }))} />
                    ESIC Applicable (0.75%)
                  </label>
                </div>
              </div>
              <div className="mt-3 flex gap-2">
                <button onClick={addEmployee} className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700">Save</button>
                <button onClick={() => setShowAdd(false)} className="px-4 py-2 bg-white border border-gray-300 rounded-lg text-sm hover:bg-gray-50">Cancel</button>
              </div>
            </div>
          )}

          <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs font-semibold text-gray-500 uppercase">
                <tr>{['Code', 'Name', 'Designation', 'Basic', 'HRA', 'DA', 'Gross', 'PF', 'Status', ''].map(h => (
                  <th key={h} className="px-4 py-3 text-left">{h}</th>
                ))}</tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {employees.length === 0 ? (
                  <tr><td colSpan={10} className="px-4 py-8 text-center text-gray-400">No employees yet</td></tr>
                ) : employees.map(e => (
                  <tr key={e.id} className="hover:bg-gray-50">
                    <td className="px-4 py-3 font-mono text-xs">{e.employee_code}</td>
                    <td className="px-4 py-3 font-medium">{e.name}</td>
                    <td className="px-4 py-3 text-gray-600">{e.designation || '—'}</td>
                    <td className="px-4 py-3">{fmt(e.basic_salary)}</td>
                    <td className="px-4 py-3">{fmt(e.hra)}</td>
                    <td className="px-4 py-3">{fmt(e.da)}</td>
                    <td className="px-4 py-3 font-semibold">{fmt(e.gross_salary)}</td>
                    <td className="px-4 py-3">{e.pf_applicable ? '✓' : '—'}</td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        e.status === 'Active' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'
                      }`}>{e.status}</span>
                    </td>
                    <td className="px-4 py-3">
                      {e.status === 'Active' && (
                        <button onClick={() => terminate(e.id)} className="text-xs text-red-500 hover:underline">Terminate</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === 'runs' && (
        <>
          <div className="bg-white border border-gray-200 rounded-xl p-5 mb-6">
            <h3 className="font-semibold mb-3">Process Payroll</h3>
            <div className="flex items-end gap-3">
              <div>
                <label className="text-xs font-medium text-gray-600">Month</label>
                <input type="month" value={runMonth} onChange={e => setRunMonth(e.target.value)}
                  className="mt-1 block border border-gray-300 rounded-lg px-3 py-2 text-sm" />
              </div>
              <button onClick={processPayroll} disabled={processing}
                className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
                {processing ? 'Processing…' : `Process for ${runMonth}`}
              </button>
            </div>
            {runResult && (
              <div className="mt-4 bg-green-50 border border-green-200 rounded-lg p-3 text-sm">
                Payroll processed: {runResult.employee_count} employees · Gross {fmt(runResult.total_gross)} · Net {fmt(runResult.total_net)}
              </div>
            )}
          </div>

          <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs font-semibold text-gray-500 uppercase">
                <tr>{['Month', 'Employees', 'Total Gross', 'Total Deductions', 'Total Net', 'Processed At'].map(h => (
                  <th key={h} className="px-4 py-3 text-left">{h}</th>
                ))}</tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {runs.length === 0 ? (
                  <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-400">No payroll runs yet</td></tr>
                ) : runs.map(r => (
                  <tr key={r.id} className="hover:bg-gray-50">
                    <td className="px-4 py-3 font-semibold">{r.month}</td>
                    <td className="px-4 py-3">{r.employee_count}</td>
                    <td className="px-4 py-3">{fmt(r.total_gross)}</td>
                    <td className="px-4 py-3 text-red-600">{fmt(r.total_gross - r.total_net)}</td>
                    <td className="px-4 py-3 font-semibold text-green-700">{fmt(r.total_net)}</td>
                    <td className="px-4 py-3 text-gray-500">{new Date(r.processed_at).toLocaleDateString('en-IN')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

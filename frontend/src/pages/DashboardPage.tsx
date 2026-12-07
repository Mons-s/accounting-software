import { getUser } from '../lib/auth'

const CARDS = [
  { label: "Today's Sales", value: '—', sub: 'Coming soon', color: 'bg-indigo-500' },
  { label: 'Invoices Today', value: '—', sub: 'Coming soon', color: 'bg-blue-500' },
  { label: 'Low Stock Items', value: '—', sub: 'Coming soon', color: 'bg-amber-500' },
  { label: 'Pending Payments', value: '—', sub: 'Coming soon', color: 'bg-rose-500' },
]

export function DashboardPage() {
  const user = getUser()

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-800">
          Good day, {user?.name?.split(' ')[0]} 👋
        </h1>
        <p className="text-slate-500 text-sm mt-1">
          Here's what's happening at your shop today.
        </p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 mb-8">
        {CARDS.map(card => (
          <div key={card.label} className="bg-white rounded-xl shadow-sm border border-slate-100 p-5">
            <div className={`w-10 h-10 rounded-lg ${card.color} flex items-center justify-center mb-3`}>
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div className="text-2xl font-bold text-slate-800">{card.value}</div>
            <div className="text-sm text-slate-500 mt-0.5">{card.label}</div>
            <div className="text-xs text-slate-400 mt-1">{card.sub}</div>
          </div>
        ))}
      </div>

      {/* Quick links */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-100 p-6">
        <h2 className="text-base font-semibold text-slate-700 mb-4">Quick Actions</h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { label: 'New Invoice', icon: '🧾', href: '/invoices' },
            { label: 'Add Product', icon: '📦', href: '/products' },
            { label: 'Add Client', icon: '👤', href: '/clients' },
            { label: 'Reports', icon: '📊', href: '/reports' },
          ].map(item => (
            <a
              key={item.label}
              href={item.href}
              className="flex flex-col items-center gap-2 p-4 rounded-xl bg-slate-50 hover:bg-indigo-50 hover:border-indigo-200 border border-transparent transition-all text-sm text-slate-600 hover:text-indigo-700"
            >
              <span className="text-2xl">{item.icon}</span>
              <span className="font-medium">{item.label}</span>
            </a>
          ))}
        </div>
      </div>
    </div>
  )
}

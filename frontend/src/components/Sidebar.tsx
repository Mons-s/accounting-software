import { NavLink, useNavigate } from 'react-router-dom'
import { clearAuth, getUser } from '../lib/auth'

// Role groups — keep in sync with api/routers/auth.py roles
const ADMIN:   string[] = ['owner', 'accountant']
const MGR_UP:  string[] = ['owner', 'accountant', 'branch_manager']
const OPS:     string[] = ['owner', 'accountant', 'branch_manager', 'stock_manager']
const SALES:   string[] = ['owner', 'accountant', 'branch_manager', 'cashier']
const ALL:     string[] = ['owner', 'accountant', 'branch_manager', 'cashier', 'stock_manager', 'viewer']

type NavItem = {
  to: string
  label: string
  icon: React.ReactNode
  roles: string[]   // required — every item must declare who can see it
}
type Section = { heading: string; items: NavItem[] }

const icon = (d: string) => (
  <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d={d} />
  </svg>
)

const SECTIONS: Section[] = [
  {
    heading: 'Main',
    items: [
      {
        to: '/dashboard', label: 'Dashboard', roles: ALL,
        icon: icon('M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6'),
      },
      {
        to: '/products', label: 'Products', roles: ALL,
        icon: icon('M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4'),
      },
      {
        // Cashier needs customer look-up and registration at POS
        to: '/clients', label: 'Clients', roles: SALES,
        icon: icon('M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z'),
      },
      {
        // Supplier management — not a cashier concern
        to: '/vendors', label: 'Vendors', roles: OPS,
        icon: icon('M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4'),
      },
    ],
  },
  {
    heading: 'Sales & Purchases',
    items: [
      {
        // Cashier creates and prints invoices
        to: '/invoices', label: 'Invoices', roles: SALES,
        icon: icon('M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z'),
      },
      {
        // Supplier invoices / GRN — not visible to cashier
        to: '/purchases', label: 'Purchases', roles: OPS,
        icon: icon('M3 3h2l.4 2M7 13h10l4-8H5.4M7 13L5.4 5M7 13l-2.293 2.293c-.63.63-.184 1.707.707 1.707H17m0 0a2 2 0 100 4 2 2 0 000-4zm-8 2a2 2 0 11-4 0 2 2 0 014 0z'),
      },
      {
        // Accounting-level payment receipts / outstanding — manager & above
        to: '/payments', label: 'Payments', roles: MGR_UP,
        icon: icon('M17 9V7a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2m2 4h10a2 2 0 002-2v-6a2 2 0 00-2-2H9a2 2 0 00-2 2v6a2 2 0 002 2zm7-5a2 2 0 11-4 0 2 2 0 014 0z'),
      },
      {
        // Credit notes involve accounting entries — not for cashier
        to: '/credit-notes', label: 'Credit Notes', roles: MGR_UP,
        icon: icon('M9 14l6-6m-5.5.5h.01m4.99 5h.01M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16l3.5-2 3.5 2 3.5-2 3.5 2z'),
      },
    ],
  },
  {
    heading: 'Inventory',
    items: [
      {
        // Stock adjustments require authorisation — not for cashier
        to: '/stock', label: 'Stock / Godowns', roles: OPS,
        icon: icon('M5 8h14M5 8a2 2 0 110-4h14a2 2 0 110 4M5 8v10a2 2 0 002 2h10a2 2 0 002-2V8m-9 4h4'),
      },
    ],
  },
  {
    heading: 'Finance',
    items: [
      {
        to: '/expenses', label: 'Expenses', roles: MGR_UP,
        icon: icon('M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 8v1m0 0c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z'),
      },
      {
        // Balance sheet / journal — accountants only
        to: '/accounting', label: 'Accounting', roles: ADMIN,
        icon: icon('M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z'),
      },
      {
        to: '/financial-years', label: 'Financial Years', roles: ADMIN,
        icon: icon('M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z'),
      },
      {
        // Bank balances restricted from cashier
        to: '/bank-reconciliation', label: 'Bank Recon', roles: ADMIN,
        icon: icon('M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z'),
      },
    ],
  },
  {
    heading: 'Tax & Compliance',
    items: [
      {
        // GST filing reports restricted from cashier
        to: '/reports', label: 'Reports / GST', roles: MGR_UP,
        icon: icon('M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z'),
      },
      {
        to: '/tds', label: 'TDS', roles: ADMIN,
        icon: icon('M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2'),
      },
      {
        to: '/fixed-assets', label: 'Fixed Assets', roles: ADMIN,
        icon: icon('M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5'),
      },
    ],
  },
  {
    heading: 'HR',
    items: [
      {
        // Employee salaries restricted from cashier
        to: '/payroll', label: 'Payroll', roles: MGR_UP,
        icon: icon('M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z'),
      },
      {
        // All staff manage their own shift
        to: '/shifts', label: 'Shifts', roles: ALL,
        icon: icon('M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z'),
      },
    ],
  },
  {
    heading: 'Tools',
    items: [
      {
        to: '/users', label: 'Users', roles: ADMIN,
        icon: icon('M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z'),
      },
      {
        to: '/tally-import', label: 'Tally Import', roles: ADMIN,
        icon: icon('M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12'),
      },
      {
        // Backend already strips cost/margin for non-admin; hide nav for cashier/stock_manager too
        to: '/ai-assistant', label: 'AI Assistant', roles: MGR_UP,
        icon: icon('M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z'),
      },
      {
        // System configuration restricted
        to: '/settings', label: 'Settings', roles: ADMIN,
        icon: (
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8}
              d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8}
              d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
          </svg>
        ),
      },
    ],
  },
]

const ROLE_BADGE: Record<string, string> = {
  owner:          'bg-indigo-500',
  accountant:     'bg-blue-500',
  cashier:        'bg-green-500',
  stock_manager:  'bg-amber-500',
  branch_manager: 'bg-purple-500',
  viewer:         'bg-slate-500',
}

export function Sidebar() {
  const user = getUser()
  const navigate = useNavigate()
  const role = user?.role ?? ''

  const handleLogout = () => {
    clearAuth()
    navigate('/login')
  }

  return (
    <aside className="w-60 flex-shrink-0 bg-slate-900 flex flex-col h-screen">
      <div className="px-5 py-5 border-b border-slate-700/60">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-indigo-500 flex items-center justify-center">
            <span className="text-white font-bold text-sm">B</span>
          </div>
          <div>
            <div className="text-white font-semibold text-sm leading-none">BIVAULT</div>
            <div className="text-slate-400 text-xs mt-0.5">Accounting & POS</div>
          </div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto py-2 px-2">
        {SECTIONS.map(section => {
          const visibleItems = section.items.filter(item => item.roles.includes(role))
          if (visibleItems.length === 0) return null
          return (
            <div key={section.heading} className="mb-1">
              <div className="px-3 py-1.5 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                {section.heading}
              </div>
              <div className="space-y-0.5">
                {visibleItems.map(({ to, label, icon: ic }) => (
                  <NavLink
                    key={to}
                    to={to}
                    className={({ isActive }) =>
                      `flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
                        isActive
                          ? 'bg-indigo-600 text-white'
                          : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                      }`
                    }
                  >
                    {ic}
                    {label}
                  </NavLink>
                ))}
              </div>
            </div>
          )
        })}
      </nav>

      {user && (
        <div className="p-3 border-t border-slate-700/60">
          <div className="flex items-center gap-2 px-2 py-2 mb-1">
            <div className="w-8 h-8 rounded-full bg-slate-600 flex items-center justify-center flex-shrink-0">
              <span className="text-white text-xs font-semibold">
                {user.name.charAt(0).toUpperCase()}
              </span>
            </div>
            <div className="min-w-0">
              <div className="text-white text-sm font-medium truncate">{user.name}</div>
              <div className="flex items-center gap-1.5 mt-0.5">
                <span className={`w-1.5 h-1.5 rounded-full ${ROLE_BADGE[user.role] ?? 'bg-slate-500'}`} />
                <span className="text-slate-400 text-xs capitalize">{user.role.replace('_', ' ')}</span>
              </div>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 text-sm transition-colors"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
            </svg>
            Sign out
          </button>
        </div>
      )}
    </aside>
  )
}

import { useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { useWorkspace } from '../workspace/WorkspaceContext'
import { useDeals } from '../deals/DealContext'
import { Badge, Button, ErrorBanner } from '../components/ui'
import { AiAssistantDrawer } from '../components/AiAssistantPanel'
import { humanize } from '../lib/format'

interface NavItem {
  to: string
  code: string
  label: string
  hint: string
}

interface NavGroup {
  title: string
  items: NavItem[]
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: 'Terminal Analytics',
    items: [
      { to: '/', code: 'OVRV', label: 'Overview', hint: 'Executive M&A terminal snapshot' },
      { to: '/deals', code: 'DEAL', label: 'Deals', hint: 'Deal pipeline and assumptions' },
      { to: '/research', code: 'RSRCH', label: 'Research', hint: 'SEC filings, 3-statements, ratios & red flags' },
      { to: '/valuation', code: 'VALN', label: 'Valuation', hint: 'DCF, Comps, Reverse DCF & Football Field' },
      { to: '/merger', code: 'MRGR', label: 'Merger Model', hint: 'Editable consideration, PPA & Pro Forma' },
      { to: '/risk', code: 'RISK', label: 'Risk & MC', hint: 'Monte Carlo, Heatmap & Reverse Stress' },
      { to: '/lbo', code: 'LBO', label: 'LBO Sim', hint: 'Leveraged buyout & 2D sensitivity' },
    ],
  },
  {
    title: 'Execution & Portfolio',
    items: [
      { to: '/integration', code: 'PMI', label: 'Integration', hint: 'Milestones, synergies & value attribution' },
      { to: '/comparison', code: 'COMP', label: 'Comparison', hint: '18-metric matrix & weighted ranking' },
      { to: '/reports', code: 'REPT', label: 'Reports', hint: 'Live-formula Excel & IC Memo PDFs' },
    ],
  },
  {
    title: 'Governance',
    items: [
      { to: '/audit', code: 'AUDT', label: 'Audit', hint: 'Append-only log & model invariants' },
      { to: '/settings', code: 'SETT', label: 'Settings', hint: 'Workspace, engine status & provenance' },
    ],
  },
]

export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items)

function Brand() {
  return (
    <div className="flex items-center gap-2.5 border-b border-ink-700 bg-ink-950 px-3 py-3">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-sm bg-accent-500 font-mono text-[12px] font-bold text-ink-950">
        MA
      </div>
      <div className="min-w-0">
        <div className="truncate font-mono text-[11.5px] font-bold tracking-wider text-accent-400">
          M&amp;A INTEL OS
        </div>
        <div className="truncate font-mono text-[9px] uppercase tracking-[0.14em] text-ink-400">
          TERMINAL v2.0
        </div>
      </div>
    </div>
  )
}

function Sidebar() {
  return (
    <nav className="flex w-52 shrink-0 flex-col overflow-y-auto border-r border-ink-700 bg-ink-900">
      <Brand />
      <div className="flex-1 px-1.5 py-2">
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="mb-3">
            <div className="px-2 pb-1 font-mono text-[9px] font-semibold uppercase tracking-[0.15em] text-ink-500">
              {group.title}
            </div>
            <ul className="space-y-0.5">
              {group.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === '/'}
                    title={item.hint}
                    className={({ isActive }) =>
                      `flex items-center justify-between rounded-sm px-2 py-1.5 text-[12px] transition-colors ${
                        isActive
                          ? 'bg-accent-500/15 font-semibold text-accent-300 shadow-[inset_2px_0_0_0_var(--color-accent-500)]'
                          : 'text-ink-300 hover:bg-ink-800 hover:text-ink-100'
                      }`
                    }
                  >
                    <span className="truncate">{item.label}</span>
                    <span className="font-mono text-[9.5px] text-ink-500">{item.code}</span>
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-ink-700 bg-ink-950 px-3 py-2 font-mono text-[9.5px] leading-relaxed text-ink-500">
        ENGINE: DETERMINISTIC · AI: READ-ONLY
      </div>
    </nav>
  )
}

function Topbar({ aiOpen, onToggleAi }: { aiOpen: boolean; onToggleAi: () => void }) {
  const { user, logout } = useAuth()
  const { workspaces, current, select, create } = useWorkspace()
  const { deals, current: currentDeal, select: selectDeal } = useDeals()
  const navigate = useNavigate()
  const [cmd, setCmd] = useState('')

  function runCommand(e: React.FormEvent) {
    e.preventDefault()
    const raw = cmd.trim().toUpperCase()
    if (!raw) return
    const matchNav = NAV_ITEMS.find(
      (n) => n.code === raw || n.label.toUpperCase() === raw || raw.includes(n.code),
    )
    if (matchNav) {
      navigate(matchNav.to)
      setCmd('')
      return
    }
    const matchDeal = deals.find(
      (d) =>
        d.name.toUpperCase().includes(raw) ||
        d.acquirer_ticker.toUpperCase() === raw ||
        d.target_ticker.toUpperCase() === raw,
    )
    if (matchDeal) {
      selectDeal(matchDeal.id)
      setCmd('')
    }
  }

  return (
    <header className="shrink-0 border-b border-ink-700 bg-ink-900">
      <div className="flex h-11 items-center justify-between gap-3 px-3">
        <div className="flex items-center gap-2.5">
          <form onSubmit={runCommand} className="flex items-center">
            <span className="rounded-l-sm border border-r-0 border-ink-600 bg-ink-950 px-2 py-1 font-mono text-[11px] font-bold text-accent-500">
              &gt;
            </span>
            <input
              value={cmd}
              onChange={(e) => setCmd(e.target.value)}
              placeholder="CMD: OVRV, RSRCH, VALN, MRGR, LBO, RISK <GO>"
              className="w-72 rounded-r-sm border border-ink-600 bg-ink-950 px-2 py-1 font-mono text-[11px] text-accent-300 placeholder:text-ink-500 focus:border-accent-500 focus:outline-none"
            />
          </form>

          <label className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wide text-ink-500">
            WS
            <select
              value={current?.id ?? ''}
              onChange={(e) => select(e.target.value)}
              className="max-w-44 rounded-sm border border-ink-600 bg-ink-950 px-2 py-1 font-mono text-[11px] normal-case text-ink-100 focus:border-accent-500 focus:outline-none"
            >
              {workspaces.length === 0 && <option value="">No workspaces</option>}
              {workspaces.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </label>
          <Button
            size="sm"
            variant="ghost"
            title="Create a new workspace"
            onClick={() => {
              const name = window.prompt('Workspace name')
              if (!name) return
              void create(name.trim(), '', 'USD')
            }}
          >
            + WS
          </Button>
          {current && <Badge tone="teal">{current.currency}</Badge>}
        </div>

        <div className="flex items-center gap-2">
          <Button size="sm" variant={aiOpen ? 'primary' : 'secondary'} onClick={onToggleAi}>
            AI RESEARCH &lt;GO&gt;
          </Button>
          <span className="hidden font-mono text-[10.5px] text-ink-400 md:inline">{user?.email}</span>
          <Button size="sm" variant="ghost" onClick={logout}>
            LOGOUT
          </Button>
        </div>
      </div>

      {/* Live Bloomberg-style deal ticker strip */}
      <div className="flex flex-wrap items-center gap-4 border-t border-ink-700/80 bg-ink-950 px-3 py-1 font-mono text-[10.5px]">
        <span className="text-accent-400">
          ACTIVE DEAL:{' '}
          <span className="text-ink-100">
            {currentDeal
              ? `${currentDeal.name} [${currentDeal.acquirer_ticker || '—'} → ${currentDeal.target_ticker || '—'}]`
              : 'NONE SELECTED'}
          </span>
        </span>
        {currentDeal && (
          <>
            <span className="text-ink-400">
              MODE: <span className="text-teal-400">{currentDeal.mode.toUpperCase()}</span>
            </span>
            <span className="text-ink-400">
              STAGE: <span className="text-ink-200">{currentDeal.stage.toUpperCase()}</span>
            </span>
          </>
        )}
        <span className="ml-auto hidden text-ink-500 lg:inline">
          PIPELINE: <span className="text-ink-200">{deals.length}</span> DEAL(S) · SEC EDGAR OFFLINE FIXTURES READY
        </span>
      </div>
    </header>
  )
}

function usePageTitle(): string {
  const { pathname } = useLocation()
  const match = NAV_ITEMS.find((n) => (n.to === '/' ? pathname === '/' : pathname.startsWith(n.to)))
  return match ? `${match.code} — ${match.label}` : humanize(pathname.split('/')[1] ?? '')
}

export function Shell() {
  const { error } = useWorkspace()
  const title = usePageTitle()
  const [aiOpen, setAiOpen] = useState(false)

  return (
    <div className="flex h-full overflow-hidden bg-ink-950">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar aiOpen={aiOpen} onToggleAi={() => setAiOpen((v) => !v)} />
        <div className="flex min-h-0 flex-1 overflow-hidden">
          <main className="flex-1 overflow-y-auto">
            <div className="mx-auto max-w-[1600px] px-4 py-4">
              {error && <div className="mb-3"><ErrorBanner message={error} /></div>}
              <Outlet />
            </div>
          </main>
          <AiAssistantDrawer open={aiOpen} onClose={() => setAiOpen(false)} />
        </div>
        <footer className="flex shrink-0 items-center justify-between border-t border-ink-700 bg-ink-900 px-3 py-1 font-mono text-[10px] text-ink-500">
          <span>
            <span className="text-accent-400">{title}</span> · Deterministic Python Engine · AI commentary is read-only
          </span>
          <span>M&amp;A INTELLIGENCE OS</span>
        </footer>
      </div>
    </div>
  )
}

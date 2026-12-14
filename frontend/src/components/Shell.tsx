// The app frame: ambient backdrop, the current screen, and the floating tab bar.

import type { ReactNode } from 'react'
import { NavLink, Outlet } from 'react-router'

import { ReviewCountProvider, useReviewCount } from '../lib/reviewCount'
import { Icon, type IconName } from './Icon'

const TABS: { to: string; label: string; icon: IconName }[] = [
  { to: '/', label: 'Home', icon: 'home' },
  { to: '/transactions', label: 'Activity', icon: 'list' },
  { to: '/add', label: 'Add', icon: 'add' },
  { to: '/review', label: 'Review', icon: 'review' },
  { to: '/insights', label: 'Insights', icon: 'chart' },
]

function TabBar() {
  const { count } = useReviewCount()
  return (
    <nav
      aria-label="Primary"
      className="fixed left-1/2 z-40 w-[calc(100%-32px)] max-w-[448px] -translate-x-1/2 rounded-full border border-dark-on-surface/15 bg-dark-surface-container-high/60 px-gutter-sm py-gutter-xs shadow-[inset_0_1px_0_0_rgba(255,255,255,0.2),0_12px_32px_-6px_rgba(0,0,0,0.55)] backdrop-blur-2xl backdrop-saturate-150"
      style={{ bottom: 'calc(env(safe-area-inset-bottom) + 12px)' }}
    >
      <div className="grid grid-cols-5 items-center">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.to === '/'}
            className={({ isActive }) =>
              `relative flex min-h-[48px] flex-col items-center justify-center gap-0.5 rounded-full py-1.5 transition-colors duration-state-change active:scale-[0.97] ${isActive ? 'bg-dark-primary/15 text-dark-primary' : 'text-dark-on-surface-variant hover:text-dark-on-surface'}`
            }
          >
            {({ isActive }) => (
              <>
                <Icon name={tab.icon} filled={isActive} className="h-6 w-6" />
                <span className="font-label text-label-sm">{tab.label}</span>
                {tab.to === '/review' && count ? (
                  <span
                    className="absolute right-[18%] top-0.5 min-w-[18px] rounded-full bg-dark-tertiary px-1 text-center font-label text-label-sm text-dark-on-tertiary tabular-nums"
                    aria-label={`${count} waiting for review`}
                  >
                    {count > 99 ? '99+' : count}
                  </span>
                ) : null}
              </>
            )}
          </NavLink>
        ))}
      </div>
    </nav>
  )
}

export function Shell() {
  return (
    <ReviewCountProvider>
      <div className="relative mx-auto flex min-h-[100dvh] max-w-[480px] flex-col overflow-x-hidden pb-28">
        <div
          aria-hidden="true"
          className="pointer-events-none fixed inset-0 z-0 mx-auto max-w-[480px] overflow-hidden"
        >
          <div className="absolute -left-16 -top-20 h-72 w-72 rounded-full bg-dark-primary/15 blur-3xl" />
          <div className="absolute -right-20 top-64 h-64 w-64 rounded-full bg-dark-secondary-container/25 blur-3xl" />
        </div>
        <Outlet />
      </div>
      <TabBar />
    </ReviewCountProvider>
  )
}

/** Screen header row (title on the left, optional action on the right). */
export function ScreenHeader({ children }: { children: ReactNode }) {
  return (
    <header className="relative z-10 flex items-center justify-between gap-gutter-md px-page-margin pb-gutter-md pt-gutter-xl">
      {children}
    </header>
  )
}

export function ScreenMain({ children }: { children: ReactNode }) {
  return (
    <main className="relative z-10 flex flex-1 flex-col gap-gutter-xl px-page-margin">{children}</main>
  )
}

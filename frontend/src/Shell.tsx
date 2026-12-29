// The frame every page shares: one navigation bar, the page, and how errors are shown.

import type { ReactNode } from 'react'

import { Feedback } from './Feedback'

const PAGE_NAME = { home: 'Home', company: 'Dependencies', carriers: 'Carriers', assistants: 'Connect an AI assistant' }
export type PageName = 'home' | 'company' | 'carriers' | 'assistants'

/** The company someone works in, remembered by this browser. Empty: maps not filed under one. */
export const savedCompany = (): string | null => window.localStorage?.getItem('vsm.company') ?? null
export const rememberCompany = (name: string) => window.localStorage?.setItem('vsm.company', name)

const links = (): { page: PageName; href: string; label: string }[] => [
  { page: 'home', href: '#/', label: 'Home' },
  // These two need a company, so they appear once there is one.
  ...(savedCompany() === null ? [] : [
    { page: 'company' as const, href: companyHref(savedCompany()), label: 'Dependencies' },
    { page: 'carriers' as const, href: carriersHref(savedCompany()!), label: 'Carriers' },
  ]),
  { page: 'assistants', href: '#/assistants', label: 'Connect an AI assistant' },
]

export function Shell({ at, wide, children }: { at: PageName; wide?: boolean; children: ReactNode }) {
  return (
    <div className="shell">
      <header className="nav">
        <a className="wordmark" href="#/">Value stream maps</a>
        <nav aria-label="Main">
          {links().map((l) => (
            <a key={l.page} href={l.href} aria-current={at === l.page ? 'page' : undefined}>{l.label}</a>
          ))}
        </nav>
        <Feedback page={PAGE_NAME[at]} />
      </header>
      <main className={`page ${wide ? 'wide' : ''}`}>{children}</main>
    </div>
  )
}

export function Problems({ problems, lead, onDismiss }: { problems: string[]; lead?: string; onDismiss: () => void }) {
  if (problems.length === 0) return null
  return (
    <div className="problems" role="alert">
      <strong>{lead ?? 'That did not work.'}</strong>
      <ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul>
      <button className="link" onClick={onDismiss}>Dismiss</button>
    </div>
  )
}

export function FolderIcon() {
  return (
    <svg className="folder-icon" viewBox="0 0 20 16" width="20" height="16" aria-hidden="true">
      <path d="M1.5 3.2c0-.9.7-1.7 1.7-1.7h4l1.9 2.2h7.7c1 0 1.7.8 1.7 1.7v7.4c0 .9-.7 1.7-1.7 1.7H3.2c-1 0-1.7-.8-1.7-1.7z"
        fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  )
}

/** The address of the carriers of one company. */
export const carriersHref = (organization: string) => `#/carriers/${encodeURIComponent(organization || '-')}`

/** The address of one company's home page. */
export const homeHref = (organization: string) => `#/c/${encodeURIComponent(organization || '-')}`

/** The address of one company's view. '-' stands for maps not filed under a company. */
export function companyHref(organization?: string | null): string {
  return organization === undefined || organization === null ? '#/company' : `#/company/${encodeURIComponent(organization || '-')}`
}

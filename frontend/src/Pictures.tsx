// Small pictures for the slides. A picture is decoration chosen from the kind of step and the
// words in its name. It says nothing about the data, and the name is always written beside it.

import type { ReactNode } from 'react'

import type { StepKind } from './api'

const DRAWN = {
  truck: <><path d="M2 6.5h11.5v10H2zM13.5 10h4l3.5 3.5v3h-7.5z" /><circle cx="6.5" cy="17.5" r="2" /><circle cx="17" cy="17.5" r="2" /></>,
  cold: <><path d="M12 2.5v19M3.8 7.2l16.4 9.6M20.2 7.2 3.8 16.8" /><path d="m9.5 4.2 2.5 2.3 2.5-2.3M9.5 19.8l2.5-2.3 2.5 2.3M4 10.4l3.2-1.2-.6-3.4M20 13.6l-3.2 1.2.6 3.4M20 10.4l-3.2-1.2.6-3.4M4 13.6l3.2 1.2-.6 3.4" /></>,
  cut: <><circle cx="6" cy="6.5" r="2.8" /><circle cx="6" cy="17.5" r="2.8" /><path d="M8.4 8 21 17.5M8.4 16 21 6.5" /></>,
  box: <><path d="m12 2.5 8.5 4.6v9.8L12 21.5l-8.5-4.6V7.1z" /><path d="M3.5 7.1 12 11.8l8.5-4.7M12 11.8v9.7M7.6 4.9l8.6 4.7" /></>,
  check: <><path d="M8 4H5v17h14V4h-3" /><path d="M8 2.5h8v3.5H8zM8.5 13.5l2.5 2.5 4.5-5" /></>,
  shelves: <><path d="M2.5 21V8.5L12 3l9.5 5.5V21" /><path d="M6.5 21v-9h11v9M6.5 16.5h11M12 16.5V21" /></>,
  wait: <><path d="M6 2.5h12M6 21.5h12M7 2.5c0 5 5 6 5 9.5s-5 4.5-5 9.500M17 2.500c0 5-5 6-5 9.500s5 4.5 5 9.5" /><path d="M9.5 19.500h5" /></>,
  paper: <><path d="M5.5 2.500h9l4 4v15h-13z" /><path d="M14.5 2.500v4h4M8.5 11h7M8.5 14.500h7M8.5 18h4" /></>,
  work: <><circle cx="12" cy="12" r="3" /><path d="M12 2.500v3.500M12 18v3.500M2.5 12H6M18 12h3.500M5.3 5.300l2.5 2.500M16.2 16.200l2.5 2.500M18.7 5.300l-2.5 2.500M7.8 16.200l-2.5 2.5" /><circle cx="12" cy="12" r="6.5" /></>,
  start: <><path d="M3 21V10l6-4v4l6-4v4l6-4v15z" /><path d="M7.5 21v-5h3v5M14.5 15.500h2.5" /></>,
  people: <><circle cx="9" cy="7.5" r="3.5" /><path d="M2.5 20.500c0-4 2.5-6.5 6.5-6.500s6.5 2.5 6.5 6.5" /><path d="M15.5 4.300a3.5 3.5 0 0 1 0 6.400M17.5 14.300c2.5.8 4 3 4 6.2" /></>,
  lock: <><rect x="4.5" y="10.5" width="15" height="11" rx="1.5" /><path d="M8 10.500V7a4 4 0 0 1 8 0v3.500M12 14.500v3" /></>,
  open: <><rect x="4.5" y="10.5" width="15" height="11" rx="1.5" /><path d="M8 10.500V7a4 4 0 0 1 7.7-1.500M12 14.500v3" /></>,
  ask: <><circle cx="12" cy="12" r="9.5" /><path d="M9 9.3a3 3 0 1 1 4.4 2.7c-.9.5-1.4 1-1.4 2M12 17v.2" /></>,
  clock: <><circle cx="12" cy="12" r="9.5" /><path d="M12 6v6l4 2.5" /></>,
  measure: <><path d="M2.5 15.5 15.5 2.500l6 6-13 13z" /><path d="m6.5 11.5 2.5 2.500M9.5 8.500l1.8 1.800M12.5 5.5 15 8" /></>,
} satisfies Record<string, ReactNode>
export type PictureName = keyof typeof DRAWN

/** The three kinds of time, always with the same picture and words. */
export const PART: Record<'stays' | 'asks' | 'value' | 'open', { picture: PictureName; says: string }> = {
  stays: { picture: 'lock', says: 'has to stay' },
  asks: { picture: 'ask', says: 'still to settle' },
  value: { picture: 'people', says: 'adds value' },
  open: { picture: 'open', says: 'can change' },
}

const WORDS: [RegExp, PictureName][] = [
  [/cool|freez|refriger/i, 'cold'],
  [/\b(cure|curing|rest|dry|ripen|mature)\b/i, 'wait'],
  [/\b(cut|slic|trim|saw)/i, 'cut'],
  [/truck|deliver|transport|transfer|ship|dispatch/i, 'truck'],
  [/inspect|clear|verif|check|test|approv|audit/i, 'check'],
  [/pack|pick|load|box/i, 'box'],
  [/order|invoice|enter|plan|schedul|document|quote/i, 'paper'],
]

export function pictureFor(name: string, kind: StepKind | null): PictureName {
  if (kind === 'Transport') return 'truck'
  if (kind === 'Stock') return /wait|queue/i.test(name) ? 'wait' : 'shelves'
  return WORDS.find(([words]) => words.test(name))?.[1] ?? 'work'
}

export function Picture({ name }: { name: PictureName }) {
  return <svg className="picture" viewBox="0 0 24 24" aria-hidden="true">{DRAWN[name]}</svg>
}

// The background. The whole interface takes its colours from it (index.css, "paper"): the map, its
// lines and boxes, the bars and the panels. A choice of this browser, not map data.

export const PAPERS = [
  { id: 'white', name: 'White' },
  { id: 'cream', name: 'Cream' },
  { id: 'gray', name: 'Gray' },
  { id: 'dark', name: 'Dark' },
] as const
export type Paper = (typeof PAPERS)[number]['id']

export function savedPaper(): Paper {
  const saved = window.localStorage?.getItem('vsm.paper')
  return PAPERS.find((p) => p.id === saved)?.id ?? 'white'
}

export function applyPaper(paper: Paper) {
  document.documentElement.dataset.paper = paper
  window.localStorage?.setItem('vsm.paper', paper)
}

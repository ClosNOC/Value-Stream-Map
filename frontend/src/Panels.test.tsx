import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { AnalysisView, MetricResult } from './api'
import { Dashboard, Issues } from './Panels'

const metric = (id: string, label: string, tag: string, display: string): MetricResult => ({
  id, label, tag, citation: tag === 'F' ? '[FIG 1.2, FIG 1.4]' : null, spec: 'MetricDictionary.md',
  state: 'value', display, value: 1, kind: 'Calculated',
})

const analysis = {
  engine_version: '0.1.0', calendar: {}, structure: 'serial', rework_present: false,
  source_metrics: [metric('TOTAL_LT', 'Total lead time', 'F', '12 days'), metric('ACTIVITY_RATIO', 'Activity ratio', 'F', '3.5%')],
  extension_metrics: [metric('TOTAL_QUEUED_ITEMS', 'Total queued items', 'X', '56 item')],
  activity_metrics: [], activity_values: [], issues: [],
} as unknown as AnalysisView

describe('Dashboard', () => {
  it('AC-A12 shows source metrics and project extensions under separate headings', () => {
    render(<Dashboard analysis={analysis} onExplain={() => {}} />)
    const source = within(screen.getByTestId('source-metrics'))
    expect(source.getByText('12 days')).toBeInTheDocument()
    expect(source.queryByText('56 item')).toBeNull()
    expect(within(screen.getByTestId('extension-metrics')).getByText('56 item')).toBeInTheDocument()
    expect(screen.getByText('Also worth knowing')).toBeInTheDocument()
  })
  it('AC-A12 never labels the activity ratio as a value-added ratio', () => {
    const { container } = render(<Dashboard analysis={analysis} onExplain={() => {}} />)
    expect(container.textContent?.toLowerCase()).not.toContain('value-added')
  })
  it('AC-V6 shows the display string the server sent, unchanged', () => {
    render(<Dashboard analysis={analysis} onExplain={() => {}} />)
    expect(screen.getByTestId('metric-ACTIVITY_RATIO')).toHaveTextContent('3.5%')
  })
})

describe('Issues', () => {
  it('AC-I1 lists each issue with severity, message and its source citation', () => {
    render(<Issues readOnly={false} onSelect={() => {}} onAcknowledge={() => {}} issues={[{
      rule_id: 'S3', title: '', severity: 'warning', tag: 'S', citation: '[CH2 p.7]', spec: '',
      message: "'Order entry' does not read as verb plus noun", entity_ids: ['p1'], acknowledgement: null,
    }]} />)
    const item = screen.getByTestId('issue')
    expect(item).toHaveTextContent('Worth checking')
    expect(item).toHaveTextContent('Order entry')
    expect(item).toHaveTextContent('From the book · CH2 p.7')
  })
})

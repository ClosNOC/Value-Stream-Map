// Reading a file the person picked, and saving one to their downloads.

import { ApiError, api } from './api'

export function saveFile(name: string, text: string, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url; a.download = name; a.click()
  URL.revokeObjectURL(url)
}

/** Brings in a map or a company file. `versionId` is set when it was one map. */
export async function bringIn(file: File): Promise<{ versionId?: string; notes: string[] }> {
  let document: unknown
  try { document = JSON.parse(await file.text()) } catch {
    throw new ApiError(422, ['That file could not be read. Choose a map or company file saved from this tool.'])
  }
  if ((document as { format?: string } | null)?.format === 'vsm-company') return { notes: (await api.importCompany(document)).notes }
  return { versionId: (await api.importDocument(document)).version_id, notes: [] }
}

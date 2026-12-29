import { useEffect, useState } from 'react'

import { Archive } from './Archive'
import { Assistants } from './Assistants'
import { Carriers } from './Carriers'
import { Company } from './Company'
import { Home } from './Home'
import { NewMap } from './NewMap'
import { companyHref } from './Shell'
import { Workspace } from './Workspace'

interface Route { page: 'home' | 'archive' | 'companies' | 'new' | 'carriers' | 'company' | 'assistants' | 'version'; versionId?: string; entity?: string; organization?: string }

function route(): Route {
  const hash = window.location.hash
  if (hash === '#/company') return { page: 'company' }
  if (hash.startsWith('#/company/')) return { page: 'company', organization: decodeURIComponent(hash.slice('#/company/'.length)) }
  if (hash === '#/companies') return { page: 'companies' }
  if (hash === '#/archive') return { page: 'archive' }
  if (hash === '#/new') return { page: 'new' }
  if (hash.startsWith('#/carriers/')) {
    const name = decodeURIComponent(hash.slice('#/carriers/'.length))
    return { page: 'carriers', organization: name === '-' ? '' : name }
  }
  if (hash.startsWith('#/c/')) {
    const name = decodeURIComponent(hash.slice('#/c/'.length))
    return { page: 'home', organization: name === '-' ? '' : name }
  }
  if (hash === '#/assistants') return { page: 'assistants' }
  const match = hash.match(/^#\/v\/([0-9a-f]+)(?:\/(.+))?$/)
  return match ? { page: 'version', versionId: match[1], entity: match[2] && decodeURIComponent(match[2]) } : { page: 'home' }
}

export default function App() {
  const [at, setAt] = useState<Route>(route)
  useEffect(() => {
    const onHash = () => setAt(route())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const goVersion = (id: string, entity?: string) => {
    window.location.hash = `#/v/${id}${entity ? `/${encodeURIComponent(entity)}` : ''}`
  }
  const goHome = () => { window.location.hash = '#/' }
  const goCompany = (organization?: string | null) => { window.location.hash = companyHref(organization) }
  if (at.page === 'assistants') return <Assistants />
  if (at.page === 'company') return <Company key={at.organization ?? ''} organization={at.organization} open={goVersion} />
  if (at.page === 'version') {
    return <Workspace versionId={at.versionId!} initialEntity={at.entity} goHome={goHome} goCompany={goCompany} goVersion={goVersion} />
  }
  if (at.page === 'carriers') return <Carriers key={at.organization} organization={at.organization!} />
  if (at.page === 'archive') return <Archive open={goVersion} />
  if (at.page === 'new') return <NewMap open={goVersion} />
  return <Home key={`${at.page}|${at.organization}`} choose={at.page === 'companies'} organization={at.organization} open={goVersion} />
}

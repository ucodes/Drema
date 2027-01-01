import { useEffect, useState } from 'react'

export type Route = 'sleep' | 'stats' | 'care' | 'dev' | 'album' | 'mom' | 'settings' | 'features' | 'past' | 'admin'
const ROUTES: Route[] = ['sleep', 'stats', 'care', 'dev', 'album', 'mom', 'settings', 'features', 'past', 'admin']

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, '').split(/[/?]/)[0] as Route
  return ROUTES.includes(h) ? h : 'sleep'
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(parse())
  useEffect(() => {
    const on = () => {
      setRoute(parse())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return route
}

export function go(route: Route): void {
  window.location.hash = `#/${route}`
}

import { go, Route } from '../lib/router'

const ITEMS: { route: Route; label: string; ico: string }[] = [
  { route: 'sleep', label: 'Сон', ico: '🌙' },
  { route: 'stats', label: 'Статистика', ico: '📊' },
  { route: 'care', label: 'Уход', ico: '🍼' },
  { route: 'dev', label: 'Развитие', ico: '🌱' },
  { route: 'album', label: 'Альбом', ico: '📔' },
  { route: 'mom', label: 'Для мамы', ico: '💛' },
]

export default function BottomNav({ route }: { route: Route }) {
  return (
    <nav className="nav">
      <div className="nav-inner">
        {ITEMS.map((it) => (
          <button key={it.route} className={route === it.route ? 'active' : ''} onClick={() => go(it.route)}>
            <span className="ico">{it.ico}</span>
            {it.label}
          </button>
        ))}
      </div>
    </nav>
  )
}

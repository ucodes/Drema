import { useState } from 'react'
import { dur, GENDER_VERB, hm, minutesSince } from '../lib/format'
import { go } from '../lib/router'
import { useApp } from '../lib/store'
import type { Child, Home } from '../lib/types'
import Avatar from './Avatar'
import PaySheet from './PaySheet'

export function liveStatus(home: Home | null, child: Child, now: number): string {
  if (!home) return ''
  const st = home.status
  const name = child.name || 'Малыш'
  const m = minutesSince(st.since, now)
  switch (st.state) {
    case 'sleeping':
      return `🌙 ${st.kind === 'night' ? 'Ночной сон' : 'Спит'} уже ${dur(m)}`
    case 'night_waking':
      return `🌗 ${GENDER_VERB.wokeNight(child.gender)} ночью — уже ${dur(m)}`
    case 'settling':
      return `🧸 Укладываем уже ${dur(m)}`
    case 'awake': {
      let s = `☀️ Бодрствует ${dur(m)}`
      if (home.suggestion) s += ` · ${home.suggestion.is_night ? 'на ночь' : 'спать'} ~в ${hm(home.suggestion.at, child.timezone)}`
      return s
    }
    default:
      return `Отметьте сон ${name === 'Малыш' ? 'малыша' : ''} — и я начну считать`
  }
}

export default function Header() {
  const { me, child, home, now, switchChild } = useApp()
  const [pay, setPay] = useState(false)
  if (!me || !child) return null
  const sub = me.subscription
  const isCreator = child.role === 'creator'
  const daysLeft = home ? home.days_left : sub.days_left
  const awake = home ? home.day.awake_min + (home.status.state === 'awake' ? 0 : 0) : 0
  const expected = home?.day.expected_awake_min || 0
  const pct = expected ? Math.min(100, (awake / expected) * 100) : 0

  return (
    <header className="header">
      <div className="header-row">
        <button onClick={() => go('settings')} aria-label="Настройки">
          <Avatar child={child} />
        </button>
        <div className="header-main">
          <div className="header-name">
            {me.children.length > 1 ? (
              <select value={child.id} onChange={(e) => switchChild(Number(e.target.value))}>
                {me.children.map((c) => (
                  <option key={c.id} value={c.id}>{c.name || 'Малыш'}</option>
                ))}
              </select>
            ) : (
              <span>{child.name || 'Малыш'}</span>
            )}
          </div>
          <div className="header-age">{child.age_text}</div>
          <div className="header-status">{liveStatus(home, child, now)}</div>
        </div>
        <div className="sub-badge">
          {!home?.premium ? <span>без подписки</span> : daysLeft === null ? <span>бессрочно</span> : <span>ещё {daysLeft} дн.</span>}
          {isCreator && !sub.unlimited && <button onClick={() => setPay(true)}>Продлить</button>}
        </div>
      </div>
      {home?.day.day_wake && (
        <div className="strip">
          за день <b>{dur(home.day.awake_min)}</b> из ~{dur(expected)}
          {home.day.remaining_min > 0 ? <> · выгулять ещё <b>~{dur(home.day.remaining_min)}</b></> : <> · день выгулян ✓</>}
          <div className="progress"><div style={{ width: `${pct}%` }} /></div>
        </div>
      )}
      {pay && <PaySheet onClose={() => setPay(false)} />}
    </header>
  )
}

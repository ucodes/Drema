import { Fragment, useEffect, useState } from 'react'
import PastFeedingSheet from '../components/PastFeedingSheet'
import { Paywall } from '../components/PaySheet'
import Sheet from '../components/Sheet'
import { api, isPremiumError } from '../lib/api'
import { CARE_ICON, CARE_LABEL, dur, hm, minutesSince, todayIn } from '../lib/format'
import { useApp } from '../lib/store'
import { confirmDialog, haptic } from '../lib/telegram'
import type { CareRec } from '../lib/types'

interface CareData {
  events: CareRec[]
  summary: { feeds: number; bottle_ml: number; solids: number; diapers_wet: number; diapers_dirty: number; walk_min: number;
    baths: number; last_feed_at: string | null; next_breast: string }
}

export default function CarePage() {
  const { child, now, toast, refresh: refreshHome } = useApp()
  const [data, setData] = useState<CareData | null>(null)
  const [premium, setPremium] = useState(true)
  const [err, setErr] = useState<string | null>(null)
  const [ask, setAsk] = useState<'bottle' | 'solid' | null>(null)
  const [past, setPast] = useState(false)

  const load = async () => {
    if (!child) return
    try {
      setData(await api<CareData>(`/children/${child.id}/care?days=2`))
    } catch (e) {
      if (isPremiumError(e)) setPremium(false)
      else setErr((e as Error).message)
    }
  }
  useEffect(() => { load() }, [child?.id])
  if (!child) return null
  if (!premium) return <Paywall what="Уход" />
  if (!data) return <div className="empty">{err ? `Не удалось загрузить: ${err}` : 'Загружаем…'}</div>
  const tz = child.timezone
  const running = data.events.filter((e) => e.end === null && ['breast_left', 'breast_right', 'walk'].includes(e.type))

  const add = async (type: string, extra: Record<string, unknown> = {}) => {
    try {
      await api(`/children/${child.id}/care`, { body: { type, ...extra } })
      haptic('success')
      toast(`${CARE_ICON[type]} ${CARE_LABEL[type]} — записала`)
      await load()
      refreshHome()
    } catch (e) {
      toast((e as Error).message)
    }
  }
  const stop = async (id: number) => {
    await api(`/children/${child.id}/care/${id}/stop`, { body: {} })
    haptic('success')
    await load()
  }
  const remove = async (id: number) => {
    if (!(await confirmDialog('Удалить запись?'))) return
    await api(`/children/${child.id}/care/${id}`, { method: 'DELETE' })
    await load()
  }

  const s = data.summary
  const today = todayIn(tz)
  const isPast = (e: CareRec) => todayIn(tz, new Date(e.start)) !== today // загружаем два дня
  return (
    <div>
      {running.map((r) => (
        <div key={r.id} className="banner">
          <span style={{ fontSize: 28 }}>{CARE_ICON[r.type]}</span>
          <div className="text"><b>{CARE_LABEL[r.type]}</b><div className="small">идёт {dur(minutesSince(r.start, now))} · с {hm(r.start, tz)}</div></div>
          <button className="btn primary" onClick={() => stop(r.id)}>Стоп</button>
        </div>
      ))}

      <div className="card">
        <h3>Кормление {s.last_feed_at && <small>последнее в {hm(s.last_feed_at, tz)}, {dur(minutesSince(s.last_feed_at, now))} назад</small>}</h3>
        <div className="grid2">
          <button className="btn" onClick={() => add('breast_left', { timer: true })}>🤱 Левая {s.next_breast === 'breast_left' && <span className="pill">следующая</span>}</button>
          <button className="btn" onClick={() => add('breast_right', { timer: true })}>🤱 Правая {s.next_breast === 'breast_right' && <span className="pill">следующая</span>}</button>
          <button className="btn" onClick={() => setAsk('bottle')}>🍼 Бутылочка</button>
          <button className="btn" onClick={() => setAsk('solid')}>🥣 Прикорм</button>
        </div>
        <button className="btn ghost block" style={{ marginTop: 10 }} onClick={() => setPast(true)}>🕘 Добавить прошлое кормление</button>
      </div>

      <div className="card">
        <h3>Подгузник</h3>
        <div className="grid2">
          <button className="btn" onClick={() => add('diaper_wet')}>💧 Мокрый</button>
          <button className="btn" onClick={() => add('diaper_dirty')}>💩 Грязный</button>
        </div>
      </div>

      <div className="card">
        <h3>Прогулка и купание</h3>
        <div className="grid2">
          <button className="btn" onClick={() => add('walk', { timer: true })}>🌳 Прогулка</button>
          <button className="btn" onClick={() => add('bath')}>🛁 Купание</button>
        </div>
      </div>

      <div className="card">
        <h3>Сегодня</h3>
        <div className="grid4">
          <div className="stat"><div className="label">Кормлений</div><div className="value">{s.feeds}</div></div>
          <div className="stat"><div className="label">Мокрых</div><div className="value">{s.diapers_wet}</div></div>
          <div className="stat"><div className="label">Грязных</div><div className="value">{s.diapers_dirty}</div></div>
          <div className="stat"><div className="label">Прогулка</div><div className="value">{dur(s.walk_min, true)}</div></div>
        </div>
        {s.bottle_ml > 0 && <p className="small muted">Из бутылочки: {s.bottle_ml} мл</p>}
      </div>

      <div className="card">
        <h3>Лента</h3>
        {data.events.length === 0 && <div className="empty small">Пока нет записей</div>}
        {data.events.map((e, i) => (
          <Fragment key={e.id}>
          {isPast(e) && (i === 0 || !isPast(data.events[i - 1])) && <div className="small muted" style={{ marginTop: 12 }}>Вчера</div>}
          <div className="feed-item">
            <div className="feed-time">{hm(e.start, tz)}</div>
            <div className="feed-ico">{CARE_ICON[e.type]}</div>
            <div style={{ flex: 1 }}>
              <div>{CARE_LABEL[e.type]}{e.amount_ml ? ` · ${e.amount_ml} мл` : ''}{(e.data as any)?.food ? ` · ${(e.data as any).food}` : ''}</div>
              {e.end && <div className="small muted">{dur((new Date(e.end).getTime() - new Date(e.start).getTime()) / 60000)}</div>}
            </div>
            <button className="muted" onClick={() => remove(e.id)}>✕</button>
          </div>
          </Fragment>
        ))}
      </div>

      {past && <PastFeedingSheet child={child} onClose={() => setPast(false)} onSaved={async () => { setPast(false); await load(); refreshHome() }} />}
      {ask && <AskSheet kind={ask} onClose={() => setAsk(null)} onSubmit={async (v) => {
        setAsk(null)
        if (ask === 'bottle') await add('bottle', { amount_ml: Number(v.amount) || null })
        else await add('solid', { data: { food: v.food, grams: Number(v.amount) || null } })
      }} />}
    </div>
  )
}

function AskSheet({ kind, onClose, onSubmit }: { kind: 'bottle' | 'solid'; onClose: () => void; onSubmit: (v: { amount: string; food: string }) => void }) {
  const [amount, setAmount] = useState(kind === 'bottle' ? '120' : '')
  const [food, setFood] = useState('')
  return (
    <Sheet title={kind === 'bottle' ? '🍼 Бутылочка' : '🥣 Прикорм'} onClose={onClose}>
      <div className="stack">
        {kind === 'solid' && <input placeholder="Что ели (кабачок, каша…)" value={food} onChange={(e) => setFood(e.target.value)} />}
        <input type="number" inputMode="numeric" placeholder={kind === 'bottle' ? 'мл' : 'грамм'} value={amount} onChange={(e) => setAmount(e.target.value)} />
        <button className="btn primary block" onClick={() => onSubmit({ amount, food })}>Записать</button>
      </div>
    </Sheet>
  )
}

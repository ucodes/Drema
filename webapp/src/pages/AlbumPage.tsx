import { useEffect, useState } from 'react'
import { Paywall } from '../components/PaySheet'
import PhotoAlbum from '../components/PhotoAlbum'
import { api, isPremiumError } from '../lib/api'
import { dateLabel, monthLabel, todayIn } from '../lib/format'
import { useApp } from '../lib/store'
import { confirmDialog } from '../lib/telegram'

const SPECIAL: Record<string, string> = { sick: '🤒 болел', teeth: '🦷 зубки', trip: '🧳 поездка', vaccine: '💉 прививка', leap: '🌱 скачок' }

export default function AlbumPage() {
  const { child, toast } = useApp()
  const [notes, setNotes] = useState<any[]>([])
  const [text, setText] = useState('')
  const [milestone, setMilestone] = useState(false)
  const [month, setMonth] = useState('')
  const [journal, setJournal] = useState<any>(null)
  const [premium, setPremium] = useState(true)

  const load = async () => {
    if (!child) return
    setNotes(await api(`/children/${child.id}/notes`))
  }
  useEffect(() => {
    if (!child) return
    setMonth(todayIn(child.timezone).slice(0, 7))
    load().catch(() => null)
  }, [child?.id])
  useEffect(() => {
    if (child && month) api(`/children/${child.id}/journal?month=${month}`).then(setJournal).catch(() => setJournal(null))
  }, [child?.id, month])
  if (!child) return null
  if (!premium) return <Paywall what="Альбом" />

  const add = async () => {
    if (!text.trim()) return
    try {
      await api(`/children/${child.id}/notes`, { body: { date: todayIn(child.timezone), text, kind: milestone ? 'milestone' : 'note' } })
      setText('')
      setMilestone(false)
      toast('Сохранила в альбом 💛')
      await load()
    } catch (e) {
      if (isPremiumError(e)) setPremium(false)
      else toast((e as Error).message)
    }
  }
  const remove = async (id: number) => {
    if (!(await confirmDialog('Удалить заметку?'))) return
    await api(`/children/${child.id}/notes/${id}`, { method: 'DELETE' })
    await load()
  }
  const shiftMonth = (d: number) => {
    const [y, m] = month.split('-').map(Number)
    const dt = new Date(y, m - 1 + d, 15)
    setMonth(`${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`)
  }

  return (
    <div>
      <div className="card">
        <h3>Страница журнала</h3>
        <div className="row between">
          <button className="btn" onClick={() => shiftMonth(-1)}>‹</button>
          <b>{month && monthLabel(month)}</b>
          <button className="btn" onClick={() => shiftMonth(1)}>›</button>
        </div>
        {journal && (
          <div style={{ marginTop: 10 }}>
            {journal.age_at_end && <p className="muted small">К концу месяца: {journal.age_at_end}</p>}
            {journal.sleep.days > 0 ? (
              <div className="grid2">
                <div className="stat"><div className="label">Сон в сутки</div><div className="value">{journal.sleep.avg_total}</div></div>
                <div className="stat"><div className="label">Ночь</div><div className="value">{journal.sleep.avg_night}</div></div>
                <div className="stat"><div className="label">Дневных снов</div><div className="value">{String(journal.sleep.avg_naps).replace('.', ',')}</div></div>
                <div className="stat"><div className="label">Рекорд ночи</div><div className="value">{journal.sleep.longest_night || '—'}</div></div>
              </div>
            ) : <p className="muted small">Нет отметок сна за этот месяц</p>}
            {journal.walk_hours > 0 && <p className="small">🌳 Нагуляли {String(journal.walk_hours).replace('.', ',')} ч</p>}
            {journal.notes.filter((n: any) => n.kind === 'milestone').map((n: any) => <p key={n.id}>⭐ {n.text} <span className="muted small">{dateLabel(n.date)}</span></p>)}
            {journal.growth.map((g: any) => <p key={g.id} className="small">📏 {dateLabel(g.date)}: {g.weight_kg ? `${g.weight_kg} кг` : ''} {g.height_cm ? `${g.height_cm} см` : ''}</p>)}
            {journal.teeth.map((t: any) => <p key={t.code} className="small">🦷 Новый зубик {dateLabel(t.date)}</p>)}
            {journal.special.map((s: any) => <p key={s.id} className="small muted">{SPECIAL[s.kind]} — {dateLabel(s.date)}</p>)}
          </div>
        )}
      </div>

      <div className="card">
        <h3>Новая заметка</h3>
        <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Сегодня впервые…" />
        <div className="row between" style={{ marginTop: 8 }}>
          <label className="row small"><input type="checkbox" style={{ width: 'auto' }} checked={milestone} onChange={(e) => setMilestone(e.target.checked)} /> ⭐ Важное событие</label>
          <button className="btn primary" onClick={add}>Сохранить</button>
        </div>
      </div>

      <div className="card">
        <h3>Заметки о малыше</h3>
        {notes.length === 0 && <div className="empty small">Здесь будут первые улыбки, слова и шаги</div>}
        {notes.map((n) => (
          <div key={n.id} className="feed-item">
            <div className="feed-ico">{n.kind === 'milestone' ? '⭐' : '📝'}</div>
            <div style={{ flex: 1 }}><div>{n.text}</div><div className="small muted">{dateLabel(n.date)}</div></div>
            <button className="muted" onClick={() => remove(n.id)}>✕</button>
          </div>
        ))}
      </div>

      <PhotoAlbum key={child.id} child={child} onPremium={() => setPremium(false)} />
    </div>
  )
}

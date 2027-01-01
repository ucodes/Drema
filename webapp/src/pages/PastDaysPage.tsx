import { useEffect, useRef, useState } from 'react'
import { api, upload } from '../lib/api'
import { dateLabel, dur, hm, isoToLocalDate, localToIso, todayIn } from '../lib/format'
import { go } from '../lib/router'
import { useApp } from '../lib/store'
import type { SleepRec } from '../lib/types'
import { EditSleepSheet } from './SleepPage'

export default function PastDaysPage() {
  const { child, toast, refresh } = useApp()
  const [rows, setRows] = useState<SleepRec[]>([])
  const [edit, setEdit] = useState<SleepRec | null>(null)
  const [f, setF] = useState({ date: '', start: '', end: '', kind: 'day' })
  const [text, setText] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  const load = async () => {
    if (child) setRows(await api<SleepRec[]>(`/children/${child.id}/sleeps?days=14`))
  }
  useEffect(() => {
    if (!child) return
    setF((x) => ({ ...x, date: todayIn(child.timezone) }))
    load().catch(() => null)
  }, [child?.id])
  if (!child) return null
  const tz = child.timezone

  const addManual = async () => {
    if (!f.date || !f.start || !f.end) return toast('Укажите дату, время засыпания и пробуждения')
    const start = localToIso(f.date, f.start, tz)
    let endDate = f.date
    if (f.end <= f.start) {
      const d = new Date(`${f.date}T12:00:00Z`)
      d.setUTCDate(d.getUTCDate() + 1)
      endDate = d.toISOString().slice(0, 10)
    }
    try {
      await api(`/children/${child.id}/sleeps`, { body: { start, end: localToIso(endDate, f.end, tz), kind: f.kind } })
      toast('Записала')
      setF({ ...f, start: '', end: '' })
      await load()
      refresh()
    } catch (e) {
      toast((e as Error).message)
    }
  }
  const addText = async () => {
    const r = await api<{ applied: string[]; ambiguous: string[] }>(`/children/${child.id}/sleeps/bulk`, { body: { text } })
    const warn = r.ambiguous.find((x) => x.startsWith('⚠️'))
    toast(warn || `Записала: ${r.applied.length}${r.ambiguous.length ? `, уточните: ${r.ambiguous.length}` : ''}`)
    setText('')
    await load()
    refresh()
  }
  const importCsv = async (file: File) => {
    try {
      const r = await upload<{ added: number; errors: string[] }>(`/children/${child.id}/sleeps/import`, { file })
      toast(`Импортировано снов: ${r.added}${r.errors.length ? `, ошибок: ${r.errors.length}` : ''}`)
      await load()
      refresh()
    } catch (e) {
      toast((e as Error).message)
    }
  }

  const byDay = new Map<string, SleepRec[]>()
  for (const s of rows) {
    if (!s.start) continue
    const d = isoToLocalDate(s.start, tz)
    byDay.set(d, [...(byDay.get(d) || []), s])
  }

  return (
    <div>
      <button className="btn ghost" onClick={() => go('sleep')}>‹ К сну</button>
      <div className="card stack">
        <h3>Добавить сон вручную</h3>
        <input type="date" value={f.date} max={todayIn(tz)} onChange={(e) => setF({ ...f, date: e.target.value })} />
        <div className="grid2">
          <div><label className="small muted">Уснул(а)</label><input type="time" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></div>
          <div><label className="small muted">Проснулся(ась)</label><input type="time" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></div>
        </div>
        <div className="seg">
          {[['day', 'Дневной'], ['evening', 'Вечерний'], ['night', 'Ночь']].map(([k, l]) => (
            <button key={k} className={f.kind === k ? 'on' : ''} onClick={() => setF({ ...f, kind: k })}>{l}</button>
          ))}
        </div>
        <button className="btn primary block" onClick={addManual}>Добавить</button>
      </div>

      <div className="card stack">
        <h3>Текстом — несколько сразу</h3>
        <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder={'вчера спал с 13 до 14:30\nвчера уснул на ночь в 20:40\nпроснулся в 7:10'} />
        <button className="btn block" onClick={addText}>Записать</button>
      </div>

      <div className="card">
        <h3>Импорт CSV</h3>
        <p className="small muted">Колонки: <code>start,end,kind</code> — время ребёнка, формат «2026-12-21 13:10». kind: day / night.</p>
        <input ref={fileRef} type="file" accept=".csv,text/csv" style={{ display: 'none' }} onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
        <button className="btn block" onClick={() => fileRef.current?.click()}>📂 Выбрать файл</button>
      </div>

      <div className="card">
        <h3>Последние 14 дней</h3>
        {[...byDay.entries()].sort((a, b) => b[0].localeCompare(a[0])).map(([d, list]) => (
          <div key={d} style={{ marginBottom: 8 }}>
            <b className="small">{dateLabel(d)}</b>
            {list.map((s) => (
              <div key={s.id} className="feed-item" onClick={() => setEdit(s)} style={{ cursor: 'pointer' }}>
                <div className="feed-ico">{s.kind === 'night' ? '🌙' : '😴'}</div>
                <div style={{ flex: 1 }}>{hm(s.start, tz)}–{s.end ? hm(s.end, tz) : '…'}</div>
                <span className="small muted">{s.end && s.start ? dur((new Date(s.end).getTime() - new Date(s.start).getTime()) / 60000) : ''}</span>
                <span className="muted">✏️</span>
              </div>
            ))}
          </div>
        ))}
        {byDay.size === 0 && <div className="empty small">Записей пока нет</div>}
      </div>
      {edit && <EditSleepSheet child={child} sleep={edit} onClose={() => setEdit(null)} onSaved={async () => { setEdit(null); await load(); refresh() }} />}
    </div>
  )
}

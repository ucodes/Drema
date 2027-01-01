import { useEffect, useState } from 'react'
import { GrowthChart } from '../components/charts/Charts'
import { Paywall } from '../components/PaySheet'
import TeethCard, { type ToothInfo } from '../components/TeethCard'
import { api, isPremiumError } from '../lib/api'
import { dateLabel, todayIn } from '../lib/format'
import { useApp } from '../lib/store'

export default function DevelopmentPage() {
  const { child, toast } = useApp()
  const [teeth, setTeeth] = useState<ToothInfo[]>([])
  const [growth, setGrowth] = useState<any[]>([])
  const [leaps, setLeaps] = useState<any>(null)
  const [form, setForm] = useState({ date: '', height: '', weight: '', head: '' })
  const [premium, setPremium] = useState(true)

  const load = async () => {
    if (!child) return
    const [t, g, l] = await Promise.all([
      api(`/children/${child.id}/teeth`), api(`/children/${child.id}/growth`), api(`/children/${child.id}/leaps`),
    ])
    setTeeth(t.teeth)
    setGrowth(g)
    setLeaps(l)
  }
  useEffect(() => {
    load().catch((e) => toast((e as Error).message))
    if (child) setForm((f) => ({ ...f, date: todayIn(child.timezone) }))
  }, [child?.id])
  if (!child) return null

  const saveTooth = async (t: ToothInfo, date: string | null) => {
    try {
      await api(`/children/${child.id}/teeth/${t.code}`, { method: 'PUT', body: { erupted_on: date } })
      toast(date ? 'Зубик отмечен' : 'Отметка убрана')
      await load()
      return true
    } catch (e) {
      if (isPremiumError(e)) setPremium(false)
      else toast((e as Error).message)
      return false
    }
  }
  const addGrowth = async () => {
    try {
      await api(`/children/${child.id}/growth`, { body: {
        date: form.date, height_cm: form.height ? Number(form.height.replace(',', '.')) : null,
        weight_kg: form.weight ? Number(form.weight.replace(',', '.')) : null, head_cm: form.head ? Number(form.head.replace(',', '.')) : null,
      } })
      setForm({ ...form, height: '', weight: '', head: '' })
      toast('Записала')
      await load()
    } catch (e) {
      if (isPremiumError(e)) setPremium(false)
      else toast((e as Error).message)
    }
  }
  if (!premium) return <Paywall what="Развитие" />

  return (
    <div>
      <div className="card">
        <h3>Рост и вес</h3>
        <div className="small muted">Вес, кг</div>
        <GrowthChart data={growth} field="weight_kg" color="#f4c95d" unit="кг" />
        <div className="small muted">Рост, см</div>
        <GrowthChart data={growth} field="height_cm" color="#5b6cff" unit="см" />
        <div className="grid2" style={{ marginTop: 8 }}>
          <input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
          <input placeholder="Вес, кг" inputMode="decimal" value={form.weight} onChange={(e) => setForm({ ...form, weight: e.target.value })} />
          <input placeholder="Рост, см" inputMode="decimal" value={form.height} onChange={(e) => setForm({ ...form, height: e.target.value })} />
          <input placeholder="Голова, см" inputMode="decimal" value={form.head} onChange={(e) => setForm({ ...form, head: e.target.value })} />
        </div>
        <button className="btn primary block" style={{ marginTop: 8 }} onClick={addGrowth}>Добавить замер</button>
      </div>

      {teeth.length > 0 && (
        <TeethCard key={child.id} teeth={teeth} today={todayIn(child.timezone)} birth={child.birth_date} onSave={saveTooth} />
      )}

      {leaps && (
        <div className="card">
          <h3>Скачки развития <small>{leaps.weeks !== null ? `${Math.floor(leaps.weeks)} нед.` : ''}</small></h3>
          {leaps.current ? (
            <div className="conclusion warn">🌱 Сейчас: <b>{leaps.current.title}</b> — {leaps.current.text}</div>
          ) : leaps.next ? (
            <div className="conclusion">Следующий: <b>{leaps.next.title}</b> около {leaps.next.week} недели</div>
          ) : null}
          {leaps.leaps.map((l: any) => (
            <div key={l.week} className="list-item">
              <span className="pill">{l.week} нед</span>
              <div className="grow"><b>{l.title}</b><div className="small muted">{l.text}</div></div>
              {l.start && <span className="small muted">{dateLabel(l.start)}</span>}
            </div>
          ))}
          <p className="small muted">Сроки — по ПДР, если он указан. Во время скачка отметьте «особый день», и подсказки станут мягче.</p>
        </div>
      )}
    </div>
  )
}

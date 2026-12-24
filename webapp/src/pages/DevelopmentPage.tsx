import { useEffect, useState } from 'react'
import { GrowthChart } from '../components/charts/Charts'
import { Paywall } from '../components/PaySheet'
import { api, isPremiumError } from '../lib/api'
import { dateLabel, todayIn } from '../lib/format'
import { useApp } from '../lib/store'
import { haptic } from '../lib/telegram'

interface ToothInfo { code: string; jaw: 'U' | 'L'; side: 'R' | 'L'; n: number; title: string; typical_months: [number, number]; erupted_on: string | null }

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

  const toggleTooth = async (t: ToothInfo) => {
    try {
      await api(`/children/${child.id}/teeth/${t.code}`, { method: 'PUT', body: { erupted_on: t.erupted_on ? null : todayIn(child.timezone) } })
      haptic('light')
      await load()
    } catch (e) {
      if (isPremiumError(e)) setPremium(false)
      else toast((e as Error).message)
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

  const upper = teeth.filter((t) => t.jaw === 'U')
  const lower = teeth.filter((t) => t.jaw === 'L')
  const order = (arr: ToothInfo[]) => [...arr.filter((t) => t.side === 'R').sort((a, b) => b.n - a.n), ...arr.filter((t) => t.side === 'L').sort((a, b) => a.n - b.n)]
  const count = teeth.filter((t) => t.erupted_on).length

  return (
    <div>
      <div className="card">
        <h3>Зубки <small>{count} из 20 · нажмите на зубик</small></h3>
        <TeethArc teeth={order(upper)} top onTap={toggleTooth} />
        <div style={{ height: 8 }} />
        <TeethArc teeth={order(lower)} top={false} onTap={toggleTooth} />
        <p className="small muted">Первые зубки обычно появляются в 6–10 месяцев, но сроки очень индивидуальны.</p>
      </div>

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

function TeethArc({ teeth, top, onTap }: { teeth: ToothInfo[]; top: boolean; onTap: (t: ToothInfo) => void }) {
  const n = teeth.length
  return (
    <svg viewBox="0 0 300 110" style={{ width: '100%' }}>
      {teeth.map((t, i) => {
        const angle = Math.PI * (0.1 + (0.8 * i) / Math.max(1, n - 1))
        const cx = 150 - Math.cos(angle) * 125
        const cy = top ? 100 - Math.sin(angle) * 80 : 10 + Math.sin(angle) * 80
        const r = t.n <= 2 ? 11 : t.n === 3 ? 12 : 14
        return (
          <g key={t.code} onClick={() => onTap(t)} style={{ cursor: 'pointer' }}>
            <circle cx={cx} cy={cy} r={r} fill={t.erupted_on ? '#f4f1e6' : 'transparent'} stroke={t.erupted_on ? '#f4c95d' : '#5c6490'} strokeWidth={2} strokeDasharray={t.erupted_on ? '' : '3 3'} />
            <title>{`${t.title}: ${t.erupted_on ? `с ${t.erupted_on}` : `обычно ${t.typical_months[0]}–${t.typical_months[1]} мес`}`}</title>
          </g>
        )
      })}
      <text x="150" y={top ? 92 : 26} textAnchor="middle" fill="#9aa3d1" fontSize="11">{top ? 'верхние' : 'нижние'}</text>
    </svg>
  )
}

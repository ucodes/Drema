import { useEffect, useRef, useState } from 'react'
import { dateLabel } from '../lib/format'
import { haptic } from '../lib/telegram'

export interface ToothInfo {
  code: string; jaw: 'U' | 'L'; side: 'R' | 'L'; n: number; title: string
  typical_months: [number, number]; erupted_on: string | null
}

const TOTAL = 20
// Овал рта в координатах SVG
const CX = 160, CY = 140, RX = 132, RY = 112
// Ширина и высота зуба по номеру от центра: резцы, клык, моляры
const SIZE: Record<number, [number, number]> = { 1: [22, 27], 2: [19, 26], 3: [20, 26], 4: [25, 26], 5: [27, 27] }

const toothName = (t: ToothInfo) =>
  `${t.jaw === 'U' ? 'Верхний' : 'Нижний'} ${t.title.toLowerCase()}, ${t.side === 'R' ? 'правый' : 'левый'}`

function countLabel(n: number): string {
  if (n === 0) return 'Ждём первый зубик'
  if (n === TOTAL) return 'Все 20 зубиков!'
  const word = n % 10 === 1 && n !== 11 ? 'зубик' : n % 10 >= 2 && n % 10 <= 4 && (n < 12 || n > 14) ? 'зубика' : 'зубиков'
  return `Уже ${n} ${word}`
}

/** Место зуба на овале: правая сторона ребёнка — слева, как если смотреть на него. */
function place(t: ToothInfo) {
  const fromSide = ((t.side === 'R' ? 5 - t.n : 4 + t.n) * 150) / 9 + 15 // 15°…165° слева направо
  const a = Math.PI - (fromSide * Math.PI) / 180
  const up = t.jaw === 'U' ? -1 : 1
  const x = CX + Math.cos(a) * RX
  const y = CY + up * Math.sin(a) * RY
  // Зуб стоит поперёк дуги — поворачиваем по нормали к эллипсу
  const rot = (Math.atan2((up * Math.sin(a)) / RY, Math.cos(a) / RX) * 180) / Math.PI + 90
  return { x, y, rot }
}

export default function TeethCard({ teeth, today, birth, onSave }: {
  teeth: ToothInfo[]
  today: string
  birth: string | null
  /** date = null убирает отметку; true — сохранено */
  onSave: (t: ToothInfo, date: string | null) => Promise<boolean>
}) {
  const [code, setCode] = useState<string | null>(null)
  const [date, setDate] = useState('')
  const [busy, setBusy] = useState(false)
  const panel = useRef<HTMLDivElement>(null)

  const picked = teeth.find((t) => t.code === code) || null
  const erupted = teeth.filter((t) => t.erupted_on)
  const last = [...erupted].sort((a, b) => (a.erupted_on! < b.erupted_on! ? 1 : -1))[0]

  useEffect(() => {
    if (code) panel.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [code])

  const pick = (t: ToothInfo) => {
    haptic('light')
    setCode(t.code === code ? null : t.code)
    setDate(t.erupted_on || today)
  }
  const save = async (value: string | null) => {
    if (!picked) return
    setBusy(true)
    const ok = await onSave(picked, value)
    setBusy(false)
    if (ok) setCode(null)
  }
  const dateOk = !!date && date <= today && (!birth || date >= birth)

  return (
    <div className="card teeth">
      <div className="teeth-head">
        <ToothMascot />
        <div>
          <div className="teeth-kicker">Зубки</div>
          <div className="teeth-title">{countLabel(erupted.length)}</div>
          <div className="small muted">{last ? `Последний — ${dateLabel(last.erupted_on!)}` : 'Отметьте, когда появится'}</div>
        </div>
      </div>
      <div className="teeth-dots" role="img" aria-label={`${erupted.length} из ${TOTAL}`}>
        {Array.from({ length: TOTAL }, (_, i) => <i key={i} className={i < erupted.length ? 'on' : ''} />)}
      </div>
      <p className="small muted">Нажмите на зубик, который вылез, и выберите дату.</p>

      <svg viewBox="0 0 320 280" className="teeth-map">
        <ellipse cx={CX} cy={CY} rx={RX} ry={RY} className="gum" />
        <text x={CX} y={74}>верхние</text>
        <text x={CX} y={214}>нижние</text>
        <text x={74} y={144}>право</text>
        <text x={246} y={144}>лево</text>
        {teeth.map((t) => {
          const { x, y, rot } = place(t)
          const [w, h] = SIZE[t.n]
          const on = t.code === code
          return (
            <g
              key={t.code} transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${rot.toFixed(1)})`}
              className={`tooth ${t.erupted_on ? 'out' : ''} ${on ? 'picked' : ''}`}
              role="button" tabIndex={0} aria-pressed={on}
              aria-label={`${toothName(t)}${t.erupted_on ? `, вылез ${dateLabel(t.erupted_on)}` : ''}`}
              onClick={() => pick(t)}
              onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(t) } }}
            >
              <circle r={18} className="hit" />
              {on && <rect x={-w / 2 - 6} y={-h / 2 - 6} width={w + 12} height={h + 12} rx={13} className="ring" />}
              <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={8} className="body" />
            </g>
          )
        })}
      </svg>

      {picked ? (
        <div className="teeth-panel" ref={panel}>
          <div className="row between">
            <b>{toothName(picked)}</b>
            <button className="teeth-close" onClick={() => setCode(null)} aria-label="Закрыть">✕</button>
          </div>
          <label className="small" htmlFor="tooth-date">Вылез</label>
          <div className="teeth-form">
            <input id="tooth-date" type="date" value={date} min={birth || undefined} max={today} onChange={(e) => setDate(e.target.value)} />
            <button className="btn primary" onClick={() => save(date)} disabled={busy || !dateOk}>Сохранить</button>
          </div>
          {date && !dateOk && <p className="small">{date > today ? 'Дата ещё не наступила' : 'Дата раньше дня рождения'}</p>}
          <div className="row between small muted">
            <span>Обычно в {picked.typical_months[0]}–{picked.typical_months[1]} мес</span>
            {picked.erupted_on && <button className="teeth-remove" onClick={() => save(null)} disabled={busy}>Убрать отметку</button>}
          </div>
        </div>
      ) : (
        <p className="small muted">Первые зубки обычно появляются в 6–10 месяцев, но сроки очень индивидуальны.</p>
      )}
    </div>
  )
}

// Улыбчивый зубик (оригинальная иллюстрация)
function ToothMascot() {
  return (
    <svg width="84" height="84" viewBox="0 0 84 84" aria-hidden="true">
      <circle cx="42" cy="42" r="40" fill="var(--card-2)" />
      <path d="M42 20c-6-5-22-6-24 9-1 10 4 15 6 24 1 7 2 15 7 15 6 0 4-15 11-15s5 15 11 15c5 0 6-8 7-15 2-9 7-14 6-24-2-15-18-14-24-9z"
        fill="#fff" stroke="var(--accent)" strokeWidth="2.5" strokeLinejoin="round" />
      <circle cx="33" cy="36" r="3" fill="#2a2206" />
      <circle cx="51" cy="36" r="3" fill="#2a2206" />
      <path d="M36 43q6 6 12 0" stroke="#2a2206" strokeWidth="2.5" fill="none" strokeLinecap="round" />
      <circle cx="28" cy="42" r="3.5" fill="#ff9bb3" opacity="0.7" />
      <circle cx="56" cy="42" r="3.5" fill="#ff9bb3" opacity="0.7" />
      <path d="M70 10l2 5 5 2-5 2-2 5-2-5-5-2 5-2z" fill="var(--accent)" />
    </svg>
  )
}

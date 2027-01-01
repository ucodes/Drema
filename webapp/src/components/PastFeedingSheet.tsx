import { useState } from 'react'
import { api } from '../lib/api'
import { localToIso, todayIn } from '../lib/format'
import { useApp } from '../lib/store'
import { haptic } from '../lib/telegram'
import type { Child } from '../lib/types'
import Sheet from './Sheet'

type Kind = 'breast' | 'bottle' | 'pump'
type Side = 'left' | 'right'

const KINDS: [Kind, string][] = [['breast', '🤱 Грудь'], ['bottle', '🍼 Бутылочка'], ['pump', '🫙 Сцеживание']]

/** Кормление, которое забыли отметить вовремя */
export default function PastFeedingSheet({ child, onClose, onSaved }: { child: Child; onClose: () => void; onSaved: () => void }) {
  const { toast } = useApp()
  const [kind, setKind] = useState<Kind>('breast')
  const [day, setDay] = useState<0 | 1>(0)
  const [time, setTime] = useState('')
  const [min, setMin] = useState({ left: 10, right: 10 })
  const [ml, setMl] = useState({ bottle: 120, pump: 60 })
  const [last, setLast] = useState<Side | null>(null)
  const [busy, setBusy] = useState(false)

  const both = min.left > 0 && min.right > 0
  const start = time ? localToIso(todayIn(child.timezone, new Date(Date.now() - day * 86400000)), time, child.timezone) : null
  const problem = !start ? 'Укажите время начала'
    : new Date(start).getTime() > Date.now() ? 'Это время ещё не наступило'
    : kind !== 'breast' ? (ml[kind] > 0 ? null : 'Укажите, сколько мл')
    : !min.left && !min.right ? 'Укажите, сколько минут кормили'
    : both && !last ? 'Выберите, какой грудью закончили' : null

  const save = async () => {
    setBusy(true)
    try {
      await api(`/children/${child.id}/care/past-feeding`, { body: kind === 'breast'
        ? { kind, start, left_min: min.left, right_min: min.right, last: both ? last : null }
        : { kind, start, amount_ml: ml[kind] } })
      haptic('success')
      toast(kind === 'pump' ? 'Сцеживание записала' : 'Кормление записала')
      onSaved()
    } catch (e) {
      toast((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <Sheet onClose={onClose}>
      <div className="row between">
        <h2>Прошлое кормление</h2>
        <button className="round-btn" aria-label="Закрыть" onClick={onClose}>✕</button>
      </div>
      <div className="row wrap" style={{ gap: 6 }}>
        {KINDS.map(([k, label]) => <Choice key={k} on={kind === k} onClick={() => setKind(k)}>{label}</Choice>)}
      </div>

      <div className="field-title">День и время начала</div>
      <div className="row wrap" style={{ gap: 6 }}>
        <Choice on={day === 0} onClick={() => setDay(0)}>Сегодня</Choice>
        <Choice on={day === 1} onClick={() => setDay(1)}>Вчера</Choice>
        <input type="time" aria-label="Время начала" value={time} onChange={(e) => setTime(e.target.value)} style={{ width: 130 }} />
      </div>

      {kind === 'breast' ? (
        <>
          <div className="field-title">Минуты</div>
          <div className="grid2">
            <Stepper title="Левая" unit="мин" value={min.left} step={1} max={120} onChange={(left) => setMin({ ...min, left })} />
            <Stepper title="Правая" unit="мин" value={min.right} step={1} max={120} onChange={(right) => setMin({ ...min, right })} />
          </div>
          {both && (
            <>
              <div className="field-title">Закончили</div>
              <div className="row">
                <Choice on={last === 'left'} onClick={() => setLast('left')}>левой</Choice>
                <Choice on={last === 'right'} onClick={() => setLast('right')}>правой</Choice>
              </div>
            </>
          )}
        </>
      ) : (
        <>
          <div className="field-title">Объём</div>
          <Stepper title={kind === 'bottle' ? 'Бутылочка' : 'Сцеживание'} unit="мл" value={ml[kind]} step={10} max={1000}
            onChange={(v) => setMl({ ...ml, [kind]: v })} />
        </>
      )}

      <button className="btn primary block" style={{ marginTop: 18 }} disabled={busy || !!problem} onClick={save}>Записать</button>
      <div className="small muted" style={{ textAlign: 'center', marginTop: 8, minHeight: 18 }}>{problem}</div>
    </Sheet>
  )
}

function Choice({ on, onClick, children }: { on: boolean; onClick: () => void; children: string }) {
  return <button className={`choice ${on ? 'on' : ''}`} aria-pressed={on} onClick={onClick}>{children}</button>
}

function Stepper({ title, unit, value, step, max, onChange }: {
  title: string; unit: string; value: number; step: number; max: number; onChange: (v: number) => void
}) {
  const set = (v: number) => onChange(Math.min(max, Math.max(0, Math.round(v) || 0)))
  return (
    <div className="stepper">
      <div>{title}</div>
      <div className="row">
        <button className="round-btn" aria-label={`${title}: меньше`} onClick={() => set(value - step)}>−</button>
        <input type="text" inputMode="numeric" aria-label={`${title}, ${unit}`} value={value}
          onFocus={(e) => e.target.select()} onChange={(e) => set(Number(e.target.value.replace(/\D/g, '')))} />
        <button className="round-btn" aria-label={`${title}: больше`} onClick={() => set(value + step)}>+</button>
      </div>
      <div className="small muted">{unit}</div>
    </div>
  )
}

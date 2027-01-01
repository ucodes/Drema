import {
  Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from 'recharts'
import { dayLabel, dur, mmToHHMM } from '../../lib/format'

const C = {
  night: 'var(--night)',
  day: 'var(--day)',
  evening: '#c58cff',
  green: 'var(--green)',
  muted: 'var(--muted)',
  line: 'var(--line)',
}
// SVG в Recharts не понимает CSS-переменные в некоторых атрибутах — дублируем hex
const HEX = { night: '#5b6cff', day: '#f4c95d', evening: '#c58cff', green: '#5fcf9a', muted: '#9aa3d1', grid: '#2c3566' }

const tick = { fontSize: 11, fill: HEX.muted }
const hoursFmt = (v: number) => `${Math.round(v / 60)}`

function TT({ active, payload, label, fmt }: any) {
  if (!active || !payload?.length) return null
  return (
    <div style={{ background: 'var(--card-2)', border: '1px solid var(--line)', borderRadius: 10, padding: '6px 10px', fontSize: 12 }}>
      <div style={{ color: 'var(--muted)' }}>{dayLabel(label)}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey}>{p.name}: <b>{fmt ? fmt(p.value, p.dataKey) : p.value}</b></div>
      ))}
    </div>
  )
}

export function SleepByDayChart({ data }: { data: any[] }) {
  return (
    <ResponsiveContainer width="100%" height={190}>
      <BarChart data={data} margin={{ top: 8, right: 4, left: -22, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={HEX.grid} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickFormatter={dayLabel} tick={tick} axisLine={false} tickLine={false} />
        <YAxis tickFormatter={hoursFmt} tick={tick} axisLine={false} tickLine={false} ticks={[0, 240, 480, 720, 960, 1200]} />
        <Tooltip content={<TT fmt={(v: number) => dur(v)} />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
        <Bar dataKey="night" name="Ночь" stackId="s" fill={HEX.night} radius={[0, 0, 4, 4]}>
          {data.map((d, i) => <Cell key={i} fillOpacity={d.today ? 0.35 : 1} />)}
        </Bar>
        <Bar dataKey="day" name="Днём" stackId="s" fill={HEX.day} radius={[6, 6, 0, 0]}>
          {data.map((d, i) => <Cell key={i} fillOpacity={d.today ? 0.35 : 1} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/** Счётчик по дням (страница администратора) */
export function DailyCountChart({ data, name }: { data: { date: string; value: number }[]; name: string }) {
  const label = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' })
  return (
    <ResponsiveContainer width="100%" height={150}>
      <BarChart data={data} margin={{ top: 8, right: 4, left: -22, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--line)" />
        <XAxis dataKey="date" tickFormatter={label} tick={tick} axisLine={false} tickLine={false} interval={6} />
        <YAxis tick={tick} axisLine={false} tickLine={false} allowDecimals={false} />
        <Tooltip content={<TT />} cursor={{ fill: 'var(--card-2)' }} />
        <Bar dataKey="value" name={name} fill="var(--night)" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function SettleChart({ data }: { data: any[] }) {
  return (
    <ResponsiveContainer width="100%" height={150}>
      <BarChart data={data} margin={{ top: 8, right: 4, left: -22, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={HEX.grid} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickFormatter={dayLabel} tick={tick} axisLine={false} tickLine={false} />
        <YAxis tick={tick} axisLine={false} tickLine={false} allowDecimals={false} />
        <Tooltip content={<TT fmt={(v: number) => `${v} мин`} />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
        <ReferenceLine y={20} stroke={HEX.muted} strokeDasharray="4 4" />
        <Bar dataKey="avg" name="Среднее" fill={HEX.evening} radius={[6, 6, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function AwakeChart({ data, band }: { data: any[]; band: [number | null, number | null] }) {
  const [lo, hi] = band
  return (
    <ResponsiveContainer width="100%" height={180}>
      <BarChart data={data} margin={{ top: 14, right: 4, left: -22, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={HEX.grid} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickFormatter={dayLabel} tick={tick} axisLine={false} tickLine={false} />
        <YAxis tickFormatter={hoursFmt} tick={tick} axisLine={false} tickLine={false} />
        <Tooltip content={<TT fmt={(v: number) => dur(v)} />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
        {lo !== null && hi !== null && <ReferenceArea y1={lo} y2={hi} fill={HEX.green} fillOpacity={0.18} stroke={HEX.green} strokeOpacity={0.4} />}
        <Bar dataKey="value" name="Бодрствование" fill={HEX.day} radius={[6, 6, 0, 0]}>
          {data.map((d, i) => <Cell key={i} fillOpacity={d.today ? 0.35 : 1} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

export function DayLengthChart({ data }: { data: any[] }) {
  const vals = data.map((d) => d.value).filter(Boolean) as number[]
  const min = Math.min(1380, ...vals) - 10
  const max = Math.max(1500, ...vals) + 10
  return (
    <ResponsiveContainer width="100%" height={160}>
      <LineChart data={data} margin={{ top: 10, right: 8, left: -8, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={HEX.grid} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickFormatter={dayLabel} tick={tick} axisLine={false} tickLine={false} />
        <YAxis domain={[min, max]} tickFormatter={(v) => dur(v, true)} tick={tick} axisLine={false} tickLine={false} width={44} />
        <Tooltip content={<TT fmt={(v: number) => dur(v, true)} />} />
        <ReferenceLine y={1440} stroke={HEX.muted} strokeDasharray="5 4" label={{ value: '24 ч', fill: HEX.muted, fontSize: 11, position: 'right' }} />
        <Line type="monotone" dataKey="value" name="Длина суток" stroke={HEX.day} strokeWidth={2} dot={{ r: 4, fill: HEX.day }} connectNulls />
      </LineChart>
    </ResponsiveContainer>
  )
}

export function NightChart({ data }: { data: any[] }) {
  return (
    <ResponsiveContainer width="100%" height={180}>
      <ComposedChart data={data} margin={{ top: 10, right: -10, left: -22, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={HEX.grid} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickFormatter={dayLabel} tick={tick} axisLine={false} tickLine={false} />
        <YAxis yAxisId="h" tickFormatter={hoursFmt} tick={tick} axisLine={false} tickLine={false} />
        <YAxis yAxisId="n" orientation="right" allowDecimals={false} tick={tick} axisLine={false} tickLine={false} />
        <Tooltip content={<TT fmt={(v: number, k: string) => (k === 'longest' ? dur(v) : v)} />} />
        <Bar yAxisId="n" dataKey="wakings" name="Пробуждений" fill={HEX.evening} radius={[6, 6, 0, 0]} barSize={14} />
        <Line yAxisId="h" type="monotone" dataKey="longest" name="Самый длинный кусок" stroke={HEX.night} strokeWidth={2} dot={{ r: 3 }} connectNulls />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

export function GrowthChart({ data, field, color, unit }: { data: any[]; field: string; color: string; unit: string }) {
  const rows = data.filter((d) => d[field] != null)
  if (rows.length === 0) return <div className="empty small">Нет данных</div>
  return (
    <ResponsiveContainer width="100%" height={170}>
      <LineChart data={rows} margin={{ top: 10, right: 8, left: -14, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={HEX.grid} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickFormatter={(d) => new Date(`${d}T12:00:00`).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' })} tick={tick} axisLine={false} tickLine={false} />
        <YAxis domain={['auto', 'auto']} tick={tick} axisLine={false} tickLine={false} />
        <Tooltip formatter={(v: number) => `${v} ${unit}`} labelFormatter={(d) => new Date(`${d}T12:00:00`).toLocaleDateString('ru-RU')} />
        <Line type="monotone" dataKey={field} stroke={color} strokeWidth={2.5} dot={{ r: 4, fill: color }} />
      </LineChart>
    </ResponsiveContainer>
  )
}

/** Режим за неделю: полосы «подъём → отбой» по дням на шкале 6:00–24:00 */
export function RegimeBars({ days }: { days: { date: string; wake: number | null; bedtime: number | null }[] }) {
  const from = 6 * 60
  const to = 24 * 60
  const x = (m: number) => ((Math.min(Math.max(m, from), to) - from) / (to - from)) * 100
  return (
    <div>
      {days.map((d) => (
        <div key={d.date} className="row small" style={{ margin: '5px 0' }}>
          <span style={{ width: 52 }} className="muted">{dayLabel(d.date)}</span>
          <div style={{ position: 'relative', flex: 1, height: 14, background: 'var(--card-2)', borderRadius: 8 }}>
            {d.wake !== null && (
              <div style={{
                position: 'absolute', top: 0, bottom: 0, left: `${x(d.wake)}%`,
                width: `${Math.max(2, x(d.bedtime ?? Math.min(to, d.wake + 360)) - x(d.wake))}%`,
                background: d.bedtime ? 'linear-gradient(90deg, #f4c95d, #5b6cff)' : 'linear-gradient(90deg, #f4c95d, transparent)',
                borderRadius: 8,
              }} />
            )}
          </div>
          <span style={{ width: 86, textAlign: 'right' }} className="muted">{mmToHHMM(d.wake)}–{d.bedtime !== null ? mmToHHMM(d.bedtime) : '…'}</span>
        </div>
      ))}
      <div className="row between small muted" style={{ marginLeft: 60, marginRight: 94 }}><span>6</span><span>12</span><span>18</span><span>24</span></div>
    </div>
  )
}

/** Сон по часам: 24-часовая сетка по дням */
export function HoursGrid({ rows }: { rows: { date: string; segments: { from: number; to: number; kind: string; open: boolean }[]; total_min: number; naps: number; now_min: number | null }[] }) {
  const color = (k: string) => (k === 'night' ? HEX.night : k === 'evening' ? HEX.evening : HEX.day)
  return (
    <div>
      <div className="row small muted" style={{ marginLeft: 52 }}>
        {[0, 6, 12, 18, 24].map((h) => <span key={h} style={{ flex: h === 24 ? 0 : 1 }}>{h}</span>)}
      </div>
      {rows.map((r) => (
        <div key={r.date} style={{ margin: '4px 0' }}>
          <div className="row">
            <span className="small muted" style={{ width: 44 }}>{dayLabel(r.date)}</span>
            <svg viewBox="0 0 1440 24" preserveAspectRatio="none" style={{ flex: 1, height: 20, background: 'var(--card-2)', borderRadius: 6 }}>
              {[360, 720, 1080].map((m) => <line key={m} x1={m} x2={m} y1={0} y2={24} stroke={HEX.grid} strokeWidth={3} />)}
              {r.segments.map((s, i) => (
                <rect key={i} x={s.from} y={2} width={Math.max(4, s.to - s.from)} height={20} rx={4} fill={color(s.kind)} opacity={s.open ? 0.6 : 1} />
              ))}
              {r.now_min !== null && <line x1={r.now_min} x2={r.now_min} y1={0} y2={24} stroke="#ff7b7b" strokeWidth={6} />}
            </svg>
          </div>
          <div className="small muted" style={{ marginLeft: 52 }}>{dur(r.total_min)} сна · дневных снов: {r.naps}</div>
        </div>
      ))}
      <div className="row small muted wrap" style={{ marginTop: 6, gap: 12 }}>
        <span><span style={{ color: HEX.night }}>■</span> ночь</span>
        <span><span style={{ color: HEX.day }}>■</span> дневной сон</span>
        <span><span style={{ color: HEX.evening }}>■</span> вечерний</span>
        <span><span style={{ color: '#ff7b7b' }}>│</span> сейчас</span>
      </div>
    </div>
  )
}

export { C }

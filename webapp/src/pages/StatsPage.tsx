import { ReactNode, useEffect, useState } from 'react'
import {
  AwakeChart, DayLengthChart, HoursGrid, NightChart, RegimeBars, SettleChart, SleepByDayChart,
} from '../components/charts/Charts'
import { Paywall } from '../components/PaySheet'
import { api, isPremiumError } from '../lib/api'
import { CARE_ICON, CARE_LABEL, dateLabel, dayLabel, dur, hm, mmToHHMM, WINDOW_LABEL } from '../lib/format'
import { useApp } from '../lib/store'
import { inTelegram } from '../lib/telegram'

function Card({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return (
    <div className="card">
      <h3>{title} {sub && <small>{sub}</small>}</h3>
      {children}
    </div>
  )
}

export default function StatsPage() {
  const { child, toast } = useApp()
  const [data, setData] = useState<any>(null)
  const [premium, setPremium] = useState(true)
  const [diary, setDiary] = useState<any[] | null>(null)
  const [pdfBusy, setPdfBusy] = useState(false)

  useEffect(() => {
    if (!child) return
    setData(null)
    api(`/children/${child.id}/stats?days=7`).then(setData).catch((e) => {
      if (isPremiumError(e)) setPremium(false)
      else toast((e as Error).message)
    })
  }, [child?.id])

  if (!child) return null
  if (!premium) return <Paywall what="Статистика" />
  if (!data) return <div className="empty">Считаем статистику…</div>

  const c = data.cards
  const tz = child.timezone
  const status = (s: string) => (s === 'ok' ? 'ok' : s === 'unknown' ? '' : s)

  const loadDiary = async () => {
    if (diary) return setDiary(null)
    setDiary(await api(`/children/${child.id}/diary?days=7`))
  }

  const exportPdf = async () => {
    setPdfBusy(true)
    try {
      if (inTelegram()) {
        await api(`/children/${child.id}/export/pdf/send`, { body: {} })
        toast('PDF отправлен в чат с ботом 📄')
      } else {
        const res = await fetch(`/api/children/${child.id}/export/pdf`)
        if (!res.ok) throw new Error('Не удалось сформировать PDF')
        const blob = await res.blob()
        const a = document.createElement('a')
        a.href = URL.createObjectURL(blob)
        a.download = `drema_${data.timezone ? 'report' : 'report'}.pdf`
        a.click()
      }
    } catch (e) {
      toast((e as Error).message)
    } finally {
      setPdfBusy(false)
    }
  }

  if (data.complete_days === 0) {
    return (
      <div className="card empty">
        <div style={{ fontSize: 40 }}>📊</div>
        <p>Статистика появится после первой полной ночи и дня отметок.</p>
      </div>
    )
  }

  return (
    <div>
      <div className="grid2" style={{ marginTop: 8 }}>
        <div className={`stat ${status(c.total_sleep.status)}`}>
          <div className="label">Сон в сутки</div>
          <div className="value">{dur(c.total_sleep.value)}</div>
          <div className="norm">норма {dur(c.total_sleep.norm[0])}–{dur(c.total_sleep.norm[1])}</div>
        </div>
        <div className="stat">
          <div className="label">Бодрствование за день</div>
          <div className="value">{dur(c.awake_day.value)}</div>
          <div className="norm">без ночи</div>
        </div>
        <div className={`stat ${status(c.wake_window.status)}`}>
          <div className="label">Окно бодрствования</div>
          <div className="value">{dur(c.wake_window.value)}</div>
          <div className="norm">норма {dur(c.wake_window.norm[0])}–{dur(c.wake_window.norm[1])}</div>
        </div>
        <div className={`stat ${status(c.settle.status)}`}>
          <div className="label">Засыпание в среднем</div>
          <div className="value">{dur(c.settle.value)}</div>
          <div className="norm">хорошо — до 20 мин</div>
        </div>
      </div>

      <Card title="Сон по дням" sub="ночь + дневные сны">
        <SleepByDayChart data={data.sleep_by_day} />
        {data.conclusions.sleep && <div className="conclusion">{data.conclusions.sleep}</div>}
      </Card>

      <Card title="Засыпание по дням" sub="минуты укладывания">
        <SettleChart data={data.settle_by_day} />
        {data.conclusions.settle && <div className="conclusion">{data.conclusions.settle}</div>}
      </Card>

      <Card title="Бодрствование за день" sub="зелёная полоса — обычно для малыша за неделю">
        <AwakeChart data={data.awake_by_day} band={data.awake_band} />
        <div className="row between small" style={{ padding: '0 4px 0 18px' }}>
          {data.awake_by_day.map((r: any) => (
            <span key={r.date} style={{ width: 24, textAlign: 'center', color: r.arrow === 'ok' ? 'var(--green)' : 'var(--accent)' }}>
              {r.arrow === 'up' ? '↑' : r.arrow === 'down' ? '↓' : r.arrow === 'ok' ? '✓' : ''}
            </span>
          ))}
        </div>
        {data.conclusions.awake && <div className="conclusion">{data.conclusions.awake}</div>}
        <details>
          <summary>Подсказки</summary>
          {data.awake_hints.map((h: string) => <p key={h} className="small">• {h}</p>)}
        </details>
      </Card>

      <Card title="Окна бодрствования">
        <table className="wtable">
          <tbody>
            {data.windows_table.map((r: any) => (
              <tr key={r.date}>
                <td className="muted" style={{ width: 50 }}>{dayLabel(r.date)}</td>
                <td>
                  {r.windows.length === 0 ? <span className="muted">—</span> : r.windows.map((w: any, i: number) => (
                    <span key={i} className={`wchip ${w.type} ${w.in_norm ? '' : 'bad'}`} title={WINDOW_LABEL[w.type]}>{dur(w.minutes, true)}</span>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="row wrap small" style={{ gap: 6, marginTop: 6 }}>
          {['first', 'regular', 'after_short', 'before_night'].map((t) => <span key={t} className={`wchip ${t}`}>{WINDOW_LABEL[t]}</span>)}
        </div>
        {data.conclusions.windows && <div className="conclusion">{data.conclusions.windows}</div>}
        {data.conclusions.best_window && <div className="conclusion">⭐ {data.conclusions.best_window}</div>}
      </Card>

      <Card title="Длина суток" sub="от утреннего подъёма до следующего">
        <DayLengthChart data={data.day_length} />
      </Card>

      <Card title="Режим за неделю">
        <div className="grid2" style={{ marginBottom: 10 }}>
          <div className="stat">
            <div className="label">Подъём обычно</div>
            <div className="value">{mmToHHMM(data.regime.wake.avg)}</div>
            <div className="norm">{mmToHHMM(data.regime.wake.min)}–{mmToHHMM(data.regime.wake.max)}{data.regime.wake.stable ? ' · стабильно' : ''}</div>
          </div>
          <div className="stat">
            <div className="label">Отбой обычно</div>
            <div className="value">{mmToHHMM(data.regime.bedtime.avg)}</div>
            <div className="norm">{mmToHHMM(data.regime.bedtime.min)}–{mmToHHMM(data.regime.bedtime.max)}{data.regime.bedtime.stable ? ' · стабильно' : ''}</div>
          </div>
        </div>
        <RegimeBars days={data.regime.days} />
      </Card>

      <Card title="Ночь" sub="пробуждения и самый длинный кусок">
        <NightChart data={data.night} />
        {data.conclusions.night && <div className="conclusion">{data.conclusions.night}</div>}
      </Card>

      <Card title="Сон по часам">
        <HoursGrid rows={data.hours_grid} />
      </Card>

      <Card title="Ещё по неделе">
        {data.insights.map((t: string) => <p key={t}>• {t}</p>)}
        <p className="small muted">{data.disclaimer}</p>
      </Card>

      <div className="card">
        <button className="list-item" onClick={loadDiary}>
          <span>📖</span><span className="grow">Дневник недели (детализация)</span><span>{diary ? '▴' : '▾'}</span>
        </button>
        {diary && diary.map((d) => (
          <div key={d.date} style={{ margin: '8px 0' }}>
            <b>{dateLabel(d.date)}</b>
            {d.sleeps.map((s: any) => (
              <div key={`s${s.id}`} className="small">
                {s.kind === 'night' ? '🌙' : '😴'} {hm(s.start, tz)}–{s.end ? hm(s.end, tz) : '…'}
                {s.end && ` · ${dur((new Date(s.end).getTime() - new Date(s.start).getTime()) / 60000)}`}
              </div>
            ))}
            {d.care.map((e: any) => (
              <div key={`c${e.id}`} className="small muted">{CARE_ICON[e.type]} {hm(e.start, tz)} {CARE_LABEL[e.type]}{e.amount_ml ? ` ${e.amount_ml} мл` : ''}</div>
            ))}
            {!d.sleeps.length && !d.care.length && <div className="small muted">нет записей</div>}
          </div>
        ))}
        <button className="list-item" onClick={exportPdf} disabled={pdfBusy}>
          <span>📄</span><span className="grow">{pdfBusy ? 'Готовим PDF…' : 'Выгрузить файлом (PDF за 30 дней)'}</span><span>›</span>
        </button>
      </div>
    </div>
  )
}

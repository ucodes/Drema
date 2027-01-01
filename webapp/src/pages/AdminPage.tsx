import { ReactNode, useCallback, useEffect, useState } from 'react'
import { DailyCountChart } from '../components/charts/Charts'
import { api } from '../lib/api'
import { go } from '../lib/router'

interface DayCount { date: string; value: number }
interface Stats {
  users: { total: number; new_today: number; new_7d: number; new_30d: number; expecting: number }
  active: { today: number; d7: number; d30: number }
  funnel: { started: number; with_diary: number; marked: number; paid: number }
  access: { paid: number; trial: number; free: number; gift: number; admin: number }
  payments: {
    count: number; stars_total: number; stars_30d: number
    by_plan: Record<'month' | 'year', { count: number; stars: number }>
  }
  diaries: { total: number; shared: number }
  records: { sleeps: number; care: number }
  referrals: { invited: number; rewarded: number }
  new_by_day: DayCount[]
  active_by_day: DayCount[]
}
interface UserRow {
  id: number; first_name: string; username: string | null; joined: string
  access: 'admin' | 'gift' | 'paid' | 'trial' | 'free'; until: string | null; diaries: number; last_mark: string | null
}

const PAGE = 30
const ACCESS: Record<UserRow['access'], string> = {
  paid: '⭐ Подписка', trial: '🎁 Пробный / бонус', free: 'Бесплатная версия',
  gift: '💝 Бесплатный доступ', admin: '🔑 Администратор',
}
const num = (n: number) => n.toLocaleString('ru-RU')
const day = (iso: string) => new Date(iso).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', year: '2-digit' })

function Tile({ label, value, note }: { label: string; value: number; note?: string }) {
  return (
    <div className="stat">
      <div className="label">{label}</div>
      <div className="value">{num(value)}</div>
      {note && <div className="norm">{note}</div>}
    </div>
  )
}

/** Строки «подпись — полоса — число»; доля считается от total */
function Bars({ rows, total }: { rows: [string, number][]; total: number }) {
  return (
    <div className="stack">
      {rows.map(([label, n]) => {
        const pct = total ? Math.round((n / total) * 100) : 0
        return (
          <div key={label}>
            <div className="row between small"><span>{label}</span><span><b>{num(n)}</b> <span className="muted">· {pct}%</span></span></div>
            <div className="progress"><div style={{ width: `${pct}%`, background: 'var(--night)' }} /></div>
          </div>
        )
      })}
    </div>
  )
}

function Card({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return <div className="card"><h3>{title} {sub && <small>{sub}</small>}</h3>{children}</div>
}

export default function AdminPage() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [users, setUsers] = useState<UserRow[]>([])
  const [total, setTotal] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setBusy(true)
    try {
      const tz = encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone)
      const [s, u] = await Promise.all([
        api<Stats>(`/admin/stats?tz=${tz}`),
        api<{ total: number; users: UserRow[] }>(`/admin/users?limit=${PAGE}`),
      ])
      setStats(s)
      setUsers(u.users)
      setTotal(u.total)
      setError(null)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const more = async () => {
    setBusy(true)
    try {
      const u = await api<{ total: number; users: UserRow[] }>(`/admin/users?limit=${PAGE}&offset=${users.length}`)
      // Пока листали, мог появиться новый пользователь и сдвинуть страницу — не показываем одного дважды
      setUsers((prev) => [...prev, ...u.users.filter((x) => !prev.some((p) => p.id === x.id))])
      setTotal(u.total)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const head = (
    <div className="row between" style={{ padding: '14px 0 4px' }}>
      <button className="btn ghost" onClick={() => go('settings')}>‹ Назад</button>
      <b>Статистика сервиса</b>
      <button className="btn ghost" onClick={load} disabled={busy} aria-label="Обновить">↻</button>
    </div>
  )
  if (!stats) return <div>{head}<div className="empty">{error || 'Считаем…'}</div></div>

  const { users: u, active, funnel, access, payments, diaries, records, referrals } = stats
  return (
    <div>
      {head}
      {error && <div className="conclusion warn">{error}</div>}
      <div className="grid2" style={{ marginTop: 8 }}>
        <Tile label="Пользователей" value={u.total} note={`сегодня +${num(u.new_today)}`} />
        <Tile label="Новых за 7 дней" value={u.new_7d} note={`за 30 дней ${num(u.new_30d)}`} />
        <Tile label="Активных за 7 дней" value={active.d7} note={`сегодня ${num(active.today)} · за 30 дней ${num(active.d30)}`} />
        <Tile label="Платная подписка" value={access.paid} note={`${num(payments.stars_total)} ⭐ за всё время`} />
      </div>

      <Card title="Новые пользователи" sub="по дням, 30 дней"><DailyCountChart data={stats.new_by_day} name="Новых" /></Card>
      <Card title="Активные пользователи" sub="с отметками">
        <DailyCountChart data={stats.active_by_day} name="Активных" />
      </Card>

      <Card title="Путь пользователя" sub="% от всех">
        <Bars total={funnel.started} rows={[
          ['Открыли бота', funnel.started], ['Есть дневник', funnel.with_diary],
          ['Сделали отметку', funnel.marked], ['Оплатили', funnel.paid],
        ]} />
        {u.expecting > 0 && <p className="small muted">Ещё ждут малыша: {num(u.expecting)}</p>}
      </Card>

      <Card title="Доступ сейчас">
        <Bars total={u.total} rows={[
          [ACCESS.paid, access.paid], [ACCESS.trial, access.trial], [ACCESS.free, access.free],
          [ACCESS.gift, access.gift], [ACCESS.admin, access.admin],
        ]} />
      </Card>

      <Card title="Оплаты" sub="Telegram Stars">
        <div className="grid2">
          <Tile label="Оплат" value={payments.count} note={`${num(payments.stars_total)} ⭐`} />
          <Tile label="Stars за 30 дней" value={payments.stars_30d} />
          <Tile label="Месяц" value={payments.by_plan.month.count} note={`${num(payments.by_plan.month.stars)} ⭐`} />
          <Tile label="Год" value={payments.by_plan.year.count} note={`${num(payments.by_plan.year.stars)} ⭐`} />
        </div>
        <p className="small muted">Возвраты Stars здесь не вычитаются.</p>
      </Card>

      <Card title="Дневники и записи">
        <div className="grid2">
          <Tile label="Дневников" value={diaries.total} note={`семейных: ${num(diaries.shared)}`} />
          <Tile label="Пришли по приглашению" value={referrals.invited} note={`начали дневник: ${num(referrals.rewarded)}`} />
          <Tile label="Записей сна" value={records.sleeps} />
          <Tile label="Записей ухода" value={records.care} />
        </div>
      </Card>

      <Card title="Пользователи" sub={`${num(users.length)} из ${num(total)}`}>
        {users.map((x) => (
          <div key={x.id} className="list-item">
            <div className="grow" style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
              <b>{x.first_name || 'Без имени'}</b> {x.username && <span className="muted">@{x.username}</span>}
              <div className="small muted">
                ID {x.id} · с {day(x.joined)} · дневников: {x.diaries}<br />
                {x.last_mark ? `последняя отметка ${day(x.last_mark)}` : 'отметок нет'}
              </div>
            </div>
            <div className="small" style={{ textAlign: 'right' }}>
              {ACCESS[x.access]}{x.until && <div className="muted">до {day(x.until)}</div>}
            </div>
          </div>
        ))}
        {users.length < total && <button className="btn block" style={{ marginTop: 10 }} onClick={more} disabled={busy}>Показать ещё</button>}
      </Card>
    </div>
  )
}

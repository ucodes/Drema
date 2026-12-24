import { useState } from 'react'
import Sheet, { Switch } from '../components/Sheet'
import { api } from '../lib/api'
import {
  CARE_ICON, CARE_LABEL, dur, GENDER_VERB, hm, isoToLocalDate, isoToLocalTime, localToIso, mmToHHMM, todayIn, WINDOW_LABEL,
} from '../lib/format'
import { go } from '../lib/router'
import { useApp } from '../lib/store'
import { confirmDialog, haptic } from '../lib/telegram'
import type { Child, SleepRec } from '../lib/types'

const WIDGETS: { key: string; title: string }[] = [
  { key: 'poll', title: 'Опрос дня и ночи' },
  { key: 'add', title: 'Дописать сны' },
  { key: 'window', title: 'Личное окно' },
  { key: 'remaining', title: 'Осталось выгулять' },
  { key: 'review', title: 'Разбор режима (раз в неделю)' },
  { key: 'feed', title: 'Лента дня' },
  { key: 'detail', title: 'Детализация дня' },
  { key: 'yesterday', title: 'Итоги вчера и советы' },
]

export default function SleepPage() {
  const { me, child, home, refresh, refreshMe, toast } = useApp()
  const [layoutOpen, setLayoutOpen] = useState(false)
  const [edit, setEdit] = useState<SleepRec | null>(null)
  const [busy, setBusy] = useState(false)
  if (!child || !me) return null
  if (!home) return <div className="empty">Загружаем…</div>

  const hidden = new Set(me.prefs.hidden_widgets || [])
  const show = (k: string) => !hidden.has(k)
  const tz = child.timezone
  const st = home.status

  const act = async (path: string, ok?: string) => {
    setBusy(true)
    try {
      const r = await api<any>(`/children/${child.id}${path}`, { body: {} })
      haptic('success')
      toast(r?.message || ok || 'Готово')
      await refresh()
    } catch (e) {
      haptic('error')
      toast((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const sleeping = st.state === 'sleeping'
  const nightWaking = st.state === 'night_waking'
  const nightOpen = (sleeping || nightWaking) && st.kind === 'night'

  const saveLayout = async (list: string[]) => {
    await api('/me', { method: 'PATCH', body: { prefs: { hidden_widgets: list } } })
    await refreshMe()
  }

  return (
    <div>
      {home.past_banner && (
        <div className="banner" onClick={() => go('past')}>
          <span style={{ fontSize: 28 }}>📝</span>
          <div className="text"><b>Перенесите прошлые дни</b><div className="small muted">Так подсказки станут точнее с первого дня</div></div>
          <span>›</span>
        </div>
      )}

      {/* Большая кнопка */}
      <div style={{ marginTop: 8 }}>
        {nightWaking ? (
          <button className="big-button sleep" disabled={busy} onClick={() => act('/sleep/toggle')}>
            😴 {GENDER_VERB.fellAgain(child.gender)}
            <small>ночное пробуждение с {hm(st.since, tz)}</small>
          </button>
        ) : sleeping ? (
          <button className="big-button wake" disabled={busy} onClick={() => act('/sleep/toggle')}>
            ☀️ {GENDER_VERB.woke(child.gender)}
            <small>{st.kind === 'night' ? 'ночной сон' : 'спит'} с {hm(st.since, tz)}</small>
          </button>
        ) : (
          <button className="big-button sleep" disabled={busy} onClick={() => act('/sleep/toggle')}>
            😴 {GENDER_VERB.fell(child.gender)}
            <small>{home.suggestion ? `${home.suggestion.is_night ? 'на ночь' : 'следующий сон'} ~в ${hm(home.suggestion.at, tz)}` :
              st.state === 'settling' ? `укладываем с ${hm(st.since, tz)}` : 'нажмите, когда малыш уснёт'}</small>
          </button>
        )}
        <div className="row" style={{ marginTop: 8 }}>
          {!sleeping && !nightWaking && st.state !== 'settling' && (
            <button className="btn block" disabled={busy} onClick={() => act('/sleep/settle', 'Спокойного укладывания')}>🧸 Укладываем</button>
          )}
          {nightOpen && sleeping && (
            <button className="btn block" disabled={busy} onClick={() => act('/sleep/short-waking', 'Отметила короткое пробуждение')}>👀 На пару минут</button>
          )}
          {nightWaking && st.sleep_id && (
            <button className="btn block" disabled={busy} onClick={() => act(`/sleeps/${st.sleep_id}/morning`, 'Доброе утро!')}>☀️ Это уже утро</button>
          )}
        </div>
      </div>

      {show('poll') && home.polls.map((p) => <PollCard key={p.part + p.date} childId={child.id} poll={p} />)}

      {show('yesterday') && home.show_yesterday && home.yesterday && (
        <div className="card">
          <h3>Итоги вчера <small>до первого сна</small></h3>
          <div className="grid2">
            <div className="stat"><div className="label">Сон за сутки</div><div className="value">{dur(home.yesterday.total_min)}</div></div>
            <div className="stat"><div className="label">Ночь</div><div className="value">{dur(home.yesterday.night_min)}</div></div>
            <div className="stat"><div className="label">Днём · снов</div><div className="value">{dur(home.yesterday.day_min)} · {home.yesterday.naps}</div></div>
            <div className="stat"><div className="label">Самый длинный кусок</div><div className="value">{dur(home.yesterday.longest_min)}</div></div>
          </div>
          {home.tips.length > 0 && <div className="stack" style={{ marginTop: 10 }}>{home.tips.map((t) => <div key={t} className="conclusion warn">💡 {t}</div>)}</div>}
        </div>
      )}

      {show('window') && (
        <div className="card">
          <h3>Личное окно <small>{home.windows_based_on === 'personal' ? 'по ритму малыша' : home.looking ? 'присматриваюсь · по возрасту' : 'по возрасту'}</small></h3>
          {home.plan.length > 0 ? (
            <div>
              {home.plan.map((p, i) => (
                <div key={i} className="row between" style={{ padding: '6px 0', borderBottom: '1px solid var(--line)' }}>
                  <span className={`wchip ${p.type}`}>{WINDOW_LABEL[p.type]}</span>
                  <span className="small">
                    {p.done ? <>✓ было {dur(p.actual)}</> : <>~{dur(p.planned)} → сон ~в <b>{mmToHHMM(p.sleep_at)}</b></>}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="grid2">
              {Object.entries(home.windows).map(([k, v]) => (
                <div key={k} className="stat"><div className="label">{WINDOW_LABEL[k]}</div><div className="value">{dur(v, true)}</div></div>
              ))}
            </div>
          )}
          {!home.premium && <p className="small muted">План окон на весь день — по подписке.</p>}
          {home.special.length > 0 && <div className="conclusion warn">🗓 Особый день: окна чуть короче, подсказки мягче.</div>}
          <p className="small muted" style={{ marginBottom: 0 }}>Ориентир, а не медицинская рекомендация.</p>
        </div>
      )}

      {show('remaining') && home.day.day_wake && (
        <div className="card">
          <h3>Осталось выгулять</h3>
          <div className="row between"><span className="muted small">Бодрствует за день</span><b>{dur(home.day.awake_min)} из ~{dur(home.day.expected_awake_min)}</b></div>
          <div className="progress" style={{ height: 10 }}>
            <div style={{ width: `${Math.min(100, (home.day.awake_min / Math.max(1, home.day.expected_awake_min)) * 100)}%` }} />
          </div>
          <p className="small" style={{ marginBottom: 0 }}>
            {home.day.remaining_min > 0 ? <>До ночи ещё ~<b>{dur(home.day.remaining_min)}</b> бодрствования. Дневной сон сегодня: {dur(home.day.sleep_today_min)}.</>
              : <>Обычная норма бодрствования на сегодня набрана — ночь уже близко 🌙</>}
          </p>
        </div>
      )}

      {show('review') && home.weekly_review && (
        <div className="card">
          <h3>Разбор режима <small>неделя {home.weekly_review.week}</small></h3>
          {Object.values(home.weekly_review.conclusions).map((c) => <div key={c} className="conclusion">{c}</div>)}
          {home.weekly_review.insights.map((c) => <p key={c} className="small">• {c}</p>)}
          <button className="btn ghost block" onClick={() => go('stats')}>Вся статистика</button>
        </div>
      )}

      {show('add') && <AddSleepsCard child={child} onDone={refresh} />}

      {show('detail') && home.today && (
        <div className="card">
          <h3>Детализация дня</h3>
          <div className="grid2" style={{ marginBottom: 8 }}>
            <div className="stat"><div className="label">Дневной сон</div><div className="value">{dur(home.today.day_min)}</div></div>
            <div className="stat"><div className="label">Снов</div><div className="value">{home.today.naps}</div></div>
          </div>
          {home.today.windows.map((w, i) => (
            <div key={i} className="row between small" style={{ padding: '4px 0' }}>
              <span className={`wchip ${w.type}`}>{WINDOW_LABEL[w.type]}</span>
              <span>{hm(w.start, tz)}–{hm(w.end, tz)} · <b>{dur(w.minutes)}</b></span>
            </div>
          ))}
        </div>
      )}

      {show('feed') && (
        <div className="card">
          <h3>Лента дня</h3>
          <Feed child={child} sleeps={home.timeline.sleeps} care={home.timeline.care} onEdit={setEdit} />
        </div>
      )}

      <button className="btn ghost block" onClick={() => setLayoutOpen(true)}>⚙️ Вид вкладки «Сон»</button>

      {layoutOpen && <LayoutSheet hidden={[...hidden]} onClose={() => setLayoutOpen(false)} onSave={saveLayout} />}
      {edit && <EditSleepSheet child={child} sleep={edit} onClose={() => setEdit(null)} onSaved={async () => { setEdit(null); await refresh() }} />}
    </div>
  )
}

function PollCard({ childId, poll }: { childId: number; poll: { part: string; date: string; question: string } }) {
  const { refresh, toast } = useApp()
  const answer = async (rating: string) => {
    await api(`/children/${childId}/ratings`, { body: { date: poll.date, part: poll.part, rating } })
    toast(rating === 'hard' ? 'Записала. Берегите себя 💛' : 'Спасибо!')
    await refresh()
  }
  return (
    <div className="card">
      <h3>{poll.question}</h3>
      <div className="row">
        <button className="btn block" onClick={() => answer('calm')}>😌 Спокойно</button>
        <button className="btn block" onClick={() => answer('medium')}>😐 Средне</button>
        <button className="btn block" onClick={() => answer('hard')}>😣 Тяжело</button>
      </div>
    </div>
  )
}

function AddSleepsCard({ child, onDone }: { child: Child; onDone: () => Promise<void> }) {
  const { toast } = useApp()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const send = async () => {
    if (!text.trim()) return
    setBusy(true)
    try {
      const r = await api<{ applied: string[]; ambiguous: string[]; recognized: number }>(`/children/${child.id}/sleeps/bulk`, { body: { text } })
      toast(r.applied.length ? `Записала: ${r.applied.length}` : 'Не нашла отметок в тексте')
      if (r.ambiguous.length) toast(`Уточните время: ${r.ambiguous.join('; ')}`)
      setText('')
      await onDone()
    } catch (e) {
      toast((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="card">
      <h3>Дописать сны <button className="small" style={{ color: 'var(--accent)' }} onClick={() => go('past')}>прошлые дни ›</button></h3>
      <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)}
        placeholder={'уснул в 14:20\nпроснулся 10 минут назад\nспал с 13 до 14:30'} />
      <button className="btn primary block" style={{ marginTop: 8 }} disabled={busy} onClick={send}>Записать</button>
    </div>
  )
}

function Feed({ child, sleeps, care, onEdit }: { child: Child; sleeps: SleepRec[]; care: any[]; onEdit: (s: SleepRec) => void }) {
  const tz = child.timezone
  type Item = { at: string; ico: string; text: string; sub?: string; sleep?: SleepRec }
  const items: Item[] = []
  for (const s of sleeps) {
    if (!s.start && s.settle_start) {
      items.push({ at: s.settle_start, ico: '🧸', text: 'Начали укладывать' })
      continue
    }
    if (!s.start) continue
    const label = s.kind === 'night' ? 'Ночной сон' : s.kind === 'evening' ? 'Вечерний сон' : 'Дневной сон'
    const len = s.end ? (new Date(s.end).getTime() - new Date(s.start).getTime()) / 60000 : null
    items.push({ at: s.start, ico: s.kind === 'night' ? '🌙' : '😴', text: `${label}${s.end ? '' : ' — идёт'}`,
      sub: `${hm(s.start, tz)}–${s.end ? hm(s.end, tz) : '…'}${len ? ` · ${dur(len)}` : ''}${s.wakings.length ? ` · пробуждений ${s.wakings.length}` : ''}`, sleep: s })
  }
  for (const c of care) {
    const len = c.end ? (new Date(c.end).getTime() - new Date(c.start).getTime()) / 60000 : null
    items.push({ at: c.start, ico: CARE_ICON[c.type] || '•', text: CARE_LABEL[c.type] || c.type,
      sub: [c.amount_ml ? `${c.amount_ml} мл` : '', len ? dur(len) : c.end === null && ['breast_left', 'breast_right', 'walk'].includes(c.type) ? 'идёт' : ''].filter(Boolean).join(' · ') })
  }
  items.sort((a, b) => b.at.localeCompare(a.at))
  if (!items.length) return <div className="empty small">Сегодня пока нет отметок</div>
  return (
    <div>
      {items.map((it, i) => (
        <div key={i} className="feed-item" onClick={() => it.sleep && onEdit(it.sleep)} style={{ cursor: it.sleep ? 'pointer' : 'default' }}>
          <div className="feed-time">{hm(it.at, tz)}</div>
          <div className="feed-ico">{it.ico}</div>
          <div style={{ flex: 1 }}>
            <div>{it.text}</div>
            {it.sub && <div className="small muted">{it.sub}</div>}
          </div>
          {it.sleep && <span className="muted">✏️</span>}
        </div>
      ))}
    </div>
  )
}

function LayoutSheet({ hidden, onClose, onSave }: { hidden: string[]; onClose: () => void; onSave: (l: string[]) => Promise<void> }) {
  const [list, setList] = useState<string[]>(hidden)
  const toggle = (k: string) => setList((l) => (l.includes(k) ? l.filter((x) => x !== k) : [...l, k]))
  return (
    <Sheet title="Вид вкладки «Сон»" onClose={onClose}>
      {WIDGETS.map((w) => (
        <div key={w.key} className="list-item">
          <span className="grow">{w.title}</span>
          <Switch on={!list.includes(w.key)} onChange={() => toggle(w.key)} />
        </div>
      ))}
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn block" onClick={() => setList([])}>Показать всё</button>
        <button className="btn primary block" onClick={async () => { await onSave(list); onClose() }}>Готово</button>
      </div>
    </Sheet>
  )
}

export function EditSleepSheet({ child, sleep, onClose, onSaved }: { child: Child; sleep: SleepRec; onClose: () => void; onSaved: () => Promise<void> }) {
  const tz = child.timezone
  const { toast } = useApp()
  const [sd, setSd] = useState(sleep.start ? isoToLocalDate(sleep.start, tz) : todayIn(tz))
  const [stt, setSt] = useState(sleep.start ? isoToLocalTime(sleep.start, tz) : '')
  const [ed, setEd] = useState(sleep.end ? isoToLocalDate(sleep.end, tz) : todayIn(tz))
  const [et, setEt] = useState(sleep.end ? isoToLocalTime(sleep.end, tz) : '')
  const [kind, setKind] = useState(sleep.kind)
  const save = async () => {
    try {
      await api(`/children/${child.id}/sleeps/${sleep.id}`, {
        method: 'PATCH',
        body: { start: localToIso(sd, stt, tz), end: et ? localToIso(ed, et, tz) : null, clear_end: !et, kind },
      })
      toast('Сохранено')
      await onSaved()
    } catch (e) {
      toast((e as Error).message)
    }
  }
  const remove = async () => {
    if (!(await confirmDialog('Удалить эту запись сна?'))) return
    await api(`/children/${child.id}/sleeps/${sleep.id}`, { method: 'DELETE' })
    toast('Удалено')
    await onSaved()
  }
  return (
    <Sheet title="Исправить сон" onClose={onClose}>
      <div className="stack">
        <label className="small muted">Уснул(а)</label>
        <div className="grid2"><input type="date" value={sd} onChange={(e) => setSd(e.target.value)} /><input type="time" value={stt} onChange={(e) => setSt(e.target.value)} /></div>
        <label className="small muted">Проснулся(ась) — оставьте пустым, если ещё спит</label>
        <div className="grid2"><input type="date" value={ed} onChange={(e) => setEd(e.target.value)} /><input type="time" value={et} onChange={(e) => setEt(e.target.value)} /></div>
        <div className="seg">
          {(['day', 'evening', 'night'] as const).map((k) => (
            <button key={k} className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>{k === 'day' ? 'Дневной' : k === 'evening' ? 'Вечерний' : 'Ночь'}</button>
          ))}
        </div>
        <button className="btn primary block" onClick={save}>Сохранить</button>
        <button className="btn danger block" onClick={remove}>Удалить</button>
      </div>
    </Sheet>
  )
}

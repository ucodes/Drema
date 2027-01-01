import { ReactNode, useEffect, useRef, useState } from 'react'
import Avatar from '../components/Avatar'
import PaySheet from '../components/PaySheet'
import Sheet, { Switch } from '../components/Sheet'
import { api, isPremiumError, upload } from '../lib/api'
import { hhmmToMin, mmToHHMM, todayIn } from '../lib/format'
import { shrink } from '../lib/image'
import { go } from '../lib/router'
import { useApp } from '../lib/store'
import { addToHomeScreen, confirmDialog, openTelegramLink, shareLink } from '../lib/telegram'

const NOTIFY_LABELS: [string, string][] = [
  ['put_down', 'Пора укладывать'],
  ['forgot', '«Не забыли отметить?»'],
  ['settling_long', 'Укладывание затянулось'],
  ['long_nap', 'Дневной сон затянулся'],
  ['good_morning', 'Доброе утро'],
  ['no_marks', 'Давно нет отметок'],
  ['family', 'Отметки других членов семьи'],
  ['morning_summary', 'Утренняя сводка за ночь'],
  ['polls', 'Опросы «как прошёл день / ночь»'],
]
const LEADS = [5, 10, 15, 20, 30, 45]
const QUIET: [string, string][] = [['22-7', '22–7'], ['23-6', '23–6'], ['21-8', '21–8'], ['off', 'Выкл']]
const SPECIAL: [string, string][] = [['sick', '🤒 Болеет'], ['teeth', '🦷 Зубки'], ['trip', '🧳 Поездка'], ['vaccine', '💉 Прививка'], ['leap', '🌱 Скачок']]

interface Member { id: number; name: string; role: string; joined_at: string }
interface Special { id: number; date: string; kind: string; note: string | null }

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      {children}
    </div>
  )
}

export default function SettingsPage() {
  const { me, child, toast, refreshMe, refresh } = useApp()
  const [pay, setPay] = useState(false)
  const [notify, setNotify] = useState<Record<string, boolean | number> | null>(null)
  const [family, setFamily] = useState<{ me: number; is_creator: boolean; members: Member[] } | null>(null)
  const [specials, setSpecials] = useState<Special[]>([])
  const [sp, setSp] = useState({ date: '', kind: 'sick' })
  const [addChild, setAddChild] = useState(false)
  const [delChild, setDelChild] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [baby, setBaby] = useState({ name: '', gender: '', birth: '', due: '', city: '' })
  const [regime, setRegime] = useState({ wake: '', bed: '', naps: '', strict: false })
  const [nb, setNb] = useState({ name: '', gender: 'm', birth: '' })
  const photoRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!child) return
    setBaby({ name: child.name || '', gender: child.gender || '', birth: child.birth_date || '', due: child.due_date || '', city: child.city || '' })
    setRegime({
      wake: child.regime.desired_wake != null ? mmToHHMM(child.regime.desired_wake) : '',
      bed: child.regime.desired_bedtime != null ? mmToHHMM(child.regime.desired_bedtime) : '',
      naps: child.regime.naps ? String(child.regime.naps) : '',
      strict: !!child.regime.strict,
    })
    setSp({ date: todayIn(child.timezone), kind: 'sick' })
    api(`/children/${child.id}/notify`).then((r) => setNotify(r.notify)).catch(() => null)
    api(`/children/${child.id}/family`).then(setFamily).catch(() => null)
    api<Special[]>(`/children/${child.id}/special-days`).then(setSpecials).catch(() => null)
  }, [child?.id])

  if (!me || !child) return null
  const isCreator = child.role === 'creator'
  const others = family?.members.filter((m) => m.id !== family.me) || []
  const sub = me.subscription

  const saveChild = async (patch: Record<string, unknown>, msg = 'Сохранено') => {
    try {
      await api(`/children/${child.id}`, { method: 'PATCH', body: patch })
      await refreshMe()
      refresh()
      toast(msg)
    } catch (e) {
      toast((e as Error).message)
    }
  }
  const saveMe = async (patch: Record<string, unknown>) => {
    await api('/me', { method: 'PATCH', body: patch })
    await refreshMe()
  }
  const setN = async (k: string, v: boolean | number) => {
    const r = await api(`/children/${child.id}/notify`, { method: 'PUT', body: { [k]: v } })
    setNotify(r.notify)
  }
  const uploadPhoto = async (f: File) => {
    try {
      await upload(`/children/${child.id}/photo`, { file: await shrink(f, 800) })
      await refreshMe()
      toast('Фото обновлено')
    } catch (e) {
      toast((e as Error).message)
    }
  }
  const addSpecial = async () => {
    try {
      await api(`/children/${child.id}/special-days`, { body: sp })
      setSpecials(await api(`/children/${child.id}/special-days`))
      refresh()
      toast('Отметила — окна бодрствования на этот день будут мягче')
    } catch (e) {
      if (isPremiumError(e)) setPay(true)
      else toast((e as Error).message)
    }
  }
  const delSpecial = async (id: number) => {
    await api(`/children/${child.id}/special-days/${id}`, { method: 'DELETE' })
    setSpecials(specials.filter((s) => s.id !== id))
    refresh()
  }
  const invite = async () => {
    try {
      const r = await api<{ link: string }>(`/children/${child.id}/family/invite`, { body: {} })
      shareLink(r.link, `Присоединяйся к дневнику сна ${child.name || 'малыша'} в «Дрёме»`)
    } catch (e) {
      if (isPremiumError(e)) setPay(true)
      else toast((e as Error).message)
    }
  }
  const removeMember = async (m: Member) => {
    if (!(await confirmDialog(`Удалить ${m.name} из дневника?`))) return
    try {
      await api(`/children/${child.id}/family/${m.id}`, { method: 'DELETE' })
      setFamily(await api(`/children/${child.id}/family`))
    } catch (e) {
      toast((e as Error).message)
    }
  }
  const leaveDiary = async () => {
    if (!(await confirmDialog('Выйти из этого дневника? Вернуться можно только по новому приглашению.'))) return
    const r = await api(`/children/${child.id}/family/leave`, { body: {} })
    toast(r.message)
    await refreshMe()
    go('sleep')
  }
  const deleteDiary = async () => {
    setDeleting(true)
    try {
      const r = await api(`/children/${child.id}`, { method: 'DELETE' })
      setDelChild(false)
      toast(r.message)
      await refreshMe()
      go('sleep')
    } catch (e) {
      toast((e as Error).message)
    } finally {
      setDeleting(false)
    }
  }
  const createChild = async () => {
    try {
      const c = await api(`/children`, { body: { name: nb.name || null, gender: nb.gender, birth_date: nb.birth || null, timezone: child.timezone } })
      await api('/me/active-child', { body: { child_id: c.id } })
      setAddChild(false)
      await refreshMe()
      refresh()
      toast('Дневник создан')
    } catch (e) {
      toast((e as Error).message)
    }
  }
  const saveRegime = () =>
    saveChild({
      regime: {
        desired_wake: hhmmToMin(regime.wake) ?? undefined,
        desired_bedtime: hhmmToMin(regime.bed) ?? undefined,
        naps: regime.naps ? Number(regime.naps) : undefined,
        strict: regime.strict,
      },
    }, 'Режим сохранён — прогнозы учтут его')

  return (
    <div>
      <Section title="Доступ">
        <div className="row between">
          <div>
            <b>{sub.unlimited ? 'Бессрочный доступ' : sub.active ? (sub.plan === 'trial' ? 'Пробный период' : 'Подписка активна') : 'Бесплатная версия'}</b>
            <div className="small muted">
              {sub.unlimited ? 'Все функции открыты, оплата не нужна' : sub.active && sub.until ? `до ${new Date(sub.until).toLocaleDateString('ru-RU')} · осталось дней: ${sub.days_left}` : 'Базовые отметки сна доступны всегда'}
            </div>
          </div>
          {!sub.unlimited && <button className="btn primary" onClick={() => setPay(true)}>{sub.active ? 'Продлить' : 'Оформить'}</button>}
        </div>
        {!sub.unlimited && <p className="small muted">Автосписаний нет: продление только по вашему желанию.</p>}
        {me.is_admin && <button className="list-item" onClick={() => go('admin')}><span className="grow">📈 Статистика сервиса</span>›</button>}
      </Section>

      <Section title="О малыше">
        <div className="row" style={{ marginBottom: 10 }}>
          <Avatar child={child} size={64} />
          {isCreator ? (
            <>
              <input ref={photoRef} type="file" accept="image/*" style={{ display: 'none' }} onChange={(e) => {
                const f = e.target.files?.[0]
                e.target.value = '' // чтобы тот же снимок можно было выбрать ещё раз
                if (f) uploadPhoto(f)
              }} />
              <button className="btn" onClick={() => photoRef.current?.click()}>📷 Сменить фото</button>
            </>
          ) : (
            <span className="small muted">Фото меняет создатель дневника</span>
          )}
        </div>
        <div className="stack">
          <input placeholder="Имя" value={baby.name} onChange={(e) => setBaby({ ...baby, name: e.target.value })} />
          <div className="seg">
            <button className={baby.gender === 'm' ? 'on' : ''} onClick={() => setBaby({ ...baby, gender: 'm' })}>Мальчик</button>
            <button className={baby.gender === 'f' ? 'on' : ''} onClick={() => setBaby({ ...baby, gender: 'f' })}>Девочка</button>
          </div>
          <label className="small muted">Дата рождения</label>
          <input type="date" value={baby.birth} max={todayIn(child.timezone)} onChange={(e) => setBaby({ ...baby, birth: e.target.value })} />
          <label className="small muted">ПДР — для недоношенных малышей (возраст будет считаться скорректированным)</label>
          <input type="date" value={baby.due} onChange={(e) => setBaby({ ...baby, due: e.target.value })} />
          <label className="small muted">Город — по нему определяется часовой пояс ({child.timezone})</label>
          <input placeholder="Например, Казань" value={baby.city} onChange={(e) => setBaby({ ...baby, city: e.target.value })} />
          <button
            className="btn primary block"
            onClick={() =>
              saveChild({
                name: baby.name,
                gender: baby.gender || undefined,
                birth_date: baby.birth || undefined,
                due_date: baby.due || undefined,
                clear_due_date: !baby.due && !!child.due_date,
                city: baby.city && baby.city !== child.city ? baby.city : undefined,
              })
            }
          >
            Сохранить
          </button>
        </div>
      </Section>

      <Section title="Режим">
        <p className="small muted">Если хотите прийти к определённому распорядку — прогнозы будут мягко подтягивать к нему.</p>
        <div className="grid2">
          <div><label className="small muted">Подъём</label><input type="time" value={regime.wake} onChange={(e) => setRegime({ ...regime, wake: e.target.value })} /></div>
          <div><label className="small muted">Отбой</label><input type="time" value={regime.bed} onChange={(e) => setRegime({ ...regime, bed: e.target.value })} /></div>
        </div>
        <div className="row between" style={{ marginTop: 8 }}>
          <span>Дневных снов</span>
          <div className="seg">
            {['', '1', '2', '3', '4'].map((n) => (
              <button key={n} className={regime.naps === n ? 'on' : ''} onClick={() => setRegime({ ...regime, naps: n })}>{n || 'авто'}</button>
            ))}
          </div>
        </div>
        <div className="list-item">
          <span className="grow">Строгий режим (по часам, а не по окнам)</span>
          <Switch on={regime.strict} onChange={(v) => setRegime({ ...regime, strict: v })} />
        </div>
        <button className="btn block" onClick={saveRegime}>Сохранить режим</button>
      </Section>

      <Section title="Особые дни">
        <p className="small muted">Болезнь, зубки, поездка — в такие дни «Дрёма» сокращает окна бодрствования и не ругает статистику.</p>
        <div className="grid2">
          <input type="date" value={sp.date} max={todayIn(child.timezone)} onChange={(e) => setSp({ ...sp, date: e.target.value })} />
          <select value={sp.kind} onChange={(e) => setSp({ ...sp, kind: e.target.value })}>
            {SPECIAL.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
        <button className="btn block" style={{ marginTop: 8 }} onClick={addSpecial}>Отметить день</button>
        {specials.slice(0, 10).map((s) => (
          <div key={s.id} className="list-item">
            <span className="grow">{new Date(`${s.date}T12:00:00`).toLocaleDateString('ru-RU')} · {SPECIAL.find(([k]) => k === s.kind)?.[1] || s.kind}</span>
            <button className="btn ghost" onClick={() => delSpecial(s.id)}>✕</button>
          </div>
        ))}
      </Section>

      <Section title="Прошлые дни">
        <button className="list-item" onClick={() => go('past')}>
          <span className="grow">Дописать или поправить сны, импорт CSV</span>›
        </button>
      </Section>

      <Section title="Уведомления">
        <div className="list-item">
          <span className="grow"><b>Выключить всё</b></span>
          <Switch on={me.notify_all_off} onChange={(v) => saveMe({ notify_all_off: v })} />
        </div>
        {!me.notify_all_off && notify && (
          <>
            {NOTIFY_LABELS.map(([k, l]) => (
              <div key={k} className="list-item">
                <span className="grow">{l}</span>
                <Switch on={!!notify[k]} onChange={(v) => setN(k, v)} />
              </div>
            ))}
            <div style={{ margin: '10px 0' }}>
              <div className="small muted">Напоминать «пора укладывать» за, мин</div>
              <div className="seg">
                {LEADS.map((m) => (
                  <button key={m} className={notify.put_down_lead === m ? 'on' : ''} onClick={() => setN('put_down_lead', m)}>{m}</button>
                ))}
              </div>
            </div>
            <div>
              <div className="small muted">Тихие часы — ночью только важное, без звука</div>
              <div className="seg">
                {QUIET.map(([k, l]) => (
                  <button key={k} className={me.quiet_hours === k ? 'on' : ''} onClick={() => saveMe({ quiet_hours: k })}>{l}</button>
                ))}
              </div>
            </div>
          </>
        )}
      </Section>

      <Section title="Оформление">
        <div className="seg">
          {[['auto', 'Как в Telegram'], ['dark', 'Ночная'], ['light', 'Дневная']].map(([k, l]) => (
            <button key={k} className={me.theme === k ? 'on' : ''} onClick={() => saveMe({ theme: k })}>{l}</button>
          ))}
        </div>
        <button
          className="list-item"
          onClick={() => {
            if (!addToHomeScreen()) toast('Откройте меню Telegram (⋮) у мини-приложения → «Добавить на экран „Домой“»')
          }}
        >
          <span className="grow">📱 Установить на телефон (иконка на рабочем столе)</span>›
        </button>
      </Section>

      <Section title="Семья">
        {family?.members.map((m) => (
          <div key={m.id} className="list-item">
            <span className="grow">{m.name}{m.id === family.me ? ' (вы)' : ''} <span className="small muted">{m.role === 'creator' ? '· создатель' : ''}</span></span>
            {family.is_creator && m.id !== family.me && <button className="btn ghost" onClick={() => removeMember(m)}>Удалить</button>}
          </div>
        ))}
        <button className="btn primary block" style={{ marginTop: 8 }} onClick={invite}>👨‍👩‍👧 Пригласить в дневник</button>
        {!isCreator && <button className="btn ghost block" onClick={leaveDiary}>Выйти из дневника</button>}
        {isCreator && <button className="btn ghost danger block" style={{ marginTop: 8 }} onClick={() => setDelChild(true)}>🗑 Удалить дневник</button>}
      </Section>

      <Section title="Ещё">
        <button className="list-item" onClick={() => setAddChild(true)}><span className="grow">➕ Добавить ещё ребёнка</span>›</button>
        <button className="list-item" onClick={() => shareLink(me.referral_link, 'Дневник сна малыша «Дрёма» — подсказывает, когда укладывать. Попробуй!')}>
          <span className="grow">🎁 Пригласить друга — +3 дня доступа вам обоим</span>›
        </button>
        <button className="list-item" onClick={() => go('features')}><span className="grow">✨ Что умеет бот и что нового</span>›</button>
        <button className="list-item" onClick={() => openTelegramLink(me.bot_link)}><span className="grow">✉️ Написать нам</span>›</button>
        <div className="small muted" style={{ marginTop: 8 }}>
          <a href="/legal/terms.html" target="_blank" rel="noreferrer">Условия</a> · <a href="/legal/privacy.html" target="_blank" rel="noreferrer">Конфиденциальность</a>
        </div>
      </Section>

      {addChild && (
        <Sheet title="Новый дневник" onClose={() => setAddChild(false)}>
          <div className="stack">
            <input placeholder="Имя" value={nb.name} onChange={(e) => setNb({ ...nb, name: e.target.value })} />
            <div className="seg">
              <button className={nb.gender === 'm' ? 'on' : ''} onClick={() => setNb({ ...nb, gender: 'm' })}>Мальчик</button>
              <button className={nb.gender === 'f' ? 'on' : ''} onClick={() => setNb({ ...nb, gender: 'f' })}>Девочка</button>
            </div>
            <input type="date" value={nb.birth} max={todayIn(child.timezone)} onChange={(e) => setNb({ ...nb, birth: e.target.value })} />
            <button className="btn primary block" onClick={createChild}>Создать</button>
          </div>
        </Sheet>
      )}
      {delChild && (
        <Sheet title="Удалить дневник?" onClose={() => setDelChild(false)}>
          <div className="stack">
            <p>Дневник <b>{child.name || 'Малыш'}</b> будет удалён навсегда: сон, уход, рост, зубки, заметки и фото. Восстановить записи будет нельзя.</p>
            {others.length > 0 && <p>Он исчезнет и у остальных участников: {others.map((m) => m.name).join(', ')}.</p>}
            <button className="btn danger block" onClick={deleteDiary} disabled={deleting}>Удалить навсегда</button>
            <button className="btn ghost block" onClick={() => setDelChild(false)} disabled={deleting}>Отмена</button>
          </div>
        </Sheet>
      )}
      {pay && <PaySheet onClose={() => { setPay(false); refreshMe() }} />}
    </div>
  )
}

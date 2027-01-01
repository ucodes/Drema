// Форматирование времени в часовом поясе ребёнка и длительностей по-русски

export function dur(min: number | null | undefined, short = false): string {
  if (min === null || min === undefined || Number.isNaN(min)) return '—'
  const total = Math.max(0, Math.round(min))
  const h = Math.floor(total / 60)
  const m = total % 60
  if (short) return `${h}:${String(m).padStart(2, '0')}`
  if (h && m) return `${h} ч ${m} мин`
  if (h) return `${h} ч`
  return `${m} мин`
}

export function hm(iso: string | Date | null | undefined, tz: string): string {
  if (!iso) return '—'
  const d = typeof iso === 'string' ? new Date(iso) : iso
  return new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit', timeZone: tz }).format(d)
}

export function dayLabel(isoDate: string): string {
  const d = new Date(`${isoDate}T12:00:00`)
  return new Intl.DateTimeFormat('ru-RU', { weekday: 'short', day: 'numeric' }).format(d)
}

export function dateLabel(isoDate: string): string {
  const d = new Date(`${isoDate}T12:00:00`)
  return new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long' }).format(d)
}

export function monthLabel(ym: string): string {
  const d = new Date(`${ym}-15T12:00:00`)
  const s = new Intl.DateTimeFormat('ru-RU', { month: 'long', year: 'numeric' }).format(d)
  return s.charAt(0).toUpperCase() + s.slice(1)
}

export function minutesSince(iso: string | null | undefined, now = Date.now()): number {
  if (!iso) return 0
  return (now - new Date(iso).getTime()) / 60000
}

export function mmToHHMM(m: number | null | undefined): string {
  if (m === null || m === undefined) return '—'
  const v = ((Math.round(m) % 1440) + 1440) % 1440
  return `${String(Math.floor(v / 60)).padStart(2, '0')}:${String(v % 60).padStart(2, '0')}`
}

export function hhmmToMin(s: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s.trim())
  if (!m) return null
  return (Number(m[1]) * 60 + Number(m[2])) % 1440
}

/** Локальная дата ребёнка в формате YYYY-MM-DD */
export function todayIn(tz: string, d = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d)
  return parts
}

/** Полных месяцев между датами YYYY-MM-DD */
export function monthsBetween(from: string, to: string): number {
  const [y1, m1, d1] = from.split('-').map(Number)
  const [y2, m2, d2] = to.split('-').map(Number)
  return Math.max(0, (y2 - y1) * 12 + (m2 - m1) - (d2 < d1 ? 1 : 0))
}

/** Локальные дата+время ребёнка → ISO UTC. Работает для любых IANA-зон через подбор смещения. */
export function localToIso(date: string, time: string, tz: string): string {
  const [y, mo, d] = date.split('-').map(Number)
  const [h, mi] = time.split(':').map(Number)
  const guess = Date.UTC(y, mo - 1, d, h, mi)
  const offset = tzOffsetMinutes(tz, new Date(guess))
  let ts = guess - offset * 60000
  const offset2 = tzOffsetMinutes(tz, new Date(ts))
  if (offset2 !== offset) ts = guess - offset2 * 60000
  return new Date(ts).toISOString()
}

export function tzOffsetMinutes(tz: string, at: Date): number {
  const f = new Intl.DateTimeFormat('en-US', {
    timeZone: tz, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  })
  const p = Object.fromEntries(f.formatToParts(at).map((x) => [x.type, x.value]))
  const asUtc = Date.UTC(Number(p.year), Number(p.month) - 1, Number(p.day), Number(p.hour), Number(p.minute))
  return Math.round((asUtc - Math.floor(at.getTime() / 60000) * 60000) / 60000)
}

/** ISO → «HH:MM» в зоне ребёнка (для полей ввода времени) */
export function isoToLocalTime(iso: string, tz: string): string {
  return hm(iso, tz)
}

export function isoToLocalDate(iso: string, tz: string): string {
  return todayIn(tz, new Date(iso))
}

export const GENDER_VERB = {
  fell: (g?: string | null) => (g === 'm' ? 'Уснул' : g === 'f' ? 'Уснула' : 'Уснул(а)'),
  woke: (g?: string | null) => (g === 'm' ? 'Проснулся' : g === 'f' ? 'Проснулась' : 'Проснулся(ась)'),
  fellAgain: (g?: string | null) => (g === 'm' ? 'Снова уснул' : g === 'f' ? 'Снова уснула' : 'Снова уснул(а)'),
  wokeNight: (g?: string | null) => (g === 'm' ? 'проснулся' : g === 'f' ? 'проснулась' : 'проснулся(ась)'),
}

export const WINDOW_LABEL: Record<string, string> = {
  first: 'Первое окно',
  regular: 'Дневное окно',
  after_short: 'После короткого сна',
  before_night: 'Перед ночью',
}

export const CARE_LABEL: Record<string, string> = {
  breast_left: 'Левая грудь',
  breast_right: 'Правая грудь',
  bottle: 'Бутылочка',
  solid: 'Прикорм',
  diaper_wet: 'Мокрый подгузник',
  diaper_dirty: 'Грязный подгузник',
  diaper_mixed: 'Подгузник',
  walk: 'Прогулка',
  bath: 'Купание',
  pump: 'Сцеживание',
  medicine: 'Лекарство',
}

export const CARE_ICON: Record<string, string> = {
  breast_left: '🤱', breast_right: '🤱', bottle: '🍼', solid: '🥣', diaper_wet: '💧', diaper_dirty: '💩',
  diaper_mixed: '🧷', walk: '🌳', bath: '🛁', pump: '🫙', medicine: '💊',
}

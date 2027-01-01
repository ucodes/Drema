export interface Child {
  id: number
  name: string | null
  gender: 'm' | 'f' | null
  birth_date: string | null
  due_date: string | null
  timezone: string
  city: string | null
  goals: string[]
  bedtime_from: number | null
  bedtime_to: number | null
  wake_from: number | null
  wake_to: number | null
  regime: { desired_wake?: number; desired_bedtime?: number; naps?: number; strict?: boolean }
  age_text: string
  photo_v: string | null // версия фото: меняется при каждой замене
  role: 'creator' | 'member' | null
  created_by_id: number
}

export interface Me {
  id: number
  first_name: string
  theme: 'light' | 'dark' | 'auto'
  prefs: { hidden_widgets?: string[]; [k: string]: unknown }
  quiet_hours: string
  notify_all_off: boolean
  onboarding_done: boolean
  children: Child[]
  active_child_id: number | null
  subscription: { plan: string | null; until: string | null; days_left: number | null; active: boolean; unlimited: boolean }
  is_admin: boolean
  referral_link: string
  bot_link: string
}

export interface Waking { id: number; start: string; end: string | null; short: boolean }
export interface SleepRec {
  id: number
  kind: 'day' | 'night' | 'evening'
  start: string | null
  end: string | null
  settle_start: string | null
  source: string
  wakings: Waking[]
}
export interface CareRec {
  id: number
  type: string
  start: string
  end: string | null
  amount_ml: number | null
  note: string | null
  data: Record<string, unknown>
}
export interface Suggestion { at: string; window_min: number; type: string; is_night: boolean; based_on: string }
export interface DayBrief {
  date: string
  total_min: number | null
  night_min: number | null
  day_min: number
  naps: number
  awake_min: number
  wakings: number
  longest_min: number | null
  windows: { start: string; end: string; minutes: number; type: string }[]
}
export interface PlanItem { type: string; planned: number; start: number; actual?: number; sleep_at?: number; done: boolean }

export interface Home {
  child_id: number
  premium: boolean
  days_left: number | null // null — бессрочный доступ
  status: { state: string; text: string; since: string | null; minutes: number | null; sleep_id: number | null; kind: string | null }
  day: { awake_min: number; expected_awake_min: number; remaining_min: number; sleep_today_min: number; day_wake: string | null }
  suggestion: Suggestion | null
  windows: Record<string, number>
  windows_based_on: 'personal' | 'norm'
  looking: boolean
  special: string[]
  plan: PlanItem[]
  timeline: { sleeps: SleepRec[]; care: CareRec[] }
  today: DayBrief | null
  yesterday: DayBrief | null
  show_yesterday: boolean
  tips: string[]
  polls: { part: 'day' | 'night'; date: string; question: string }[]
  weekly_review: { week: number; conclusions: Record<string, string>; insights: string[]; cards: any } | null
  past_banner: boolean
  open_care: CareRec[]
  norm: { wake_window: Record<string, [number, number]>; total_sleep: [number, number]; naps: [number, number] }
  server_now: string
}

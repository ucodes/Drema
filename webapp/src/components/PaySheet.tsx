import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useApp } from '../lib/store'
import { haptic, openInvoice } from '../lib/telegram'
import Sheet from './Sheet'

interface Plan { days: number; stars: number; title: string }

export default function PaySheet({ onClose }: { onClose: () => void }) {
  const { me, refreshMe, toast } = useApp()
  const [plans, setPlans] = useState<Record<string, Plan> | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  useEffect(() => {
    api<{ plans: Record<string, Plan> }>('/config').then((c) => setPlans(c.plans)).catch(() => setPlans({}))
  }, [])

  const buy = async (plan: string) => {
    setBusy(plan)
    try {
      const { link } = await api<{ link: string }>('/subscription/invoice', { body: { plan } })
      openInvoice(link, async (status) => {
        if (status === 'paid') {
          haptic('success')
          toast('Спасибо! Подписка продлена 💛')
          await refreshMe()
          onClose()
        }
      })
    } catch (e) {
      toast((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  return (
    <Sheet title="⭐ Тарифы Дрёмы" onClose={onClose}>
      <p className="muted small">
        Оплата через Telegram Stars, <b>без автосписаний</b>. {me?.subscription.until &&
          `Сейчас доступ до ${new Date(me.subscription.until).toLocaleDateString('ru-RU')}.`}
      </p>
      <div className="stack">
        {plans && Object.entries(plans).map(([key, p]) => (
          <button key={key} className="btn block primary" disabled={!!busy} onClick={() => buy(key)}>
            {key === 'year' ? 'Год' : 'Месяц'} — {p.stars} ⭐ {key === 'year' && <span className="pill">выгоднее</span>}
          </button>
        ))}
      </div>
      <div className="card">
        <b>По подписке</b>
        <p className="small muted">Статистика и все графики, подсказки «пора укладывать», семейный дневник, уход,
          развитие, альбом, PDF для врача.</p>
        <b>Бесплатно навсегда</b>
        <p className="small muted">Отметки сна, живой статус и «когда укладывать».</p>
      </div>
      <p className="small muted">🎁 +3 дня за каждую подругу, которая начнёт вести дневник по вашей ссылке (Настройки → Пригласить подругу).</p>
    </Sheet>
  )
}

export function Paywall({ what }: { what: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="card" style={{ textAlign: 'center' }}>
      <div style={{ fontSize: 40 }}>⭐</div>
      <h3 style={{ justifyContent: 'center' }}>{what} — по подписке</h3>
      <p className="muted small">Базовые отметки сна и статус остаются бесплатными.</p>
      <button className="btn primary" onClick={() => setOpen(true)}>Оформить подписку</button>
      {open && <PaySheet onClose={() => setOpen(false)} />}
    </div>
  )
}

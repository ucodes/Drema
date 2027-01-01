import { useEffect, useRef, useState } from 'react'
import { api, fetchBlob, isPremiumError, upload } from '../lib/api'
import { monthsBetween, todayIn } from '../lib/format'
import { albumFiles } from '../lib/image'
import { useApp } from '../lib/store'
import { confirmDialog, haptic } from '../lib/telegram'
import type { Child } from '../lib/types'

interface Photo { month: number; v: string }

const LAST_MONTH = 36
// «1 год» включает день рождения: 0–12, дальше 13–24 и 25–36
const YEARS: [number, number][] = [[0, 12], [13, 24], [25, LAST_MONTH]]
const yearOf = (m: number) => (m <= 12 ? 0 : m <= 24 ? 1 : 2)

function monthName(m: number): [string, string] {
  if (m === 0) return ['0', 'рождение']
  if (m % 12 === 0) return [String(m / 12), m === 12 ? 'год' : 'года']
  const word = m % 10 === 1 && m !== 11 ? 'месяц' : m % 10 >= 2 && m % 10 <= 4 && (m < 12 || m > 14) ? 'месяца' : 'месяцев'
  return [String(m), word]
}
const monthTitle = (m: number) => (m === 0 ? 'Рождение' : monthName(m).join(' '))

/** Картинка по защищённому адресу: фото отдаётся только участникам дневника, поэтому через fetch. */
function SecureImg({ path, alt }: { path: string; alt: string }) {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    let made: string | null = null
    setUrl(null)
    fetchBlob(path).then((b) => {
      if (!alive) return
      made = URL.createObjectURL(b)
      setUrl(made)
    }).catch(() => null)
    return () => {
      alive = false
      if (made) URL.revokeObjectURL(made)
    }
  }, [path])
  return url ? <img src={url} alt={alt} /> : <span className="album-wait" />
}

export default function PhotoAlbum({ child, onPremium }: { child: Child; onPremium: () => void }) {
  const { toast } = useApp()
  const age = child.birth_date ? monthsBetween(child.birth_date, todayIn(child.timezone)) : null
  const [photos, setPhotos] = useState<Photo[]>([])
  const [year, setYear] = useState(yearOf(age ?? 0))
  const [picked, setPicked] = useState<number | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const target = useRef(0)
  const base = `/children/${child.id}/album`

  useEffect(() => {
    api<Photo[]>(base).then(setPhotos).catch((e) => toast((e as Error).message))
  }, [base])

  const [from, to] = YEARS[year]
  const ofYear = photos.filter((p) => p.month >= from && p.month <= to)
  const big = ofYear.find((p) => p.month === picked) || ofYear[ofYear.length - 1] || null
  const src = (p: Photo, small = false) => `${base}/${p.month}?v=${p.v}${small ? '&small=true' : ''}`

  const choose = (month: number) => {
    target.current = month
    input.current?.click()
  }
  const add = async (file: File) => {
    const month = target.current
    setBusy(month)
    try {
      const files = await albumFiles(file)
      const p = await upload<Photo>(`${base}/${month}`, files, 'PUT')
      setPhotos((all) => [...all.filter((x) => x.month !== month), p].sort((a, b) => a.month - b.month))
      setPicked(month)
      haptic('success')
      toast('Фото в альбоме 💛')
    } catch (e) {
      if (isPremiumError(e)) onPremium()
      else toast((e as Error).message)
    } finally {
      setBusy(null)
    }
  }
  const remove = async (p: Photo) => {
    if (!(await confirmDialog(`Удалить фото «${monthTitle(p.month)}»? Вернуть его будет нельзя.`))) return
    try {
      await api(`${base}/${p.month}`, { method: 'DELETE' })
      setPhotos((all) => all.filter((x) => x.month !== p.month))
      setPicked(null)
    } catch (e) {
      toast((e as Error).message)
    }
  }

  return (
    <div className="card">
      <h3>Фотоальбом <small>{photos.length > 0 && `${photos.length} из ${LAST_MONTH + 1}`}</small></h3>
      <input
        ref={input} type="file" accept="image/*" style={{ display: 'none' }}
        onChange={(e) => {
          const f = e.target.files?.[0]
          e.target.value = '' // чтобы тот же снимок можно было выбрать ещё раз
          if (f) add(f)
        }}
      />
      <div className="seg">
        {YEARS.map((_, i) => (
          <button key={i} className={i === year ? 'on' : ''} onClick={() => { setYear(i); setPicked(null) }}>{i + 1} год</button>
        ))}
      </div>

      {big ? (
        <>
          <div className="album-big">
            <SecureImg path={src(big)} alt={monthTitle(big.month)} />
            <span className="album-badge">{big.month}</span>
          </div>
          <div className="row between" style={{ marginTop: 8 }}>
            <b>{monthTitle(big.month)}</b>
            <div className="row">
              <button className="btn" onClick={() => choose(big.month)} disabled={busy !== null}>Заменить</button>
              <button className="btn danger" onClick={() => remove(big)} disabled={busy !== null}>Удалить</button>
            </div>
          </div>
        </>
      ) : (
        <p className="muted small">Добавляйте по одному фото в месяц — и увидите, как растёт малыш. Нажмите на месяц, чтобы выбрать снимок.</p>
      )}

      <div className="album-grid">
        {Array.from({ length: to - from + 1 }, (_, i) => from + i).map((m) => {
          const p = ofYear.find((x) => x.month === m)
          const [num, word] = monthName(m)
          return (
            <button
              key={m}
              className={`album-cell ${p ? 'full' : ''} ${big?.month === m ? 'on' : ''} ${!p && m === age ? 'now' : ''}`}
              aria-label={p ? `${monthTitle(m)}, открыть фото` : `${monthTitle(m)}, добавить фото`}
              disabled={busy !== null}
              onClick={() => (p ? setPicked(m) : choose(m))}
            >
              {busy === m ? <span className="small">Загружаю…</span> : p ? (
                <><SecureImg path={src(p, true)} alt="" /><span className="album-badge">{m}</span></>
              ) : (
                <><b>{num}</b><span>{word}</span></>
              )}
            </button>
          )
        })}
      </div>
    </div>
  )
}

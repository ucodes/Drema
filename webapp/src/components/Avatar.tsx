import { useEffect, useState } from 'react'
import { fetchBlob } from '../lib/api'
import type { Child } from '../lib/types'

// Фото загружаем с авторизацией (видно только семье), поэтому через blob
export default function Avatar({ child, size = 48 }: { child: Child; size?: number }) {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    let revoke: string | null = null
    let live = true
    setUrl(null)
    if (child.photo_v) {
      fetchBlob(`/children/${child.id}/photo?v=${encodeURIComponent(child.photo_v)}`)
        .then((b) => {
          if (!live) return // пока грузили, фото уже сменили
          revoke = URL.createObjectURL(b)
          setUrl(revoke)
        })
        .catch(() => null)
    }
    return () => {
      live = false
      if (revoke) URL.revokeObjectURL(revoke)
    }
  }, [child.id, child.photo_v])
  return (
    <div className="avatar" style={{ width: size, height: size }}>
      {url ? <img src={url} alt="" /> : <span>{child.gender === 'f' ? '👧' : child.gender === 'm' ? '👦' : '👶'}</span>}
    </div>
  )
}

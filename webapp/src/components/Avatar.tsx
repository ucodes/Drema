import { useEffect, useState } from 'react'
import { fetchBlob } from '../lib/api'
import type { Child } from '../lib/types'

// Фото загружаем с авторизацией (видно только семье), поэтому через blob
export default function Avatar({ child, size = 48, version = 0 }: { child: Child; size?: number; version?: number }) {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    let revoke: string | null = null
    setUrl(null)
    if (child.has_photo) {
      fetchBlob(`/children/${child.id}/photo?v=${version}`)
        .then((b) => {
          revoke = URL.createObjectURL(b)
          setUrl(revoke)
        })
        .catch(() => setUrl(null))
    }
    return () => {
      if (revoke) URL.revokeObjectURL(revoke)
    }
  }, [child.id, child.has_photo, version])
  return (
    <div className="avatar" style={{ width: size, height: size }}>
      {url ? <img src={url} alt="" /> : <span>{child.gender === 'f' ? '👧' : child.gender === 'm' ? '👦' : '👶'}</span>}
    </div>
  )
}

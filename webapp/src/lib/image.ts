// Сжатие фото прямо в телефоне: меньше трафика и места на сервере. Заодно из снимка пропадают EXIF и геометка.

function load(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      URL.revokeObjectURL(url)
      resolve(img)
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('Не получилось открыть фото. Попробуйте снимок в формате JPG или PNG'))
    }
    img.src = url
  })
}

function draw(img: HTMLImageElement, sx: number, sy: number, sw: number, sh: number, w: number, h: number, quality: number): Promise<Blob> {
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(w))
  canvas.height = Math.max(1, Math.round(h))
  const ctx = canvas.getContext('2d')
  if (!ctx) return Promise.reject(new Error('Не получилось обработать фото'))
  ctx.fillStyle = '#fff' // у PNG с прозрачностью фон иначе станет чёрным
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(img, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height)
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('Не получилось обработать фото'))), 'image/jpeg', quality))
}

const asFile = (b: Blob, name: string) => new File([b], name, { type: 'image/jpeg' })

function fit(img: HTMLImageElement, side: number): Promise<Blob> {
  const k = Math.min(1, side / Math.max(img.naturalWidth, img.naturalHeight))
  return draw(img, 0, 0, img.naturalWidth, img.naturalHeight, img.naturalWidth * k, img.naturalHeight * k, 0.82)
}

/** Фото целиком, не больше side пикселей по длинной стороне. */
export async function shrink(file: File, side: number): Promise<File> {
  return asFile(await fit(await load(file), side), 'photo.jpg')
}

/** Для альбома: само фото и квадратная миниатюра для сетки месяцев. */
export async function albumFiles(file: File): Promise<{ photo: File; small: File }> {
  const img = await load(file)
  const s = Math.min(img.naturalWidth, img.naturalHeight)
  const t = Math.min(360, s)
  // Портреты обычно кадрируют с лицом ближе к верху
  const small = await draw(img, (img.naturalWidth - s) / 2, (img.naturalHeight - s) / 3, s, s, t, t, 0.8)
  return { photo: asFile(await fit(img, 1600), 'photo.jpg'), small: asFile(small, 'small.jpg') }
}

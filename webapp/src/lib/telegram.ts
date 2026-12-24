// Интеграция с Telegram: @telegram-apps/sdk (namespace-импорт, чтобы не зависеть от смены API между версиями)
// с фолбэком на window.Telegram.WebApp.
import * as sdk from '@telegram-apps/sdk'

type AnyFn = (...args: any[]) => any
const S = sdk as unknown as Record<string, any>
const tg: any = (window as any).Telegram?.WebApp

let initialized = false

export function initTelegram(): void {
  if (initialized) return
  initialized = true
  try {
    ;(S.init as AnyFn | undefined)?.()
  } catch {
    /* вне Telegram SDK бросает исключение — это нормально */
  }
  try {
    tg?.ready?.()
    tg?.expand?.()
    tg?.disableVerticalSwipes?.()
  } catch {
    /* noop */
  }
}

export function getInitData(): string {
  try {
    const raw = (S.retrieveRawInitData as AnyFn | undefined)?.()
    if (typeof raw === 'string' && raw) return raw
  } catch {
    /* noop */
  }
  try {
    const lp = (S.retrieveLaunchParams as AnyFn | undefined)?.()
    if (lp?.initDataRaw) return lp.initDataRaw as string
  } catch {
    /* noop */
  }
  return (tg?.initData as string) || ''
}

export const inTelegram = (): boolean => !!getInitData()

export function telegramScheme(): 'dark' | 'light' {
  if (tg?.colorScheme) return tg.colorScheme
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function themeParams(): Record<string, string> {
  return (tg?.themeParams as Record<string, string>) || {}
}

export function onThemeChange(cb: () => void): () => void {
  tg?.onEvent?.('themeChanged', cb)
  return () => tg?.offEvent?.('themeChanged', cb)
}

export function setChromeColor(color: string): void {
  try {
    tg?.setHeaderColor?.(color)
    tg?.setBackgroundColor?.(color)
    tg?.setBottomBarColor?.(color)
  } catch {
    /* noop */
  }
}

export function haptic(kind: 'light' | 'medium' | 'success' | 'error' = 'light'): void {
  try {
    if (kind === 'success' || kind === 'error') tg?.HapticFeedback?.notificationOccurred?.(kind)
    else tg?.HapticFeedback?.impactOccurred?.(kind)
  } catch {
    /* noop */
  }
}

export function openInvoice(link: string, onClose?: (status: string) => void): void {
  if (tg?.openInvoice) tg.openInvoice(link, (status: string) => onClose?.(status))
  else window.open(link, '_blank')
}

export function openTelegramLink(url: string): void {
  if (tg?.openTelegramLink && url.startsWith('https://t.me/')) tg.openTelegramLink(url)
  else window.open(url, '_blank')
}

export function shareLink(url: string, text: string): void {
  openTelegramLink(`https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(text)}`)
}

export function addToHomeScreen(): boolean {
  if (tg?.addToHomeScreen) {
    tg.addToHomeScreen()
    return true
  }
  return false
}

export function confirmDialog(message: string): Promise<boolean> {
  return new Promise((resolve) => {
    if (tg?.showConfirm && tg?.initData) tg.showConfirm(message, (ok: boolean) => resolve(ok))
    else resolve(window.confirm(message))
  })
}

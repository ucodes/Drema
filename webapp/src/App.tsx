import { useEffect } from 'react'
import BottomNav from './components/BottomNav'
import Header from './components/Header'
import Mascot from './components/Mascot'
import { AppProvider, useApp } from './lib/store'
import { useRoute } from './lib/router'
import { onThemeChange, setChromeColor, telegramScheme } from './lib/telegram'
import AdminPage from './pages/AdminPage'
import AlbumPage from './pages/AlbumPage'
import CarePage from './pages/CarePage'
import DevelopmentPage from './pages/DevelopmentPage'
import FeaturesPage from './pages/FeaturesPage'
import MomPage from './pages/MomPage'
import PastDaysPage from './pages/PastDaysPage'
import SettingsPage from './pages/SettingsPage'
import SleepPage from './pages/SleepPage'
import StatsPage from './pages/StatsPage'
import WelcomePage from './pages/WelcomePage'

function applyTheme(pref: string | undefined) {
  const scheme = pref === 'light' || pref === 'dark' ? pref : telegramScheme()
  document.documentElement.dataset.theme = scheme
  setChromeColor(scheme === 'dark' ? '#0f1430' : '#f4f3fb')
}

function Shell() {
  const { me, child, loading, error, toastText } = useApp()
  const route = useRoute()

  useEffect(() => {
    applyTheme(me?.theme)
    return onThemeChange(() => applyTheme(me?.theme))
  }, [me?.theme])

  if (loading) {
    return (
      <div className="app"><div className="empty"><Mascot size={96} /><p>Загружаем дневник…</p></div></div>
    )
  }
  if (!me) {
    return (
      <div className="app">
        <div className="empty">
          <Mascot size={96} />
          <p>{error || 'Не удалось загрузить данные'}</p>
          <p className="small">Откройте приложение из чата с ботом @drema_baby_bot.</p>
        </div>
      </div>
    )
  }
  if (route === 'features') return <div className="app"><FeaturesPage /></div>
  if (route === 'admin' && me.is_admin) return <div className="app"><AdminPage /></div>
  if (!child) return <div className="app"><WelcomePage /></div>

  const pages = {
    sleep: <SleepPage />, stats: <StatsPage />, care: <CarePage />, dev: <DevelopmentPage />, album: <AlbumPage />,
    mom: <MomPage />, settings: <SettingsPage />, features: <FeaturesPage />, past: <PastDaysPage />,
    admin: <SettingsPage />, // не администратор: обычные настройки
  }
  return (
    <>
      <div className="app">
        <Header />
        {pages[route]}
      </div>
      <BottomNav route={route} />
      {toastText && <div className="toast">{toastText}</div>}
    </>
  )
}

export default function App() {
  return (
    <AppProvider>
      <Shell />
    </AppProvider>
  )
}

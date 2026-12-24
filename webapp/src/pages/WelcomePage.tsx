import { useState } from 'react'
import Mascot from '../components/Mascot'
import { api } from '../lib/api'
import { go } from '../lib/router'
import { useApp } from '../lib/store'

export default function WelcomePage() {
  const { refreshMe, toast } = useApp()
  const [name, setName] = useState('')
  const [gender, setGender] = useState<'m' | 'f' | null>(null)
  const [birth, setBirth] = useState('')
  const [city, setCity] = useState('')
  const create = async () => {
    try {
      await api('/children', { body: { name: name || null, gender, birth_date: birth || null, city: city || null } })
      await refreshMe()
    } catch (e) {
      toast((e as Error).message)
    }
  }
  return (
    <div>
      <div className="hero"><Mascot size={110} /><h1>Дрёма</h1><p className="muted">Дневник сна и ухода за малышом</p></div>
      <div className="card stack">
        <b>Создадим дневник</b>
        <input placeholder="Имя малыша (необязательно)" value={name} onChange={(e) => setName(e.target.value)} />
        <div className="seg">
          <button className={gender === 'm' ? 'on' : ''} onClick={() => setGender('m')}>👦 Мальчик</button>
          <button className={gender === 'f' ? 'on' : ''} onClick={() => setGender('f')}>👧 Девочка</button>
        </div>
        <label className="small muted">Дата рождения</label>
        <input type="date" value={birth} onChange={(e) => setBirth(e.target.value)} />
        <input placeholder="Город (для часового пояса)" value={city} onChange={(e) => setCity(e.target.value)} />
        <button className="btn primary block" onClick={create}>Начать дневник</button>
        <p className="small muted">Удобнее пройти знакомство в чате с ботом — там же появятся кнопки «Уснул» и «Проснулся».</p>
      </div>
      <button className="btn ghost block" onClick={() => go('features')}>✨ Что умеет Дрёма</button>
    </div>
  )
}

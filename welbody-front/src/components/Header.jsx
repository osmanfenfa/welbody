import { Menu, LogOut, Bell } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { useNavigate } from 'react-router-dom'

export default function Header({ onMenuClick, title }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = async () => { await logout(); navigate('/login') }

  return (
    <header className="sticky top-0 z-20 bg-white border-b border-slate-200 px-4 md:px-6 py-3 flex items-center gap-4">
      <button
        onClick={onMenuClick}
        className="lg:hidden btn-ghost p-2 rounded-lg"
        aria-label="Toggle menu"
      >
        <Menu className="h-5 w-5" />
      </button>

      <h1 className="text-base font-semibold text-slate-900 flex-1 truncate">{title}</h1>

      <div className="flex items-center gap-2">
        <button className="btn-ghost p-2 rounded-lg relative" aria-label="Notifications">
          <Bell className="h-5 w-5" />
        </button>
        <button
          onClick={handleLogout}
          className="btn-ghost p-2 rounded-lg text-red-500 hover:text-red-600 hover:bg-red-50"
          aria-label="Logout"
        >
          <LogOut className="h-5 w-5" />
        </button>
      </div>
    </header>
  )
}

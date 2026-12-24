import { createContext, useContext } from 'react'

// The signed-in person's notifications (see components/NotificationProvider.jsx).
export const NotificationContext = createContext({ unread: 0, latest: [], refresh: () => {}, markRead: () => {} })
export const useNotifications = () => useContext(NotificationContext)

import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import AppLayout from './components/AppLayout.jsx'
import ProtectedRoute from './components/ProtectedRoute.jsx'
import PublicOnlyRoute from './components/PublicOnlyRoute.jsx'
import ChatPage from './pages/ChatPage.jsx'
import DashboardPage from './pages/DashboardPage.jsx'
import HistoryPage from './pages/HistoryPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import NotFoundPage from './pages/NotFoundPage.jsx'
import SignupPage from './pages/SignupPage.jsx'
import SettingsPage from './pages/SettingsPage.jsx'
import VoiceAssistantPage from './pages/VoiceAssistantPage.jsx'

const AvatarConsultationPage = lazy(
  () => import('./pages/AvatarConsultationPage.jsx'),
)

function App() {
  return (
    <Routes>
      <Route element={<PublicOnlyRoute />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
      </Route>
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="chat" element={<ChatPage />} />
          <Route path="voice" element={<VoiceAssistantPage />} />
          <Route
            path="avatar"
            element={
              <Suspense
                fallback={
                  <p className="py-12 text-center text-sm text-slate-500">
                    Loading AI Avatar Consultation…
                  </p>
                }
              >
                <AvatarConsultationPage />
              </Suspense>
            }
          />
          <Route path="history" element={<HistoryPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="not-found" element={<NotFoundPage />} />
          <Route path="*" element={<Navigate to="/not-found" replace />} />
        </Route>
      </Route>
    </Routes>
  )
}

export default App

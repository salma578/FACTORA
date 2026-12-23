import { lazy, Suspense } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from './context/ThemeContext'
import './App.css'
import AppLayout from './components/layout/AppLayout'
import { AuthProvider } from './context/AuthContext'
import { ProtectedRoute } from './components/auth/ProtectedRoute'

const HomePage = lazy(() => import('./pages/HomePage'))
const VerifyNewsPage = lazy(() => import('./pages/VerifyNewsPage'))
const LiveNewsPage = lazy(() => import('./pages/LiveNewsPage'))
const HistoryPage = lazy(() => import('./pages/HistoryPage'))
const BookmarksPage = lazy(() => import('./pages/BookmarksPage'))
const VerificationDetailsPage = lazy(
  () => import('./pages/VerificationDetailsPage'),
)
const ModelComparisonPage = lazy(() => import('./pages/ModelComparisonPage'))
const AboutPage = lazy(() => import('./pages/AboutPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage'))
const NotFoundPage = lazy(() => import('./pages/NotFoundPage'))
const LoginPage = lazy(() => import('./pages/LoginPage'))
const RegisterPage = lazy(() => import('./pages/RegisterPage'))
const ForgotPasswordPage = lazy(() => import('./pages/ForgotPasswordPage'))
const ResetPasswordPage = lazy(() => import('./pages/ResetPasswordPage'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const ProfilePage = lazy(() => import('./pages/ProfilePage'))
const AdminDashboardPage = lazy(() => import('./pages/AdminDashboardPage'))

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<div className="route-loading">Loading FACTORA...</div>}>
          <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<HomePage />} />
            <Route path="about" element={<AboutPage />} />
            <Route path="login" element={<LoginPage />} />
            <Route path="register" element={<RegisterPage />} />
            <Route path="forgot-password" element={<ForgotPasswordPage />} />
            <Route path="reset-password" element={<ResetPasswordPage />} />
            <Route element={<ProtectedRoute />}>
              <Route path="dashboard" element={<DashboardPage />} />
              <Route path="verify" element={<VerifyNewsPage />} />
              <Route path="live-news" element={<LiveNewsPage />} />
              <Route path="history" element={<HistoryPage />} />
              <Route path="history/:verificationId" element={<VerificationDetailsPage />} />
              <Route path="bookmarks" element={<BookmarksPage />} />
              <Route path="models" element={<ModelComparisonPage />} />
              <Route path="analytics" element={<AnalyticsPage />} />
              <Route path="profile" element={<ProfilePage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>
            <Route element={<ProtectedRoute admin />}>
              <Route path="admin" element={<AdminDashboardPage />} />
            </Route>
            <Route path="*" element={<NotFoundPage />} />
          </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  )
}

export default App

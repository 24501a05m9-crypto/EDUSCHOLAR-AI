import { Navigate, Outlet, Route, Routes, useNavigate } from 'react-router-dom';
import Loader from './components/common/Loader';
import DashboardLayout from './components/layout/DashboardLayout';
import PublicLayout from './components/layout/PublicLayout';
import { useAuth } from './context/AuthContext';
import AdminApplicationsPage from './pages/admin/AdminApplicationsPage';
import AdminAuditLogsPage from './pages/admin/AdminAuditLogsPage';
import AdminCollectionPage from './pages/admin/AdminCollectionPage';
import AdminDashboard from './pages/admin/AdminDashboard';
import AdminInstitutionsPage from './pages/admin/AdminInstitutionsPage';
import AdminScholarshipsPage from './pages/admin/AdminScholarshipsPage';
import AdminSourcesPage from './pages/admin/AdminSourcesPage';
import AdminUsersPage from './pages/admin/AdminUsersPage';
import AboutPage from './pages/public/AboutPage';
import HomePage from './pages/public/HomePage';
import LoginPage from './pages/public/LoginPage';
import RegisterPage from './pages/public/RegisterPage';
import ScholarshipDetailPage from './pages/public/ScholarshipDetailPage';
import ScholarshipsPage from './pages/public/ScholarshipsPage';
import AiAssistantPage from './pages/student/AiAssistantPage';
import ApplicationsPage from './pages/student/ApplicationsPage';
import EligibilityPage from './pages/student/EligibilityPage';
import NotificationsPage from './pages/student/NotificationsPage';
import RecommendationsPage from './pages/student/RecommendationsPage';
import SavedScholarshipsPage from './pages/student/SavedScholarshipsPage';
import StudentDashboard from './pages/student/StudentDashboard';
import StudentProfilePage from './pages/student/StudentProfilePage';
import ProtectedRoute from './routes/ProtectedRoute';
import RoleRoute, { getHomePathForRole } from './routes/RoleRoute';

const STUDENT_NAV = [
  { to: '/student/dashboard', label: 'Dashboard Overview', end: true },
  { to: '/student/profile', label: 'Student Profile' },
  { to: '/student/scholarships', label: 'Find Scholarships' },
  { to: '/student/eligibility', label: 'Eligibility Matching' },
  { to: '/student/saved', label: 'Saved Scholarships' },
  { to: '/student/applications', label: 'My Applications' },
  { to: '/student/recommendations', label: 'AI Recommendations' },
  { to: '/student/ai-assistant', label: 'AI Assistant' },
  { to: '/student/notifications', label: 'Notifications' },
];

const ADMIN_NAV = [
  { to: '/admin', label: 'Overview', end: true },
  { to: '/admin/users', label: 'Users' },
  { to: '/admin/institutions', label: 'Institutions' },
  { to: '/admin/sources', label: 'Scholarship Sources' },
  { to: '/admin/collection', label: 'Collection & Review' },
  { to: '/admin/scholarships', label: 'Scholarships' },
  { to: '/admin/applications', label: 'Applications' },
  { to: '/admin/audit-logs', label: 'Audit Logs' },
];

function GuestOnlyRoute() {
  const { isAuthenticated, isLoading, role } = useAuth();
  if (isLoading) return <Loader message="Loading..." />;
  if (isAuthenticated) return <Navigate to={getHomePathForRole(role)} replace />;
  return <Outlet />;
}

export default function App() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate('/login', { replace: true });
  }

  return (
    <Routes>
      <Route element={<PublicLayout user={user} onLogout={handleLogout} />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/scholarships" element={<ScholarshipsPage />} />
        <Route path="/scholarships/:scholarshipId" element={<ScholarshipDetailPage />} />

        <Route element={<GuestOnlyRoute />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<RoleRoute allowedRoles={['STUDENT']} />}>
          <Route
            path="/student"
            element={
              <DashboardLayout
                title="Student Dashboard"
                navItems={STUDENT_NAV}
                user={user}
                onLogout={handleLogout}
              />
            }
          >
            <Route index element={<Navigate to="/student/dashboard" replace />} />
            <Route path="dashboard" element={<StudentDashboard />} />
            <Route path="profile" element={<StudentProfilePage />} />
            <Route path="scholarships" element={<ScholarshipsPage />} />
            <Route path="scholarships/:scholarshipId" element={<ScholarshipDetailPage />} />
            <Route path="eligibility" element={<EligibilityPage />} />
            <Route path="saved" element={<SavedScholarshipsPage />} />
            <Route path="applications" element={<ApplicationsPage />} />
            <Route path="recommendations" element={<RecommendationsPage />} />
            <Route path="ai-assistant" element={<AiAssistantPage />} />
            <Route path="notifications" element={<NotificationsPage />} />
            <Route path="*" element={<Navigate to="/student/dashboard" replace />} />
          </Route>
        </Route>

        <Route element={<RoleRoute allowedRoles={['ADMIN']} />}>
          <Route
            path="/admin"
            element={
              <DashboardLayout
                title="Admin Dashboard"
                navItems={ADMIN_NAV}
                user={user}
                onLogout={handleLogout}
              />
            }
          >
            <Route index element={<AdminDashboard />} />
            <Route path="users" element={<AdminUsersPage />} />
            <Route path="institutions" element={<AdminInstitutionsPage />} />
            <Route path="sources" element={<AdminSourcesPage />} />
            <Route path="collection" element={<AdminCollectionPage />} />
            <Route path="scholarships" element={<AdminScholarshipsPage />} />
            <Route path="applications" element={<AdminApplicationsPage />} />
            <Route path="audit-logs" element={<AdminAuditLogsPage />} />
            <Route path="*" element={<Navigate to="/admin" replace />} />
          </Route>
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

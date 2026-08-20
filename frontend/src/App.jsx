import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { useEffect } from "react";
import { AuthProvider, useAuth } from "./AuthContext";
import Login from "./pages/Login";
import Signup from "./pages/Signup";
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";
import VerifyEmail from "./pages/VerifyEmail";
import AcceptInvite from "./pages/AcceptInvite";
import ProjectsList from "./pages/ProjectsList";
import ProjectBoard from "./pages/ProjectBoard";
import ClientsAndInvites from "./pages/ClientsAndInvites";
import Team from "./pages/Team";
import IntakeForms from "./pages/IntakeForms";
import TeamChat from "./pages/TeamChat";
import DirectMessages from "./pages/DirectMessages";
import PlatformAdmin from "./pages/PlatformAdmin";
import Billing from "./pages/Billing";
import SecuritySettings from "./pages/SecuritySettings";
import AccountDetails from "./pages/AccountDetails";
import Terms from "./pages/Terms";
import Privacy from "./pages/Privacy";
import Templates from "./pages/Templates";
import Integrations from "./pages/Integrations";

function RequireSession({ children }) {
  const { session, platformToken, enterPlatform } = useAuth();

  useEffect(() => {
    if (session?.is_superadmin && !platformToken) {
      enterPlatform();
    }
  }, [session, platformToken]);

  if (!session) return <Navigate to="/login" replace />;
  if (session.is_superadmin) {
    if (!platformToken) return null;
    return <Navigate to="/platform" replace />;
  }
  return children;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route path="/accept-invite" element={<AcceptInvite />} />
      <Route path="/" element={<RequireSession><ProjectsList /></RequireSession>} />
      <Route path="/projects/:projectId" element={<RequireSession><ProjectBoard /></RequireSession>} />
      <Route path="/clients" element={<RequireSession><ClientsAndInvites /></RequireSession>} />
      <Route path="/team" element={<RequireSession><Team /></RequireSession>} />
      <Route path="/intake-forms" element={<RequireSession><IntakeForms /></RequireSession>} />
      <Route path="/team-chat" element={<RequireSession><TeamChat /></RequireSession>} />
      <Route path="/projects/:projectId/chat" element={<RequireSession><TeamChat /></RequireSession>} />
      <Route path="/direct-messages" element={<RequireSession><DirectMessages /></RequireSession>} />
      <Route path="/billing" element={<RequireSession><Billing /></RequireSession>} />
      <Route path="/security" element={<RequireSession><SecuritySettings /></RequireSession>} />
      <Route path="/account" element={<RequireSession><AccountDetails /></RequireSession>} />
      <Route path="/platform" element={<PlatformAdmin />} />
      <Route path="/terms" element={<Terms />} />
      <Route path="/privacy" element={<Privacy />} />
      <Route path="/templates" element={<RequireSession><Templates /></RequireSession>} />
      <Route path="/integrations" element={<RequireSession><Integrations /></RequireSession>} />
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}
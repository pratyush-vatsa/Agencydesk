import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "./AuthContext";
import Login from "./pages/Login";
import AcceptInvite from "./pages/AcceptInvite";
import ProjectsList from "./pages/ProjectsList";
import ProjectBoard from "./pages/ProjectBoard";
import ClientsAndInvites from "./pages/ClientsAndInvites";
import Team from "./pages/Team";
import IntakeForms from "./pages/IntakeForms";
import TeamChat from "./pages/TeamChat";

function RequireSession({ children }) {
  const { session } = useAuth();
  if (!session) return <Navigate to="/login" replace />;
  return children;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/accept-invite" element={<AcceptInvite />} />
      <Route path="/" element={<RequireSession><ProjectsList /></RequireSession>} />
      <Route path="/projects/:projectId" element={<RequireSession><ProjectBoard /></RequireSession>} />
      <Route path="/clients" element={<RequireSession><ClientsAndInvites /></RequireSession>} />
      <Route path="/team" element={<RequireSession><Team /></RequireSession>} />
      <Route path="/intake-forms" element={<RequireSession><IntakeForms /></RequireSession>} />
      <Route path="/team-chat" element={<RequireSession><TeamChat /></RequireSession>} />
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

const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function request(path, { method = "GET", body, token } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const isJson = res.headers.get("content-type")?.includes("application/json");
  const data = isJson ? await res.json() : null;
  if (!res.ok) {
    const message = data?.detail ? (Array.isArray(data.detail) ? data.detail[0].msg : data.detail) : res.statusText;
    throw new Error(message);
  }
  return data;
}

export const api = {
  login: (email, password) => request("/auth/login", { method: "POST", body: { email, password } }),
  selectContext: (loginToken, body) => request("/auth/select-context", { method: "POST", token: loginToken, body }),

  acceptInvite: (body) => request("/invites/accept", { method: "POST", body }),
  createInvite: (token, body) => request("/invites", { method: "POST", token, body }),

  listClients: (token) => request("/clients", { token }),
  createClient: (token, body) => request("/clients", { method: "POST", token, body }),

  listProjects: (token) => request("/projects", { token }),
  createProject: (token, body) => request("/projects", { method: "POST", token, body }),
  getProject: (token, id) => request(`/projects/${id}`, { token }),
  assignMember: (token, projectId, userId) =>
    request(`/projects/${projectId}/assignments`, { method: "POST", token, body: { user_id: userId } }),
  unassignMember: (token, projectId, userId) =>
    request(`/projects/${projectId}/assignments/${userId}`, { method: "DELETE", token }),
  removeAgencyMember: (token, userId) =>
    request(`/projects/agency-members/${userId}`, { method: "DELETE", token }),
  projectDashboard: (token, id) => request(`/projects/${id}/dashboard`, { token }),

  listTasks: (token, projectId) => request(`/projects/${projectId}/tasks`, { token }),
  createTask: (token, projectId, body) => request(`/projects/${projectId}/tasks`, { method: "POST", token, body }),
  getTask: (token, id) => request(`/tasks/${id}`, { token }),
  updateTask: (token, id, body) => request(`/tasks/${id}`, { method: "PATCH", token, body }),

  listComments: (token, taskId) => request(`/tasks/${taskId}/comments`, { token }),
  createComment: (token, taskId, body) => request(`/tasks/${taskId}/comments`, { method: "POST", token, body }),

  listFiles: (token, taskId) => request(`/tasks/${taskId}/files`, { token }),
  uploadFile: (token, taskId, body) => request(`/tasks/${taskId}/files`, { method: "POST", token, body }),
  setFileApproval: (token, fileId, status) =>
    request(`/files/${fileId}/approval`, { method: "PATCH", token, body: { approval_status: status } }),

  listTimeEntries: (token, taskId) => request(`/tasks/${taskId}/time-entries`, { token }),
  logTime: (token, taskId, body) => request(`/tasks/${taskId}/time-entries`, { method: "POST", token, body }),
};

const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function request(path, { method = "GET", body, token, formData } = {}) {
  const headers = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: formData || (body ? JSON.stringify(body) : undefined),
  });
  const isJson = res.headers.get("content-type")?.includes("application/json");
  const data = isJson ? await res.json() : null;
  if (!res.ok) {
    const message = data?.detail ? (Array.isArray(data.detail) ? data.detail[0].msg : data.detail) : res.statusText;
    const error = new Error(message);
    // Callers that need to distinguish "the server said no" from "the
    // request itself never made it" (network blip, backend dev-server
    // reload, DNS hiccup, etc.) read this - a fetch()-level failure never
    // reaches this line at all, so those show up with no .status, which is
    // exactly how the session-refresh loop tells a real 401 apart from a
    // transient failure that shouldn't force a logout.
    error.status = res.status;
    throw error;
  }
  return data;
}

export const api = {
  login: (email, password) => request("/auth/login", { method: "POST", body: { email, password } }),
  selectContext: (loginToken, body) => request("/auth/select-context", { method: "POST", token: loginToken, body }),
  refreshSession: (token) => request("/auth/refresh-session", { method: "POST", token }),
  signup: (body) => request("/signup", { method: "POST", body }),
  forgotPassword: (email) => request("/auth/forgot-password", { method: "POST", body: { email } }),
  resetPassword: (token, newPassword) =>
    request("/auth/reset-password", { method: "POST", body: { token, new_password: newPassword } }),
  verifyEmail: (token) => request("/auth/verify-email", { method: "POST", body: { token } }),
  resendVerification: (loginOrSessionToken) =>
    request("/auth/resend-verification", { method: "POST", token: loginOrSessionToken }),
  resendVerificationByEmail: (email) =>
    request("/auth/resend-verification-by-email", { method: "POST", body: { email } }),
  verify2FA: (mfaToken, code) => request("/auth/login/verify-2fa", { method: "POST", body: { mfa_token: mfaToken, code } }),
  setup2FA: (token) => request("/auth/2fa/setup", { method: "POST", token }),
  enable2FA: (token, code) => request("/auth/2fa/enable", { method: "POST", token, body: { code } }),
  disable2FA: (token, code) => request("/auth/2fa/disable", { method: "POST", token, body: { code } }),

  acceptInvite: (body) => request("/invites/accept", { method: "POST", body }),
  previewInvite: (token) => request(`/invites/preview/${token}`),
  listContexts: (loginToken) => request("/auth/contexts", { token: loginToken }),
  createInvite: (token, body) => request("/invites", { method: "POST", token, body }),
  listInvites: (token) => request("/invites", { token }),

  listClients: (token) => request("/clients", { token }),
  createClient: (token, body) => request("/clients", { method: "POST", token, body }),
  updateClient: (token, clientId, body) => request(`/clients/${clientId}`, { method: "PATCH", token, body }),
  deleteClient: (token, clientId) => request(`/clients/${clientId}`, { method: "DELETE", token }),
  getClientDetail: (token, clientId) => request(`/clients/${clientId}/detail`, { token }),

  listProjects: (token) => request("/projects", { token }),
  createProject: (token, body) => request("/projects", { method: "POST", token, body }),
  getProject: (token, id) => request(`/projects/${id}`, { token }),
  assignMember: (token, projectId, userId) =>
    request(`/projects/${projectId}/assignments`, { method: "POST", token, body: { user_id: userId } }),
  unassignMember: (token, projectId, userId) =>
    request(`/projects/${projectId}/assignments/${userId}`, { method: "DELETE", token }),
  removeAgencyMember: (token, userId, mode = "remove") =>
    request(`/projects/agency-members/${userId}?mode=${mode}`, { method: "DELETE", token }),
  projectDashboard: (token, id) => request(`/projects/${id}/dashboard`, { token }),
  listProjectTeam: (token, projectId) => request(`/projects/${projectId}/team`, { token }),

  listTeamMembers: (token) => request("/team/members", { token }),
  changeMemberRole: (token, userId, role) =>
    request(`/team/members/${userId}/role`, { method: "PATCH", token, body: { role } }),

  listTeamChat: (token, projectId) => request(projectId ? `/projects/${projectId}/chat` : "/team/chat", { token }),
  postTeamChat: (token, projectId, body) =>
    request(projectId ? `/projects/${projectId}/chat` : "/team/chat", { method: "POST", token, body: { body } }),

  listNotifications: (token) => request("/notifications", { token }),
  unreadNotificationCount: (token) => request("/notifications/unread-count", { token }),
  markNotificationRead: (token, id) => request(`/notifications/${id}/read`, { method: "POST", token }),
  markAllNotificationsRead: (token) => request("/notifications/read-all", { method: "POST", token }),

  listIntakeForms: (token) => request("/intake-forms", { token }),
  createIntakeForm: (token, body) => request("/intake-forms", { method: "POST", token, body }),
  sendFormToClient: (token, clientId, formId) =>
    request(`/clients/${clientId}/form-requests`, { method: "POST", token, body: { form_id: formId } }),
  listClientFormRequests: (token, clientId) => request(`/clients/${clientId}/form-requests`, { token }),
  listMyFormRequests: (token) => request("/my/form-requests", { token }),
  submitFormRequest: (token, formRequestId, answers) =>
    request(`/form-requests/${formRequestId}/submit`, { method: "POST", token, body: { answers } }),
  listProjectRequests: (token) => request("/project-requests", { token }),
  acceptProjectRequest: (token, id) => request(`/project-requests/${id}/accept`, { method: "POST", token }),
  rejectProjectRequest: (token, id) => request(`/project-requests/${id}/reject`, { method: "POST", token }),
  getClientLog: (token, clientId, projectId) =>
    request(`/clients/${clientId}/log${projectId ? `?project_id=${projectId}` : ""}`, { token }),
  postClientLogMessage: (token, clientId, body, projectId) =>
    request(`/clients/${clientId}/log`, { method: "POST", token, body: { body, project_id: projectId || null } }),

  uploadSubmissionFile: (token, submissionId, fileObj) => {
    const fd = new FormData();
    fd.append("file", fileObj);
    return request(`/intake-form-submissions/${submissionId}/files`, { method: "POST", token, formData: fd });
  },
  listSubmissionFiles: (token, submissionId) => request(`/intake-form-submissions/${submissionId}/files`, { token }),
  downloadSubmissionFile: async (token, fileId, filename) => {
    const res = await fetch(`${BASE}/intake-form-submissions/files/${fileId}/download`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) throw new Error("Download failed");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },

  listTasks: (token, projectId) => request(`/projects/${projectId}/tasks`, { token }),
  createTask: (token, projectId, body) => request(`/projects/${projectId}/tasks`, { method: "POST", token, body }),
  getTask: (token, id) => request(`/tasks/${id}`, { token }),
  updateTask: (token, id, body) => request(`/tasks/${id}`, { method: "PATCH", token, body }),

  listComments: (token, taskId) => request(`/tasks/${taskId}/comments`, { token }),
  createComment: (token, taskId, body) => request(`/tasks/${taskId}/comments`, { method: "POST", token, body }),

  listFiles: (token, taskId) => request(`/tasks/${taskId}/files`, { token }),
  uploadFile: (token, taskId, fileObj, visibility) => {
    const fd = new FormData();
    fd.append("file", fileObj);
    fd.append("visibility", visibility);
    return request(`/tasks/${taskId}/files`, { method: "POST", token, formData: fd });
  },
  setFileApproval: (token, fileId, status) =>
    request(`/files/${fileId}/approval`, { method: "PATCH", token, body: { approval_status: status } }),
  downloadFile: async (token, fileId, filename) => {
    const res = await fetch(`${BASE}/files/${fileId}/download`, { headers: { Authorization: `Bearer ${token}` } });
    if (!res.ok) throw new Error("Download failed");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },

  listTimeEntries: (token, taskId) => request(`/tasks/${taskId}/time-entries`, { token }),
  logTime: (token, taskId, body) => request(`/tasks/${taskId}/time-entries`, { method: "POST", token, body }),
  updateTimeEntry: (token, entryId, body) => request(`/time-entries/${entryId}`, { method: "PATCH", token, body }),

  exportMyData: (token) => request("/account/export", { token }),
  deleteMyAccount: (token, password) => request("/account/delete", { method: "POST", token, body: { password } }),

  getBillingStatus: (token) => request("/billing/status", { token }),
  startCheckout: (token, plan) => request("/billing/checkout", { method: "POST", token, body: { plan } }),
  openBillingPortal: (token) => request("/billing/portal", { method: "POST", token }),

  createPlatformSession: (loginToken) => request("/platform/session", { method: "POST", token: loginToken }),
  listPlatformAgencies: (platformToken) => request("/platform/agencies", { token: platformToken }),
  getPlatformAgencyDetail: (platformToken, agencyId) => request(`/platform/agencies/${agencyId}`, { token: platformToken }),
  overrideAgencyPlan: (platformToken, agencyId, body) =>
    request(`/platform/agencies/${agencyId}/plan`, { method: "PATCH", token: platformToken, body }),
  suspendAgency: (platformToken, agencyId, reason) =>
    request(`/platform/agencies/${agencyId}/suspend`, { method: "POST", token: platformToken, body: { reason } }),
  unsuspendAgency: (platformToken, agencyId) =>
    request(`/platform/agencies/${agencyId}/unsuspend`, { method: "POST", token: platformToken }),
  deleteAgencyPermanently: (platformToken, agencyId) =>
    request(`/platform/agencies/${agencyId}`, { method: "DELETE", token: platformToken }),
    getPlatformStats: (platformToken) => request("/platform/stats", { token: platformToken }),
  listSuperadmins: (platformToken) => request("/platform/superadmins", { token: platformToken }),
  revokeSuperadmin: (platformToken, userId) =>
    request(`/platform/superadmins/${userId}/revoke`, { method: "POST", token: platformToken }),

  // ---- subtasks & dependencies ----
  listSubtasks: (token, taskId) => request(`/tasks/${taskId}/subtasks`, { token }),
  deleteTask: (token, taskId) => request(`/tasks/${taskId}`, { method: "DELETE", token }),
  deleteProject: (token, projectId) => request(`/projects/${projectId}`, { method: "DELETE", token }),
  listDependencies: (token, taskId) => request(`/tasks/${taskId}/dependencies`, { token }),
  getDependencyGraph: (token, projectId) => request(`/projects/${projectId}/dependency-graph`, { token }),
  createDependency: (token, taskId, dependsOnTaskId) =>
    request(`/tasks/${taskId}/dependencies`, { method: "POST", token, body: { depends_on_task_id: dependsOnTaskId } }),
  deleteDependency: (token, taskId, dependencyId) =>
    request(`/tasks/${taskId}/dependencies/${dependencyId}`, { method: "DELETE", token }),

  // ---- project templates ----
  listTemplates: (token) => request("/project-templates", { token }),
  createTemplate: (token, body) => request("/project-templates", { method: "POST", token, body }),
  getTemplate: (token, id) => request(`/project-templates/${id}`, { token }),
  deleteTemplate: (token, id) => request(`/project-templates/${id}`, { method: "DELETE", token }),
  instantiateTemplate: (token, id, clientId, name, startDate, dueDate) =>
    request(`/project-templates/${id}/instantiate`, {
      method: "POST", token,
      body: { client_id: clientId, name, start_date: startDate || null, due_date: dueDate || null },
    }),
  updateProject: (token, id, body) => request(`/projects/${id}`, { method: "PATCH", token, body }),

  // ---- timer ----
  getActiveTimer: (token) => request("/timer/active", { token }),
  startTimer: (token, taskId) => request(`/tasks/${taskId}/timer/start`, { method: "POST", token }),
  stopTimer: (token, timerId) => request(`/timer/${timerId}/stop`, { method: "POST", token }),

  // ---- time entry approval ----
  approveTimeEntry: (token, entryId) => request(`/time-entries/${entryId}/approve`, { method: "PATCH", token }),
  rejectTimeEntry: (token, entryId) => request(`/time-entries/${entryId}/reject`, { method: "PATCH", token }),

  // ---- recurring tasks ----
  listRecurringTasks: (token) => request("/recurring-tasks", { token }),
  createRecurringTask: (token, body) => request("/recurring-tasks", { method: "POST", token, body }),
  deleteRecurringTask: (token, id) => request(`/recurring-tasks/${id}`, { method: "DELETE", token }),

  // ---- Slack ----
  getSlackStatus: (token) => request("/integrations/slack", { token }),
  setSlackWebhook: (token, webhookUrl) =>
    request("/integrations/slack", { method: "PUT", token, body: { webhook_url: webhookUrl } }),
  sendSlackTest: (token) => request("/integrations/slack/test", { method: "POST", token }),
  disconnectSlack: (token) => request("/integrations/slack", { method: "DELETE", token }),

  // ---- webhooks ----
  listWebhookEventTypes: (token) => request("/webhooks/event-types", { token }),
  listWebhooks: (token) => request("/webhooks", { token }),
  createWebhook: (token, url, eventTypes) =>
    request("/webhooks", { method: "POST", token, body: { url, event_types: eventTypes } }),
  updateWebhook: (token, id, body) => request(`/webhooks/${id}`, { method: "PATCH", token, body }),
  deleteWebhook: (token, id) => request(`/webhooks/${id}`, { method: "DELETE", token }),

  // ---- API keys ----
  listApiKeys: (token) => request("/api-keys", { token }),

  // ---- branding (white-label) ----
  getBranding: (token) => request("/agency/branding", { token }),
  setBrandName: (token, brandName) => request("/agency/branding", { method: "PUT", token, body: { brand_name: brandName } }),
  uploadLogo: (token, fileObj) => {
    const fd = new FormData();
    fd.append("file", fileObj);
    return request("/agency/branding/logo", { method: "POST", token, formData: fd });
  },
  removeLogo: (token) => request("/agency/branding/logo", { method: "DELETE", token }),

  // ---- billing receipts ----
  listReceipts: (token) => request("/billing/receipts", { token }),
  getReceipt: (token, id) => request(`/billing/receipts/${id}`, { token }),

  // ---- employee record ----
  getMyMembership: (token) => request("/team/me", { token }),
  getAccountDetails: (token) => request("/account/details", { token }),
  setEmployeeRecord: (token, userId, body) =>
    request(`/team/members/${userId}/employee-record`, { method: "PATCH", token, body }),

  // ---- 1:1 direct messages ----
  listConversations: (token) => request("/direct-messages/conversations", { token }),
  getDirectThread: (token, otherUserId, taskId, projectId) => {
    const params = new URLSearchParams();
    if (taskId) params.set("task_id", taskId);
    if (projectId) params.set("project_id", projectId);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return request(`/direct-messages/thread/${otherUserId}${qs}`, { token });
  },
  sendDirectMessage: (token, body) => request("/direct-messages", { method: "POST", token, body }),
  sendDirectMessageWithAttachment: (token, { recipientUserId, caption, taskId, projectId, fileObj }) => {
    const fd = new FormData();
    fd.append("recipient_user_id", recipientUserId);
    fd.append("caption", caption || "");
    if (taskId) fd.append("task_id", taskId);
    if (projectId) fd.append("project_id", projectId);
    fd.append("file", fileObj);
    return request("/direct-messages/upload", { method: "POST", token, formData: fd });
  },
  toggleDirectMessageReaction: (token, messageId, emoji) =>
    request(`/direct-messages/${messageId}/reactions?emoji=${encodeURIComponent(emoji)}`, { method: "POST", token }),

  // ---- rich team (group) chat, per-project or agency-wide ----
  sendTeamMessageWithAttachment: (token, projectId, fileObj, caption) => {
    const fd = new FormData();
    fd.append("file", fileObj);
    fd.append("caption", caption || "");
    return request(projectId ? `/projects/${projectId}/chat/upload` : "/team/chat/upload",
                    { method: "POST", token, formData: fd });
  },
  createTeamPoll: (token, projectId, question, options) =>
    request(projectId ? `/projects/${projectId}/chat/poll` : "/team/chat/poll",
            { method: "POST", token, body: { question, options } }),
  voteOnTeamPoll: (token, pollId, optionId) =>
    request(`/team-chat/polls/${pollId}/vote`, { method: "POST", token, body: { option_id: optionId } }),
  toggleTeamMessageReaction: (token, messageId, emoji) =>
    request(`/team-chat/${messageId}/reactions`, { method: "POST", token, body: { emoji } }),
  createApiKey: (token, name) => request("/api-keys", { method: "POST", token, body: { name } }),
  revokeApiKey: (token, id) => request(`/api-keys/${id}`, { method: "DELETE", token }),

  // ---- Calendar ----
  getCalendarStatus: (token) => request("/integrations/calendar/status", { token }),
  getUpcomingCalendarEvents: (token) => request("/integrations/calendar/events", { token }),
  connectCalendar: (token) => request("/integrations/calendar/connect", { token }),
  disconnectCalendar: (token) => request("/integrations/calendar", { method: "DELETE", token }),

  // ---- Standups ----
  listStandups: (token, projectId) => request(`/projects/${projectId}/standups`, { token }),
  createStandup: (token, projectId, body) => request(`/projects/${projectId}/standups`, { method: "POST", token, body }),
  toggleStandup: (token, id, isActive) => request(`/standups/${id}?is_active=${isActive}`, { method: "PATCH", token }),
  deleteStandup: (token, id) => request(`/standups/${id}`, { method: "DELETE", token }),
};

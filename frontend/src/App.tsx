import { FormEvent, useEffect, useMemo, useState } from "react";

type User = { id: number; email: string; display_name: string; in_app_notifications_enabled: boolean; email_verified: boolean };
type Item = {
  id: number; name: string; description: string; category: string; location: string;
  date_reported: string; item_type: "lost" | "found"; status: "active" | "resolved";
};
type ItemList = { items: Item[]; total: number; limit: number; offset: number };
type Claim = { id: number; item_id: number; claimant_id: number; evidence_type: string; evidence_details: string; status: string; created_at: string };
type ClaimEvidenceFile = { id: number; claim_id: number; original_name: string; content_type: string; size_bytes: number; created_at: string; download_url: string };
type Conversation = {
  id: number; item_id: number; claimant_id: number; finder_id: number; status: string; handover_location: string | null;
  handover_at: string | null; claimant_confirmed: boolean; finder_confirmed: boolean;
  owner_approved: boolean; owner_approved_at: string | null;
};
type Message = { id: number; sender_id: number; body: string; created_at: string };
type Notice = { id: number; title: string; body: string; is_read: boolean; created_at: string };
type AdminOverview = {
  active_items: number; hidden_items: number; resolved_items: number; pending_claims: number;
  pending_reports: number; active_users: number; suspended_users: number;
};
type PublicSuccessStory = { id: number; title: string; summary: string; completed_at: string };
type PublicActivity = { total_active: number; lost_count: number; found_count: number };
type DiscoveryFacets = PublicActivity & { categories: { value: string; count: number }[]; locations: { value: string; count: number }[] };
type Reunion = { id: number; item_name: string; finder_id: number; claimant_id: number; completed_at: string };
type StoryConsent = { reunion_id: number; finder_consented: boolean; claimant_consented: boolean; status: string };
type AdminStory = { id: number; reunion_id: number; finder_consented: boolean; claimant_consented: boolean; status: string; item_name_for_moderation: string; created_at: string };

const API_ROOT = import.meta.env.VITE_API_URL || "/api";

async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const token = sessionStorage.getItem("findx_token");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData) && !(options.body instanceof URLSearchParams)) {
    headers.set("Content-Type", "application/json");
  }
  if (options.body instanceof URLSearchParams) headers.set("Content-Type", "application/x-www-form-urlencoded");
  const response = await fetch(`${API_ROOT}${path}`, { ...options, headers });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload = await response.json();
      message = payload.detail || message;
    } catch {
      // Keep the HTTP status message when the server response is not JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">(() => localStorage.getItem("findx_theme") === "dark" ? "dark" : "light");
  const [tab, setTab] = useState("discover");
  const [items, setItems] = useState<Item[]>([]);
  const [total, setTotal] = useState(0);
  const [query, setQuery] = useState("");
  const [itemType, setItemType] = useState("found");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [discoveryFacets, setDiscoveryFacets] = useState<DiscoveryFacets>({ total_active: 0, lost_count: 0, found_count: 0, categories: [], locations: [] });
  const [loadingItems, setLoadingItems] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register" | "forgot" | "reset" | "resend" | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [displayName, setDisplayName] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reportType, setReportType] = useState<"lost" | "found">("lost");
  const [reportName, setReportName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("Personal belongings");
  const [location, setLocation] = useState("");
  const [dateReported, setDateReported] = useState(new Date().toISOString().slice(0, 10));
  const [files, setFiles] = useState<File[]>([]);
  const [claimTarget, setClaimTarget] = useState<Item | null>(null);
  const [selectedItem, setSelectedItem] = useState<Item | null>(null);
  const [evidenceType, setEvidenceType] = useState("distinctive_features");
  const [evidenceDetails, setEvidenceDetails] = useState("");
  const [claims, setClaims] = useState<Claim[]>([]);
  const [reviewClaims, setReviewClaims] = useState<Claim[]>([]);
  const [claimEvidence, setClaimEvidence] = useState<Record<number, ClaimEvidenceFile[]>>({});
  const [claimFiles, setClaimFiles] = useState<File[]>([]);
  const [additionalClaimFiles, setAdditionalClaimFiles] = useState<Record<number, File[]>>({});
  const [uploadingClaimId, setUploadingClaimId] = useState<number | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedConversation, setSelectedConversation] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [messageBody, setMessageBody] = useState("");
  const [handoverLocation, setHandoverLocation] = useState("");
  const [handoverAt, setHandoverAt] = useState("");
  const [ownerSafetyChecks, setOwnerSafetyChecks] = useState({ evidenceReviewed: false, trustConfirmed: false, publicMeeting: false });
  const [notifications, setNotifications] = useState<Notice[]>([]);
  const [profileName, setProfileName] = useState("");
  const [notificationsEnabled, setNotificationsEnabled] = useState(true);
  const [adminOverview, setAdminOverview] = useState<AdminOverview | null>(null);
  const [successStories, setSuccessStories] = useState<PublicSuccessStory[]>([]);
  const [publicActivity, setPublicActivity] = useState<PublicActivity>({ total_active: 0, lost_count: 0, found_count: 0 });
  const [activityLoaded, setActivityLoaded] = useState(false);
  const [activityAvailable, setActivityAvailable] = useState(false);
  const [activeStoryIndex, setActiveStoryIndex] = useState(0);
  const [authSubmitting, setAuthSubmitting] = useState(false);
  const [myReunions, setMyReunions] = useState<Reunion[]>([]);
  const [storyConsents, setStoryConsents] = useState<Record<number, StoryConsent>>({});
  const [adminStories, setAdminStories] = useState<AdminStory[]>([]);
  const [storyDrafts, setStoryDrafts] = useState<Record<number, { title: string; summary: string; privacyReviewed: boolean }>>({});

  async function loadClaimEvidence(claimIds: number[]) {
    const entries = await Promise.all(claimIds.map(async (claimId) => {
      const rows = await api<ClaimEvidenceFile[]>(`/claims/${claimId}/evidence`);
      return [claimId, rows] as const;
    }));
    setClaimEvidence((current) => ({ ...current, ...Object.fromEntries(entries) }));
  }

  async function uploadClaimEvidence(claimId: number, selectedFiles: File[]) {
    for (const file of selectedFiles) {
      const form = new FormData();
      form.append("file", file);
      await api<ClaimEvidenceFile>(`/claims/${claimId}/evidence`, { method: "POST", body: form });
    }
    await loadClaimEvidence([claimId]);
  }

  function selectClaimEvidenceFiles(selected: File[], alreadyUploaded = 0) {
    if (selected.length + alreadyUploaded > 5) {
      setError("A claim can contain at most five evidence files.");
      return [];
    }
    if (selected.some((file) => file.size > 10 * 1024 * 1024)) {
      setError("Each evidence file must be 10 MB or smaller.");
      return [];
    }
    setError("");
    return selected;
  }

  async function downloadClaimEvidence(file: ClaimEvidenceFile) {
    try {
      const token = sessionStorage.getItem("findx_token");
      const response = await fetch(`${API_ROOT}${file.download_url}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) throw new Error(`Download failed (${response.status})`);
      const objectUrl = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = file.original_name;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(objectUrl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download evidence.");
    }
  }

  async function loadItems(search = query, type = itemType, categoryValue = categoryFilter, locationValue = locationFilter, from = dateFrom, to = dateTo) {
    setLoadingItems(true);
    setError("");
    try {
      const params = new URLSearchParams({ limit: "50", sort_by: "date_reported", sort_order: "desc" });
      if (search.trim()) params.set("q", search.trim());
      if (type !== "all") params.set("item_type", type);
      if (categoryValue.trim()) params.set("category", categoryValue.trim());
      if (locationValue.trim()) params.set("location", locationValue.trim());
      if (from) params.set("date_from", from);
      if (to) params.set("date_to", to);
      const result = await api<ItemList>(`/items?${params.toString()}`);
      setItems(result.items);
      setTotal(result.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load listings.");
    } finally {
      setLoadingItems(false);
    }
  }

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("findx_theme", theme);
  }, [theme]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const verificationToken = params.get("verify_email");
    const passwordToken = params.get("reset_password");
    if (verificationToken) {
      api("/auth/verify-email", { method: "POST", body: JSON.stringify({ token: verificationToken }) })
        .then(() => setNotice("Your email is verified. You can now sign in."))
        .catch((err) => setError(err instanceof Error ? err.message : "Could not verify your email."));
      window.history.replaceState({}, "", window.location.pathname);
    }
    if (passwordToken) { setResetToken(passwordToken); setAuthMode("reset"); window.history.replaceState({}, "", window.location.pathname); }
    loadItems("", "found");
    api<PublicSuccessStory[]>("/success-stories").then((rows) => setSuccessStories(Array.isArray(rows) ? rows : [])).catch(() => setSuccessStories([]));

    const token = sessionStorage.getItem("findx_token");
    if (token) {
      api<User>("/auth/me").then((profile) => {
        setUser(profile);
        setProfileName(profile.display_name);
        setNotificationsEnabled(profile.in_app_notifications_enabled);
      }).catch(() => {
        sessionStorage.removeItem("findx_token");
      });
    }
  }, []);

  useEffect(() => {
    let active = true;
    const refreshActivity = () => {
      api<DiscoveryFacets>("/items/facets").then((stats) => {
        if (!active) return;
        setDiscoveryFacets({ ...stats, categories: Array.isArray(stats.categories) ? stats.categories : [], locations: Array.isArray(stats.locations) ? stats.locations : [] });
        setPublicActivity({ total_active: Number(stats.total_active) || 0, lost_count: Number(stats.lost_count) || 0, found_count: Number(stats.found_count) || 0 });
        setActivityAvailable(true);
        setActivityLoaded(true);
      }).catch(() => { if (active) { setActivityAvailable(false); setActivityLoaded(true); } });
    };
    refreshActivity();
    const refreshTimer = window.setInterval(refreshActivity, 60000);
    return () => { active = false; window.clearInterval(refreshTimer); };
  }, []);

  useEffect(() => {
    if (!user) return;
    if (tab === "claims") {
      api<Claim[]>("/claims/me").then(async (rows) => {
        setClaims(rows);
        await loadClaimEvidence(rows.map((claim) => claim.id));
      }).catch((err) => setError(err.message));
    }
    if (tab === "review") {
      api<Claim[]>("/claims/review").then(async (rows) => {
        setReviewClaims(rows);
        await loadClaimEvidence(rows.map((claim) => claim.id));
      }).catch((err) => setError(err.message));
    }
    if (tab === "inbox") {
      api<Conversation[]>("/conversations").then((rows) => {
        setConversations(rows);
        if (rows.length && selectedConversation === null) setSelectedConversation(rows[0].id);
      }).catch((err) => setError(err.message));
    }
    if (tab === "notifications") {
      api<{ items: Notice[] }>("/notifications/me").then((result) => setNotifications(result.items))
        .catch((err) => setError(err.message));
    }
    if (tab === "reunions") {
      api<Reunion[]>("/reunions/me").then(async (rows) => {
        setMyReunions(rows);
        const entries = await Promise.all(rows.map(async (row) => {
          const consent = await api<StoryConsent>(`/reunions/${row.id}/story-consent`);
          return [row.id, consent] as const;
        }));
        setStoryConsents(Object.fromEntries(entries));
      }).catch((err) => setError(err.message));
    }
    if (tab === "admin") {
      api<AdminOverview>("/admin/overview").then(setAdminOverview).catch((err) => setError(err.message));
      api<AdminStory[]>("/admin/success-stories?story_status=pending").then(setAdminStories).catch((err) => setAdminStories([]));
    }
  }, [tab, user]);

  useEffect(() => {
    if (!user || tab !== "inbox" || selectedConversation === null) return;
    api<Message[]>(`/conversations/${selectedConversation}/messages`)
      .then(setMessages).catch((err) => setError(err.message));
    const active = conversations.find((row) => row.id === selectedConversation);
    if (active) {
      setHandoverLocation(active.handover_location || "");
      setHandoverAt(active.handover_at ? new Date(active.handover_at).toISOString().slice(0, 16) : "");
    }
  }, [selectedConversation, tab, user, conversations]);

  const previews = useMemo(() => files.map((file) => ({
    name: file.name,
    url: URL.createObjectURL(file),
    video: file.type.startsWith("video/"),
  })), [files]);

  async function submitAuth(event: FormEvent) {
    event.preventDefault();
    setError("");
    setAuthSubmitting(true);
    try {
      if (authMode === "resend") {
        const result = await api<{ message: string }>("/auth/resend-verification", { method: "POST", body: JSON.stringify({ email }) });
        setNotice(result.message);
        setAuthMode("login");
        return;
      }
      if (authMode === "forgot") {
        const result = await api<{ message: string }>("/auth/forgot-password", {
          method: "POST", body: JSON.stringify({ email }),
        });
        setNotice(result.message);
        setAuthMode("login");
        return;
      }
      if (authMode === "reset") {
        const result = await api<{ message: string }>("/auth/reset-password", {
          method: "POST", body: JSON.stringify({ token: resetToken, new_password: newPassword }),
        });
        setNotice(result.message);
        setPassword("");
        setNewPassword("");
        setAuthMode("login");
        return;
      }
      if (authMode === "register") {
        const created = await api<User>("/auth/register", {
          method: "POST",
          body: JSON.stringify({ email, display_name: displayName, password }),
        });
        if (!created.email_verified) {
          setNotice("Account created. Check your inbox for the verification link before signing in.");
          setAuthMode(null);
          return;
        }
      }
      const token = await api<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: new URLSearchParams({ username: email, password }),
      });
      sessionStorage.setItem("findx_token", token.access_token);
      const profile = await api<User>("/auth/me");
      setUser(profile);
      setProfileName(profile.display_name);
      setNotificationsEnabled(profile.in_app_notifications_enabled);
      setAuthMode(null);
      setNotice("You're signed in. Welcome to Find-X.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not complete the account request.");
    } finally {
      setAuthSubmitting(false);
    }
  }

  async function resendVerification() {
    try {
      const result = await api<{ message: string }>("/auth/resend-verification", { method: "POST" });
      setNotice(result.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend the verification email.");
    }
  }

  async function submitReport(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const item = await api<Item>("/items", {
        method: "POST",
        body: JSON.stringify({
          name: reportName, description, category, location,
          date_reported: dateReported, item_type: reportType,
        }),
      });
      for (const file of files) {
        const form = new FormData();
        form.append("file", file);
        await api(`/items/${item.id}/media`, { method: "POST", body: form });
      }
      setNotice("Your listing has been published.");
      setReportName("");
      setDescription("");
      setLocation("");
      setFiles([]);
      setTab("discover");
      await loadItems("", "all");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not publish the listing.");
    }
  }

  async function submitClaim(event: FormEvent) {
    event.preventDefault();
    if (!claimTarget) return;
    let createdClaimId: number | null = null;
    try {
      const created = await api<Claim>("/claims", {
        method: "POST",
        body: JSON.stringify({
          item_id: claimTarget.id,
          evidence_type: evidenceType,
          evidence_details: evidenceDetails,
        }),
      });
      createdClaimId = created.id;
      if (claimFiles.length) await uploadClaimEvidence(created.id, claimFiles);
      setClaimTarget(null);
      setEvidenceDetails("");
      setClaimFiles([]);
      setNotice("Your ownership claim and supporting files were sent privately to the finder.");
    } catch (err) {
      if (createdClaimId !== null) {
        setClaimTarget(null);
        setEvidenceDetails("");
        setClaimFiles([]);
        setTab("claims");
        setError(`Claim #${createdClaimId} was created, but an attachment could not be uploaded. You can retry from My claims. ${err instanceof Error ? err.message : ""}`);
      } else {
        setError(err instanceof Error ? err.message : "Could not submit your claim.");
      }
    }
  }

  async function uploadAdditionalClaimEvidence(event: FormEvent, claimId: number) {
    event.preventDefault();
    const selected = additionalClaimFiles[claimId] || [];
    if (!selected.length) return;
    setUploadingClaimId(claimId);
    try {
      await uploadClaimEvidence(claimId, selected);
      setAdditionalClaimFiles((current) => ({ ...current, [claimId]: [] }));
      setNotice("Your additional ownership evidence was uploaded privately.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload the evidence files.");
    } finally {
      setUploadingClaimId(null);
    }
  }

  async function decideClaim(claimId: number, decision: "approved" | "rejected") {
    try {
      await api(`/claims/${claimId}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      setReviewClaims((rows) => rows.map((claim) => claim.id === claimId ? { ...claim, status: decision } : claim));
      setNotice(decision === "approved" ? "Claim approved. A private conversation is now available." : "Claim rejected. The claimant has been notified.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the claim.");
    }
  }

  async function sendMessage(event: FormEvent) {
    event.preventDefault();
    if (!selectedConversation) return;
    try {
      await api(`/conversations/${selectedConversation}/messages`, {
        method: "POST", body: JSON.stringify({ body: messageBody }),
      });
      setMessageBody("");
      setMessages(await api<Message[]>(`/conversations/${selectedConversation}/messages`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send message.");
    }
  }

  async function proposeHandover(event: FormEvent) {
    event.preventDefault();
    if (!selectedConversation || !handoverAt) return;
    try {
      await api(`/conversations/${selectedConversation}/handover`, {
        method: "PUT",
        body: JSON.stringify({
          handover_location: handoverLocation,
          handover_at: new Date(handoverAt).toISOString(),
        }),
      });
      setNotice("Handover proposal sent. Both parties must confirm when the item is returned.");
      setConversations(await api<Conversation[]>("/conversations"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not propose handover.");
    }
  }

  async function approveOwnerConsent() {
    if (!selectedConversation) return;
    try {
      const updated = await api<Conversation>(`/conversations/${selectedConversation}/owner-consent`, {
        method: "POST",
        body: JSON.stringify({
          evidence_reviewed: ownerSafetyChecks.evidenceReviewed,
          safety_acknowledged: ownerSafetyChecks.trustConfirmed,
          public_meeting_agreed: ownerSafetyChecks.publicMeeting,
        }),
      });
      setConversations((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setNotice("Your safety checks are recorded. You have approved proceeding to a handover discussion.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your handover consent.");
    }
  }

  async function confirmHandover() {
    if (!selectedConversation) return;
    try {
      const result = await api<{ completed: boolean; message: string }>(
        `/conversations/${selectedConversation}/handover/confirm`, { method: "POST" },
      );
      setNotice(result.message);
      setConversations(await api<Conversation[]>("/conversations"));
      await loadItems("", "all");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not confirm handover.");
    }
  }

  async function updateStoryConsent(reunionId: number, consent: boolean) {
    try {
      const updated = await api<StoryConsent>(`/reunions/${reunionId}/story-consent`, {
        method: "POST", body: JSON.stringify({ consent }),
      });
      setStoryConsents((current) => ({ ...current, [reunionId]: updated }));
      setNotice(consent
        ? "Your choice is saved. The story stays private until both people consent and an administrator approves it."
        : "Your consent has been withdrawn. The story is no longer public.");
      const stories = await api<PublicSuccessStory[]>("/success-stories");
      setSuccessStories(Array.isArray(stories) ? stories : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update story consent.");
    }
  }

  async function decideSuccessStory(storyId: number, decision: "approved" | "rejected") {
    const draft = storyDrafts[storyId];
    try {
      await api(`/admin/success-stories/${storyId}/decision`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          public_title: decision === "approved" ? draft?.title : null,
          public_summary: decision === "approved" ? draft?.summary : null,
          privacy_reviewed: decision === "approved" ? draft?.privacyReviewed === true : false,
        }),
      });
      setAdminStories((rows) => rows.filter((row) => row.id !== storyId));
      const stories = await api<PublicSuccessStory[]>("/success-stories");
      setSuccessStories(Array.isArray(stories) ? stories : []);
      setNotice(decision === "approved" ? "The anonymous story is now published." : "The story was rejected and remains private.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not review the success story.");
    }
  }

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    try {
      const updated = await api<User>("/auth/me", {
        method: "PATCH",
        body: JSON.stringify({
          display_name: profileName,
          in_app_notifications_enabled: notificationsEnabled,
        }),
      });
      setUser(updated);
      setNotice("Your profile settings were saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    }
  }

  async function markAllRead() {
    try {
      await api("/notifications/read-all", { method: "POST" });
      setNotifications((rows) => rows.map((row) => ({ ...row, is_read: true })));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update notifications.");
    }
  }

  function signOut() {
    sessionStorage.removeItem("findx_token");
    setUser(null);
    setTab("discover");
    setNotice("You have signed out.");
  }

  const tabs = [
    ["discover", "Discover"], ["report", "Report an item"], ["claims", "My claims"],
    ["review", "Claims to review"], ["inbox", "Messages"], ["reunions", "Reunions & stories"], ["notifications", "Notifications"], ["profile", "Profile"], ["admin", "Admin"],
  ] as const;

  if (!user && authMode) {
    const title = authMode === "login" ? "Welcome back" : authMode === "register" ? "Create your account" : authMode === "forgot" ? "Reset your password" : authMode === "resend" ? "Verify your email" : "Choose a new password";
    const description = authMode === "login"
      ? "Sign in to manage your listings, claims and conversations."
      : authMode === "register"
        ? "Create a free account to report items and manage ownership claims."
        : authMode === "forgot"
          ? "Enter the email address linked to your account and we’ll send a reset link if an account exists."
          : authMode === "resend"
            ? "Enter your email address and we’ll send a fresh verification link if your account needs one."
            : "Choose a new password for your Find-X account.";
    return (
      <div className="auth-page">
        <header className="auth-page-header">
          <a className="brand" href="/" onClick={(event) => { event.preventDefault(); setAuthMode(null); setError(""); setNotice(""); }} aria-label="Find-X home">
            <span className="brand-mark">f</span><span>find<span className="brand-x">-x</span></span>
          </a>
          <button className="theme-toggle" type="button" onClick={() => setTheme((current) => current === "light" ? "dark" : "light")} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`} aria-pressed={theme === "dark"}>
            <span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span><span className="theme-toggle-label">{theme === "light" ? "Dark" : "Light"}</span>
          </button>
        </header>
        <main className="auth-layout">
          <aside className="auth-welcome" aria-label="About Find-X">
            <span className="eyebrow">Find-X · Across Nigeria</span>
            <div className="auth-welcome-copy">
              <h2>Lost something?<br /><em>Let’s bring it home.</em></h2>
              <p>A little help from the community can make a big difference. Find what matters, return what belongs, and bring good things home.</p>
            </div>
            <div className="auth-illustration" aria-hidden="true">
              <span className="auth-orbit auth-orbit-one"></span><span className="auth-orbit auth-orbit-two"></span>
              <div className="auth-object auth-object-bag"><span>⌑</span></div>
              <div className="auth-object auth-object-keys"><span>⚿</span></div>
              <div className="auth-object auth-object-phone"><span>▯</span></div>
              <span className="auth-illustration-spark spark-a">✳</span><span className="auth-illustration-spark spark-b">✦</span>
              <span className="auth-illustration-caption">Lost. Found. Reunited.</span>
            </div>
            <div className="auth-live-panel" aria-label="Live public listing activity">
              <div className="auth-live-heading"><span className="live-indicator"></span><strong>Community activity</strong><small>{activityLoaded ? "Updated every minute" : "Loading activity…"}</small></div>
              <div className="auth-live-stats">
                <div><strong>{activityLoaded ? publicActivity.total_active.toLocaleString() : "—"}</strong><span>Active listings</span></div>
                <div><strong>{activityLoaded ? publicActivity.lost_count.toLocaleString() : "—"}</strong><span>Reported lost</span></div>
                <div><strong>{activityLoaded ? publicActivity.found_count.toLocaleString() : "—"}</strong><span>Items found</span></div>
              </div>
            </div>
            <div className="auth-trust-points"><span>✓ Browse public listings freely</span><span>✓ Private ownership checks</span><span>✓ Safer, community-led reunions</span></div>
            {successStories.length > 0 && <div className="auth-featured-story" aria-live="polite">
              <div className="auth-featured-story-heading"><span>✳ A community reunion</span><span>{activeStoryIndex + 1} / {successStories.length}</span></div>
              <strong>{successStories[activeStoryIndex % successStories.length].title}</strong>
              <p>{successStories[activeStoryIndex % successStories.length].summary}</p>
              <div className="auth-story-controls">
                <small>Shared anonymously with mutual consent</small>
                {successStories.length > 1 && <span><button type="button" aria-label="Previous success story" onClick={() => setActiveStoryIndex((index) => (index - 1 + successStories.length) % successStories.length)}>←</button><button type="button" aria-label="Next success story" onClick={() => setActiveStoryIndex((index) => (index + 1) % successStories.length)}>→</button></span>}
              </div>
            </div>}
          </aside>
          <section className="auth-card" aria-labelledby="auth-title">
            <button type="button" className="auth-back" onClick={() => { setAuthMode(null); setError(""); setNotice(""); }}>← Back to browsing</button>
            <span className="eyebrow">{authMode === "login" ? "Your Find-X account" : authMode === "register" ? "Join the community" : "Account assistance"}</span>
            <h1 id="auth-title">{title}</h1>
            <p className="auth-description">{description}</p>
            {error && <div className="alert alert-error" role="alert">{error}<button type="button" onClick={() => setError("")}>×</button></div>}
            {notice && <div className="alert alert-success" role="status">{notice}<button type="button" onClick={() => setNotice("")}>×</button></div>}
            <form className="auth-form" onSubmit={submitAuth}>
              {authMode === "register" && <label>Your name<input required minLength={2} autoComplete="name" value={displayName} onChange={(event) => setDisplayName(event.target.value)} placeholder="Enter your name" /></label>}
              {authMode !== "reset" && <label>Email address<input required type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></label>}
              {(authMode === "login" || authMode === "register") && <label>Password
                <span className="auth-password-field"><input required type={showPassword ? "text" : "password"} autoComplete={authMode === "register" ? "new-password" : "current-password"} minLength={authMode === "register" ? 10 : undefined} value={password} onChange={(event) => setPassword(event.target.value)} placeholder={authMode === "register" ? "At least 10 characters" : "Enter your password"} /><button type="button" className="password-visibility" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? "Hide" : "Show"}</button></span>
                {authMode === "register" && <small className="auth-field-hint">Use at least 10 characters for a stronger password.</small>}
              </label>}
              {authMode === "reset" && <label>New password<input required type={showPassword ? "text" : "password"} minLength={10} autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} placeholder="At least 10 characters" /></label>}
              <button className="button button-dark button-large auth-submit" type="submit" disabled={authSubmitting}>{authSubmitting ? "Please wait…" : authMode === "login" ? "Sign in" : authMode === "register" ? "Create free account" : authMode === "forgot" ? "Send reset link" : authMode === "resend" ? "Send verification link" : "Save new password"}</button>
            </form>
            {authMode === "login" && <div className="auth-utility-links"><button type="button" onClick={() => { setError(""); setNotice(""); setAuthMode("forgot"); }}>Forgot password?</button><button type="button" onClick={() => { setError(""); setNotice(""); setAuthMode("resend"); }}>Resend verification email</button></div>}
            <p className="auth-switch">{authMode === "register" ? "Already have an account?" : authMode === "login" ? "New to Find-X?" : "Remembered your password?"} <button type="button" onClick={() => { setError(""); setNotice(""); setShowPassword(false); setAuthMode(authMode === "register" || authMode === "forgot" || authMode === "resend" || authMode === "reset" ? "login" : "register"); }}>{authMode === "register" ? "Sign in" : authMode === "login" ? "Create an account" : "Back to sign in"}</button></p>
            <p className="auth-free-note">Free to use. No NIN or paid verification required to create an account.</p>
          </section>
        </main>
        <footer className="auth-footer"><div className="footer-flag" aria-label="Nigerian flag"><span></span><span></span><span></span></div><small>Find-X · Built for communities across Nigeria.</small></footer>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="skip-link" href="#main-content">Skip to main content</a>
        <a className="brand" href="#" onClick={() => setTab("discover")} aria-label="Find-X home">
          <span className="brand-mark">f</span><span>find<span className="brand-x">-x</span></span>
        </a>
        <nav aria-label="Main navigation">
          <button className={tab === "discover" ? "nav-active" : ""} onClick={() => setTab("discover")}>Browse</button>
          <button className={tab === "report" ? "nav-active" : ""} onClick={() => { setTab("report"); setAuthMode(null); }}>Report an item</button>
          {user && <select className="nav-select" aria-label="Your space" value={tab === "discover" || tab === "report" ? "" : tab} onChange={(e) => setTab(e.target.value)}>
            <option value="">Your space</option>
            {tabs.filter(([key]) => key !== "discover" && key !== "report").map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>}
        </nav>
        <div className="account-actions">
          <button className="theme-toggle" type="button" onClick={() => setTheme((current) => current === "light" ? "dark" : "light")} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`} aria-pressed={theme === "dark"}><span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span><span className="theme-toggle-label">{theme === "light" ? "Dark" : "Light"}</span></button>
          {user ? <><span className="welcome-user">Hello, {user.display_name}</span><button className="button button-outline" onClick={signOut}>Sign out</button></> :
            <button className="button button-dark" onClick={() => setAuthMode("login")}>Sign in</button>}
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        {error && <div className="alert alert-error" role="alert">{error}<button onClick={() => setError("")}>×</button></div>}
        {notice && <div className="alert alert-success" role="status">{notice}<button onClick={() => setNotice("")}>×</button></div>}

        {tab === "discover" && <>
          <section className="hero">
            <div className="hero-copy">
              <span className="eyebrow home-eyebrow"><span className="eyebrow-pulse" /> A little help goes a long way · Nigeria</span>
              <h1>Lost something?<br /><em>Let’s bring it home.</em></h1>
              <p>From Lagos to Kano, Abuja to Port Harcourt, Find-X helps neighbours reconnect people with the things they value. Browse freely, share a find, and help something make its way home.</p>
              <div className="hero-actions">
                <button className="button button-dark button-large" onClick={() => { setReportType("lost"); setTab("report"); setAuthMode(null); }}>I lost something</button>
                <button className="button button-light button-large" onClick={() => { setReportType("found"); setTab("report"); setAuthMode(null); }}>I found something</button>
              </div>
              <div className="trust-note"><span>✳</span> Browse freely — no account needed to look around.</div>
              <div className="home-proof-points"><span>✓ Public listings</span><span>✓ Private ownership claims</span><span>✓ Safer reunions</span></div>
            </div>
            <div className="hero-art home-hero-art" aria-hidden="true">
              <div className="home-art-halo home-art-halo-one" /><div className="home-art-halo home-art-halo-two" />
              <div className="home-art-note home-note-top">A community that cares</div>
              <div className="home-backpack"><span className="backpack-handle" /><span className="backpack-pocket" /><span className="backpack-badge">f</span></div>
              <div className="home-found-object home-keys">⚿</div><div className="home-found-object home-phone">▯</div>
              <div className="home-art-note home-note-bottom"><span>✳</span> Lost · Found · Reunited</div>
              <span className="home-art-spark home-spark-one">✦</span><span className="home-art-spark home-spark-two">✳</span>
            </div>
          </section>

          <section className="home-activity" aria-label="Live Find-X community activity">
            <div className="home-activity-intro"><span className="eyebrow">The community at work</span><h2>Every listing is a chance to help.</h2><p>Real activity from public Find-X listings, refreshed every minute.</p></div>
            <div className="home-activity-stats">
              <article><span className="activity-icon">⌕</span><strong>{activityLoaded && activityAvailable ? publicActivity.total_active.toLocaleString() : activityLoaded ? "—" : "…"}</strong><small>Active listings</small></article>
              <article><span className="activity-icon activity-icon-gold">↗</span><strong>{activityLoaded && activityAvailable ? publicActivity.lost_count.toLocaleString() : activityLoaded ? "—" : "…"}</strong><small>Reported lost</small></article>
              <article><span className="activity-icon activity-icon-soft">✓</span><strong>{activityLoaded && activityAvailable ? publicActivity.found_count.toLocaleString() : activityLoaded ? "—" : "…"}</strong><small>Items found</small></article>
            </div>
            <small className="activity-footnote">{activityLoaded && !activityAvailable ? "Live activity is temporarily unavailable. Please check back shortly." : "Live public totals · No estimated or made-up figures."}</small>
          </section>

          <section className="discovery-section">
            <div className="section-heading">
              <div><span className="eyebrow">Community listings</span><h2>Explore the latest finds</h2><p>{total} active public listings</p></div>
              <button className="button button-outline" onClick={() => { setTab("report"); setAuthMode(null); }}>＋ Add a listing</button>
            </div>
            <div className="discovery-filters" aria-label="Filter public listings">
              <div className="search-row">
                <label className="search-box"><span aria-hidden="true">⌕</span><input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && loadItems()} placeholder="Search items, places or descriptions" aria-label="Search listings" /></label>
                <select value={itemType} onChange={(e) => setItemType(e.target.value)} aria-label="Listing type">
                  <option value="found">Found items</option><option value="lost">Lost items</option><option value="all">All listings</option>
                </select>
                <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} aria-label="Filter by category">
                  <option value="">All categories</option>{discoveryFacets.categories.map((entry) => <option key={entry.value} value={entry.value}>{entry.value} ({entry.count})</option>)}
                </select>
                <select value={locationFilter} onChange={(e) => setLocationFilter(e.target.value)} aria-label="Filter by location">
                  <option value="">All locations</option>{discoveryFacets.locations.map((entry) => <option key={entry.value} value={entry.value}>{entry.value} ({entry.count})</option>)}
                </select>
              </div>
              <div className="discovery-filter-bottom">
                <label>From <input type="date" value={dateFrom} max={dateTo || undefined} onChange={(e) => setDateFrom(e.target.value)} aria-label="Date from" /></label>
                <label>To <input type="date" value={dateTo} min={dateFrom || undefined} onChange={(e) => setDateTo(e.target.value)} aria-label="Date to" /></label>
                <div className="discovery-filter-actions"><button className="button button-dark" onClick={() => loadItems() } disabled={loadingItems}>{loadingItems ? "Searching…" : "Apply filters"}</button><button className="button button-outline" onClick={() => { setQuery(""); setItemType("found"); setCategoryFilter(""); setLocationFilter(""); setDateFrom(""); setDateTo(""); loadItems("", "found", "", "", "", ""); }} disabled={loadingItems}>Clear filters</button></div>
              </div>
            </div>
            <div className="item-grid">
              {items.map((item) => <article className="item-card" key={item.id}>
                <div className={`item-illustration illustration-${item.item_type}`}><span>{item.item_type === "found" ? "FOUND ITEM" : "LOST ITEM"}</span><b>{item.item_type === "found" ? "✳" : "⌕"}</b></div>
                <div className="item-card-body">
                  <div className="item-meta"><span>{item.category}</span><span>{new Date(item.date_reported).toLocaleDateString()}</span></div>
                  <h3>{item.name}</h3><p>{item.description}</p>
                  <div className="item-location">⌖ {item.location}</div>
                  <button className="text-action" onClick={() => setSelectedItem(item)}>View details <span>→</span></button>
                  {item.item_type === "found" && <button className="text-action" onClick={() => user ? setClaimTarget(item) : setAuthMode("login")}>This might be mine <span>→</span></button>}
                </div>
              </article>)}
              {!items.length && <div className="empty-state"><span>✳</span><h3>{loadingItems ? "Finding listings…" : "No listings match those filters"}</h3><p>{loadingItems ? "Please wait while we search public listings." : "Try changing your keywords, category, location or date range."}</p></div>}
            </div>
          </section>

          <section className="success-stories-section">
            <div className="section-heading">
              <div><span className="eyebrow">Good things happen here</span><h2>Stories that found their way home</h2><p>Shared anonymously, only with permission from both people and approval by our moderation team.</p></div>
            </div>
            <div className="success-story-grid">
              {successStories.map((story) => <article className="success-story-card" key={story.id}>
                <span className="success-story-mark" aria-hidden="true">✳</span>
                <span className="eyebrow">A Find-X reunion</span>
                <h3>{story.title}</h3><p>{story.summary}</p>
                <small>Shared with mutual consent · {new Date(story.completed_at).toLocaleDateString()}</small>
              </article>)}
              {!successStories.length && <div className="success-story-empty"><strong>Every reunion starts with a little kindness.</strong><p>When both people choose to share a story and our team approves it, it will appear here. No one is ever required to participate.</p></div>}
            </div>
          </section>
        </>}

        {tab === "report" && <section className="workspace">
          <div className="workspace-heading"><span className="eyebrow">Share a little detail</span><h1>Tell the community</h1><p>A clear description helps the right person recognise an item.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} onRegister={() => setAuthMode("register")} /> : <form className="form-card" onSubmit={submitReport}>
            <div className="choice-row">
              <button type="button" className={reportType === "lost" ? "choice selected" : "choice"} onClick={() => setReportType("lost")}>I lost something</button>
              <button type="button" className={reportType === "found" ? "choice selected" : "choice"} onClick={() => setReportType("found")}>I found something</button>
            </div>
            <p className="report-privacy-note">Keep your public report safe: do not include passwords, bank PINs, full NIN details or other private information. Share ownership proof privately if someone claims the item.</p>
            <label>Item name<input required minLength={2} value={reportName} onChange={(e) => setReportName(e.target.value)} placeholder="e.g. Brown leather wallet" /></label>
            <label>Description<textarea required minLength={10} rows={4} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Describe the item and any useful public details..." /></label>
            <label>Category <span className="field-hint">(choose the closest match)</span><select value={category} onChange={(e) => setCategory(e.target.value)}><option>Personal belongings</option><option>Electronics</option><option>Documents</option><option>Keys</option><option>Bags</option><option>Clothing</option><option>Accessories</option><option>Other</option></select></label>
            <label>Where was it lost or found?<input required minLength={2} value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Wuse 2, Abuja or Ikeja, Lagos" /></label>
            <input type="hidden" value={dateReported} readOnly />
            <label className="upload-zone"><span className="upload-icon">＋</span><strong>Add photos or a short video</strong><small>Use your camera or choose from your gallery. Images up to 10 MB; videos up to 50 MB.</small><input type="file" accept="image/*,video/mp4,video/webm" capture="environment" multiple onChange={(e) => setFiles(Array.from(e.target.files || []))} /></label>
            {previews.length > 0 && <div className="preview-grid">{previews.map((preview) => preview.video ?
              <video key={preview.url} src={preview.url} controls /> :
              <img key={preview.url} src={preview.url} alt={preview.name} />)}</div>}
            <button className="button button-dark button-large" type="submit">Publish listing</button>
          </form>}
        </section>}

        {tab === "claims" && <section className="workspace"><div className="workspace-heading"><span className="eyebrow">Ownership checks</span><h1>My claims</h1><p>Your private evidence stays visible only to you and authorised reviewers.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} /> : claims.length ? <div className="simple-list">{claims.map((claim) => <article key={claim.id}><div className="claim-card-content"><strong>Claim #{claim.id}</strong><p>Item #{claim.item_id} · {claim.evidence_type.replaceAll("_", " ")}</p><small>{claim.evidence_details}</small>
            <div className="evidence-file-list">{(claimEvidence[claim.id] || []).map((file) => <span key={file.id}>{file.original_name} <button type="button" className="text-action" onClick={() => downloadClaimEvidence(file)}>Download</button></span>)}</div>
            {claim.status === "pending" && <form className="evidence-upload" onSubmit={(event) => uploadAdditionalClaimEvidence(event, claim.id)}><label>Add or retry evidence files<input type="file" accept=".pdf,image/jpeg,image/png,image/webp" multiple onChange={(event) => { const selected = selectClaimEvidenceFiles(Array.from(event.target.files || []), (claimEvidence[claim.id] || []).length); setAdditionalClaimFiles((current) => ({ ...current, [claim.id]: selected })); }} /></label><small>PDF, JPEG, PNG or WebP · up to 10 MB each · five files per claim</small><button className="button button-outline" disabled={uploadingClaimId === claim.id || !(additionalClaimFiles[claim.id] || []).length}>{uploadingClaimId === claim.id ? "Uploading…" : "Upload evidence"}</button></form>}
          </div><span className="status-pill">{claim.status}</span></article>)}</div> : <div className="empty-state"><h3>No claims submitted</h3><p>When you recognise a found item, submit private evidence to start an ownership check.</p></div>}
        </section>}

        {tab === "review" && <section className="workspace"><div className="workspace-heading"><span className="eyebrow">Finder workspace</span><h1>Claims to review</h1><p>Review private ownership details and supporting files before making a decision.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} /> : reviewClaims.length ? <div className="simple-list">{reviewClaims.map((claim) => <article key={claim.id}><div className="claim-card-content"><strong>Claim #{claim.id} · Item #{claim.item_id}</strong><p>Claimant #{claim.claimant_id} · {claim.evidence_type.replaceAll("_", " ")}</p><small>{claim.evidence_details}</small>
            <div className="evidence-file-list">{(claimEvidence[claim.id] || []).map((file) => <span key={file.id}>{file.original_name} · {Math.ceil(file.size_bytes / 1024)} KB <button type="button" className="text-action" onClick={() => downloadClaimEvidence(file)}>Download securely</button></span>)}</div>
            {claim.status === "pending" && <div className="claim-decision-actions"><button className="button button-dark" onClick={() => decideClaim(claim.id, "approved")}>Approve claim</button><button className="button button-outline" onClick={() => decideClaim(claim.id, "rejected")}>Reject claim</button></div>}
          </div><span className="status-pill">{claim.status}</span></article>)}</div> : <div className="empty-state"><h3>No claims to review</h3><p>When someone claims an item you reported found, it will appear here.</p></div>}
        </section>}

        {tab === "inbox" && <section className="workspace"><div className="workspace-heading"><span className="eyebrow">Private conversations</span><h1>Messages</h1><p>Only the finder and claimant can see these conversations.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} /> : <div className="inbox-layout"><aside className="conversation-list">{conversations.map((row) => <button key={row.id} className={selectedConversation === row.id ? "conversation-choice active" : "conversation-choice"} onClick={() => setSelectedConversation(row.id)}><strong>Item #{row.item_id}</strong><small>{row.status.replaceAll("_", " ")}</small></button>)}{!conversations.length && <p>No conversations yet.</p>}</aside>
            <div className="chat-panel">{selectedConversation ? <>
              <div className="message-list">{messages.map((message) => <div key={message.id} className={message.sender_id === user.id ? "message own" : "message"}>{message.body}<small>{new Date(message.created_at).toLocaleString()}</small></div>)}</div>
              <form className="message-compose" onSubmit={sendMessage}><input value={messageBody} onChange={(e) => setMessageBody(e.target.value)} required maxLength={2000} placeholder="Write a private message..." /><button className="button button-dark">Send</button></form>
              {(() => {
                const activeConversation = conversations.find((row) => row.id === selectedConversation);
                if (!activeConversation || activeConversation.status === "completed") return null;
                if (!activeConversation.owner_approved && user?.id === activeConversation.claimant_id) return <div className="owner-consent-card">
                  <span className="eyebrow">Your final say</span>
                  <strong>Before you agree to meet</strong>
                  <p>You are the person claiming ownership. Review the claimant/finder's information and decide whether you feel comfortable proceeding. Find-X cannot guarantee another person's honesty.</p>
                  <label><input type="checkbox" checked={ownerSafetyChecks.evidenceReviewed} onChange={(e) => setOwnerSafetyChecks((current) => ({ ...current, evidenceReviewed: e.target.checked }))} /> I have reviewed the private ownership evidence and any supporting information.</label>
                  <label><input type="checkbox" checked={ownerSafetyChecks.trustConfirmed} onChange={(e) => setOwnerSafetyChecks((current) => ({ ...current, trustConfirmed: e.target.checked }))} /> I am comfortable proceeding and understand I can stop or withdraw from the handover at any time.</label>
                  <label><input type="checkbox" checked={ownerSafetyChecks.publicMeeting} onChange={(e) => setOwnerSafetyChecks((current) => ({ ...current, publicMeeting: e.target.checked }))} /> I will arrange to meet in a safe, public place and will not share my home address or sensitive personal information.</label>
                  <button className="button button-dark" disabled={!ownerSafetyChecks.evidenceReviewed || !ownerSafetyChecks.trustConfirmed || !ownerSafetyChecks.publicMeeting} onClick={approveOwnerConsent}>I understand — approve proceeding</button>
                </div>;
                if (!activeConversation.owner_approved) return <div className="owner-consent-pending" role="status"><strong>Waiting for the owner's decision</strong><p>The item owner must review the safety questions and approve before a handover can be proposed.</p></div>;
                return <div className="handover-card"><strong>Plan a safe handover</strong><form onSubmit={proposeHandover}><input required minLength={5} value={handoverLocation} onChange={(e) => setHandoverLocation(e.target.value)} placeholder="Public handover location" /><input required type="datetime-local" value={handoverAt} onChange={(e) => setHandoverAt(e.target.value)} /><button className="button button-outline">Propose handover</button></form>{activeConversation.status === "handover_proposed" && <button className="text-action" onClick={confirmHandover}>Confirm item returned →</button>}</div>;
              })()}
            </> : <div className="empty-state"><h3>Choose a conversation</h3><p>Your private messages will appear here.</p></div>}</div></div>}
        </section>}

        {tab === "reunions" && <section className="workspace">
          <div className="workspace-heading"><span className="eyebrow">Your choice, always</span><h1>Reunions & stories</h1><p>Sharing a public story is optional and separate from returning an item. Your identity and private details are never included.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} /> : myReunions.length ? <div className="simple-list">{myReunions.map((reunion) => {
            const consent = storyConsents[reunion.id];
            const myConsent = consent && (user.id === reunion.finder_id ? consent.finder_consented : consent.claimant_consented);
            return <article key={reunion.id}><div className="claim-card-content"><strong>{reunion.item_name}</strong><p>Returned on {new Date(reunion.completed_at).toLocaleDateString()}</p><small>Finder consent: {consent?.finder_consented ? "Yes" : "Not yet"} · Recipient consent: {consent?.claimant_consented ? "Yes" : "Not yet"} · Review: {consent?.status || "Loading"}</small><p>Only an anonymous, moderator-written summary can ever be shown publicly.</p></div><div className="claim-decision-actions">{consent && <button className={myConsent ? "button button-outline" : "button button-dark"} onClick={() => updateStoryConsent(reunion.id, !myConsent)}>{myConsent ? "Withdraw my consent" : "I agree to share anonymously"}</button>}</div></article>;
          })}</div> : <div className="empty-state"><h3>No completed reunions yet</h3><p>After a successful handover, you can decide whether to share an anonymous success story.</p></div>}
        </section>}

        {tab === "notifications" && <section className="workspace"><div className="workspace-heading"><span className="eyebrow">Stay in the loop</span><h1>Notifications</h1><p>Updates about claims, messages and successful reunions.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} /> : <><button className="button button-outline" onClick={markAllRead}>Mark all as read</button><div className="simple-list">{notifications.map((row) => <article key={row.id}><div><strong>{row.title}</strong><p>{row.body}</p><small>{new Date(row.created_at).toLocaleString()}</small></div><span className={row.is_read ? "status-pill" : "status-pill unread"}>{row.is_read ? "Read" : "New"}</span></article>)}</div></>}
        </section>}

        {tab === "profile" && <section className="workspace"><div className="workspace-heading"><span className="eyebrow">Your account</span><h1>Profile settings</h1><p>Keep your account details and notification preferences up to date.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} /> : <form className="form-card compact-form" onSubmit={saveProfile}><label>Email<input value={user.email} disabled /></label>{!user.email_verified && <div className="verification-note"><p>Your email address is not verified yet. Verify it to keep your account protected.</p><button type="button" className="button button-outline" onClick={resendVerification}>Resend verification email</button></div>}<label>Display name<input value={profileName} onChange={(e) => setProfileName(e.target.value)} required minLength={2} /></label><label className="checkbox-line"><input type="checkbox" checked={notificationsEnabled} onChange={(e) => setNotificationsEnabled(e.target.checked)} /> Receive in-app notifications</label><button className="button button-dark">Save settings</button></form>}
        </section>}

        {tab === "admin" && <section className="workspace"><div className="workspace-heading"><span className="eyebrow">Trust and safety</span><h1>Admin overview</h1><p>Moderation tools are available only to administrator accounts.</p></div>
          {!user ? <AuthPrompt onSignIn={() => setAuthMode("login")} /> : adminOverview ? <div className="admin-grid">{Object.entries(adminOverview).map(([key, value]) => <div className="stat-card" key={key}><strong>{value}</strong><span>{key.replaceAll("_", " ")}</span></div>)}</div> : <div className="empty-state"><p>Admin access is required to view moderation data.</p></div>}

          {user && adminOverview && <section className="admin-story-review"><div className="section-heading"><div><span className="eyebrow">Mutual consent required</span><h2>Success stories awaiting review</h2><p>Only review a story after both participants have opted in.</p></div></div>
            {adminStories.length ? adminStories.map((story) => <article className="admin-story-card" key={story.id}>
              <div><strong>Reunion #{story.reunion_id}</strong><p>Item for moderator context: {story.item_name_for_moderation}</p><small>Finder consent: {story.finder_consented ? "Yes" : "No"} · Recipient consent: {story.claimant_consented ? "Yes" : "No"}</small></div>
              <label>Public title<input value={storyDrafts[story.id]?.title || ""} onChange={(e) => setStoryDrafts((rows) => ({ ...rows, [story.id]: { title: e.target.value, summary: rows[story.id]?.summary || "", privacyReviewed: rows[story.id]?.privacyReviewed || false } }))} minLength={8} maxLength={120} placeholder="Use an anonymous, non-identifying title" /></label>
              <label>Public summary<textarea value={storyDrafts[story.id]?.summary || ""} onChange={(e) => setStoryDrafts((rows) => ({ ...rows, [story.id]: { title: rows[story.id]?.title || "", summary: e.target.value, privacyReviewed: rows[story.id]?.privacyReviewed || false } }))} minLength={30} maxLength={700} rows={3} placeholder="Remove names, exact places, contact details and private evidence." /></label>
              <label className="story-privacy-attestation"><input type="checkbox" checked={storyDrafts[story.id]?.privacyReviewed || false} onChange={(e) => setStoryDrafts((rows) => ({ ...rows, [story.id]: { title: rows[story.id]?.title || "", summary: rows[story.id]?.summary || "", privacyReviewed: e.target.checked } }))} /> I have checked this story and confirm it contains no participant names, contact details, addresses, identity documents, or private ownership evidence.</label>
              <div className="claim-decision-actions"><button className="button button-dark" disabled={!story.finder_consented || !story.claimant_consented || !storyDrafts[story.id]?.privacyReviewed || (storyDrafts[story.id]?.title || "").length < 8 || (storyDrafts[story.id]?.summary || "").length < 30} onClick={() => decideSuccessStory(story.id, "approved")}>Approve & publish</button><button className="button button-outline" onClick={() => decideSuccessStory(story.id, "rejected")}>Reject</button></div>
            </article>) : <div className="empty-state"><p>No success stories are awaiting review.</p></div>}
          </section>}
        </section>}
      </main>

      <footer><span className="brand"><span className="brand-mark">f</span>find<span className="brand-x">-x</span></span><div className="footer-flag" aria-label="Nigerian flag"><span></span><span></span><span></span></div><p>Made for the moments when things find their way home.</p><small>Find-X · Built for communities across Nigeria.</small></footer>

      {selectedItem && <div className="modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && setSelectedItem(null)}><section className="modal-card listing-detail" role="dialog" aria-modal="true" aria-labelledby="listing-title"><button className="modal-close" onClick={() => setSelectedItem(null)} aria-label="Close">×</button><span className="eyebrow">{selectedItem.item_type === "lost" ? "Lost item" : "Found item"} · {selectedItem.category}</span><h2 id="listing-title">{selectedItem.name}</h2><p>{selectedItem.description}</p><dl><div><dt>Location</dt><dd>{selectedItem.location}</dd></div><div><dt>Date reported</dt><dd>{new Date(selectedItem.date_reported).toLocaleDateString()}</dd></div><div><dt>Listing type</dt><dd>{selectedItem.item_type === "lost" ? "Lost" : "Found"}</dd></div></dl>{selectedItem.item_type === "found" && <button className="button button-dark button-large" onClick={() => { const item = selectedItem; setSelectedItem(null); if (user) setClaimTarget(item); else setAuthMode("login"); }}>This might be mine</button>}</section></div>}

      {claimTarget && <div className="modal-backdrop"><section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="claim-title"><button className="modal-close" onClick={() => setClaimTarget(null)} aria-label="Close">×</button><span className="eyebrow">Private ownership check</span><h2 id="claim-title">Is this your {claimTarget.name.toLowerCase()}?</h2><p>Tell the finder something that is not visible in the public listing. Never rely on public details alone.</p><form onSubmit={submitClaim}><label>Evidence type<select value={evidenceType} onChange={(e) => setEvidenceType(e.target.value)}><option value="distinctive_features">Distinctive marks or features</option><option value="receipt">Receipt or proof of purchase</option><option value="serial_number">Serial number or IMEI</option><option value="pre_loss_photo">Pre-loss photograph</option><option value="other">Other private knowledge</option></select></label><label>Private evidence<textarea required minLength={20} maxLength={4000} rows={4} value={evidenceDetails} onChange={(e) => setEvidenceDetails(e.target.value)} placeholder="Describe a unique detail only the rightful owner would know..." /></label><label className="evidence-upload">Attach private proof (optional)<input type="file" accept=".pdf,image/jpeg,image/png,image/webp" multiple onChange={(e) => setClaimFiles(selectClaimEvidenceFiles(Array.from(e.target.files || [])))} /><small>PDF, JPEG, PNG or WebP · up to 10 MB each · maximum five files</small></label>{claimFiles.length > 0 && <p className="selected-evidence">{claimFiles.map((file) => file.name).join(" · ")}</p>}<button className="button button-dark button-large">Send private claim</button></form></section></div>}
    </div>
  );
}

function AuthPrompt({ onSignIn, onRegister }: { onSignIn: () => void; onRegister?: () => void }) {
  return <div className="empty-state auth-prompt"><h3>A quick account keeps your report safe</h3><p>You can browse and search Find-X without registering. To publish a lost or found report, create a free account so people can contact you securely and ownership claims stay protected.</p><div className="hero-actions"><button className="button button-dark" onClick={onRegister || onSignIn}>Create free account</button><button className="button button-outline" onClick={onSignIn}>I already have an account</button></div><small>No account is needed to browse public listings.</small></div>;
}

export default App;

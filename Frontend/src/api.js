const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export async function submitBugReport({
  title,
  description,
  stack_trace = "",
  environment = "Unknown",
  component = "General",
  files = [],
}) {
  const form = new FormData();
  form.append("title", title);
  form.append("description", description);
  form.append("stack_trace", stack_trace);
  form.append("environment", environment);
  form.append("component", component);

  for (const file of files) {
    if (file && file.name) {
      form.append("files", file);
    }
  }

  const res = await fetch(`${API_BASE}/api/bugs/submit`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await res.text());
  }
  return res.json();
}

export async function fetchBugs() {
  const res = await fetch(`${API_BASE}/api/bugs/`);
  if (!res.ok) {
    throw new Error(await res.text());
  }
  return res.json();
}

export async function searchSimilarBugs(q, topK = 5) {
  const url = new URL(`${API_BASE}/api/bugs/similar`);
  url.searchParams.set("q", q);
  url.searchParams.set("top_k", String(topK));
  const res = await fetch(url);
  if (res.status === 503) {
    return { unavailable: true, results: [] };
  }
  if (!res.ok) {
    throw new Error(await res.text());
  }
  return { unavailable: false, results: await res.json() };
}

export async function diagnoseBug(bugId) {
  const res = await fetch(`http://127.0.0.1:8000/api/bugs/${bugId}/diagnose`, {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Diagnosis failed (${res.status})`);
  }
  return res.json();
}
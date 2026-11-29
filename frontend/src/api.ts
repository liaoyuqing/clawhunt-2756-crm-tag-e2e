import type { Company, CompanyPage, Tag, TagGroup, TimelineEvent } from "./types";

// Same-origin by default; tests and deployments can override with a relative prefix.
const BASE = import.meta.env.VITE_API_BASE ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(res.status + " " + text.slice(0, 300));
  }
  return (await res.json()) as T;
}

export const api = {
  tagGroups(includeInactive = false): Promise<{ groups: TagGroup[] }> {
    return request("/api/crm/tag-groups?inactive=" + String(includeInactive));
  },
  tags(includeInactive = false): Promise<{ tags: Tag[] }> {
    return request("/api/crm/tags?include_inactive=" + String(includeInactive));
  },
  companies(params: { tags: string[]; q: string; page?: number; pageSize?: number }): Promise<CompanyPage> {
    const search = new URLSearchParams();
    if (params.tags.length) search.set("tags", params.tags.join(","));
    if (params.q) search.set("q", params.q);
    search.set("page", String(params.page ?? 1));
    search.set("page_size", String(params.pageSize ?? 50));
    return request("/api/crm/companies?" + search.toString());
  },
  company(id: string): Promise<Company> {
    return request("/api/crm/companies/" + id);
  },
  bulkTag(companyIds: string[], tagIds: string[], actor?: string) {
    return request<{ changed: number; skipped: number; tag_names: string[] }>(
      "/api/crm/companies/tags/bulk",
      { method: "POST", body: JSON.stringify({ company_ids: companyIds, tag_ids: tagIds, actor }) },
    );
  },
  removeTag(companyId: string, tagId: string, actor?: string) {
    const suffix = actor ? "?actor=" + encodeURIComponent(actor) : "";
    return request<{ removed: boolean }>(
      "/api/crm/companies/" + companyId + "/tags/" + tagId + suffix,
      { method: "DELETE" },
    );
  },
  timeline(companyId: string): Promise<{ events: TimelineEvent[] }> {
    return request("/api/crm/companies/" + companyId + "/timeline");
  },
  deactivateTag(tagId: string) {
    return request<{ id: string; active: boolean; still_assigned: boolean }>(
      "/api/crm/tags/" + tagId + "/deactivate",
      { method: "POST", body: JSON.stringify({}) },
    );
  },
};

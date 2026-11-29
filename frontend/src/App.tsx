import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Checkbox,
  Dialog,
  Drawer,
  Input,
  MessagePlugin,
  Select,
  Tag as TTag,
} from "tdesign-react";
import { api } from "./api";
import type { Company, CompanyPage, Tag, TagGroup, TimelineEvent } from "./types";

const GROUP_ORDER = ["industry_direction", "need_type", "resource_capability"] as const;
type GroupKey = (typeof GROUP_ORDER)[number];

const GROUP_LABEL: Record<string, string> = {
  industry_direction: "产业方向",
  need_type: "需求类型",
  resource_capability: "资源能力",
};

const emptyPage: CompanyPage = { items: [], total: 0, page: 1, page_size: 50, applied_tags: [] };

export default function App() {
  const [groups, setGroups] = useState<TagGroup[]>([]);
  const [allTags, setAllTags] = useState<Tag[]>([]);
  const [page, setPage] = useState<CompanyPage>(emptyPage);
  const [filters, setFilters] = useState<Record<GroupKey, string>>({
    industry_direction: "",
    need_type: "",
    resource_capability: "",
  });
  const [keyword, setKeyword] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkTagId, setBulkTagId] = useState("");
  const [timelineFor, setTimelineFor] = useState<Company | null>(null);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [busy, setBusy] = useState(false);

  const activeTags = useMemo(() => allTags.filter((t) => t.active), [allTags]);
  const selectedTags = useMemo(
    () => GROUP_ORDER.map((k) => filters[k]).filter(Boolean),
    [filters],
  );

  const loadTags = useCallback(async () => {
    const [{ groups: g }, { tags }] = await Promise.all([api.tagGroups(true), api.tags(true)]);
    setGroups(g);
    setAllTags(tags);
  }, []);

  const loadCompanies = useCallback(async () => {
    const result = await api.companies({ tags: selectedTags, q: keyword });
    setPage(result);
    setSelected((prev) => prev.filter((id) => result.items.some((c) => c.id === id)));
  }, [selectedTags, keyword]);

  useEffect(() => {
    loadTags().catch((e) => MessagePlugin.error("标签字典加载失败：" + String(e)));
  }, [loadTags]);

  useEffect(() => {
    loadCompanies().catch((e) => MessagePlugin.error("企业列表加载失败：" + String(e)));
  }, [loadCompanies]);

  const groupSelect = (key: GroupKey) => {
    const group = groups.find((g) => g.group_key === key);
    // Only active tags are offered here: a deactivated tag cannot be assigned again.
    const options = (group?.tags ?? [])
      .filter((t) => t.active)
      .map((t) => ({ label: t.name, value: t.id }));
    return (
      <div className="select-wrap" data-testid={"filter-" + key}>
      <Select
        key={key}
        placeholder={GROUP_LABEL[key]}
        options={options}
        value={filters[key]}
        clearable
        onChange={(value) => {
          setFilters((prev) => ({ ...prev, [key]: (value as string) ?? "" }));
        }}
      />
      </div>
    );
  };

  const toggleRow = (id: string, checked: boolean) => {
    setSelected((prev) => (checked ? [...prev, id] : prev.filter((x) => x !== id)));
  };

  const openTimeline = async (company: Company) => {
    setTimelineFor(company);
    const { events: list } = await api.timeline(company.id);
    setEvents(list);
  };

  const submitBulk = async () => {
    if (!bulkTagId || selected.length === 0) return;
    setBusy(true);
    try {
      const res = await api.bulkTag(selected, [bulkTagId]);
      MessagePlugin.success("已为 " + res.changed + " 组企业打标：" + res.tag_names.join("、"));
      setBulkOpen(false);
      setBulkTagId("");
      await Promise.all([loadCompanies(), loadTags()]);
    } catch (e) {
      MessagePlugin.error("打标失败：" + String(e));
    } finally {
      setBusy(false);
    }
  };

  const removeTag = async (company: Company, tag: Tag) => {
    setBusy(true);
    try {
      await api.removeTag(company.id, tag.id, "会员经理");
      MessagePlugin.success("已移除「" + company.name + "」的标签：" + tag.name);
      await loadCompanies();
    } catch (e) {
      MessagePlugin.error("移除失败：" + String(e));
    } finally {
      setBusy(false);
    }
  };

  const deactivate = async (tag: Tag) => {
    setBusy(true);
    try {
      const res = await api.deactivateTag(tag.id);
      MessagePlugin.success("标签已停用：" + tag.name + (res.still_assigned ? "（历史记录仍可查）" : ""));
      await Promise.all([loadTags(), loadCompanies()]);
    } catch (e) {
      MessagePlugin.error("停用失败：" + String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="app">
      <header className="app-header">
        <div>
          <h1>会员企业</h1>
          <p className="sub">按标签组合筛选、批量打标，并保留可追溯的时间线</p>
        </div>
        <div className="total-box">
          <span className="total-label">筛选结果</span>
          <strong data-testid="result-total">{page.total}</strong>
          <span className="total-unit">家</span>
        </div>
      </header>

      <section className="filters" data-testid="filter-bar">
        {GROUP_ORDER.map((k) => (
          <div className="filter-item" key={k}>
            <label>{GROUP_LABEL[k]}</label>
            {groupSelect(k)}
          </div>
        ))}
        <div className="filter-item grow">
          <label>关键词</label>
          <Input
            placeholder="企业名称或编号"
            value={keyword}
            onChange={(v) => setKeyword(v as string)}
            clearable
          />
          <span className="sr-only" data-testid="filter-keyword" />
        </div>
        <Button
          data-testid="reset-filters"
          variant="outline"
          onClick={() => {
            setFilters({ industry_direction: "", need_type: "", resource_capability: "" });
            setKeyword("");
          }}
        >
          重置
        </Button>
      </section>

      <section className="toolbar">
        <span data-testid="selection-count">已选 {selected.length} 家</span>
        <Button
          data-testid="open-bulk-dialog"
          theme="primary"
          disabled={selected.length === 0}
          onClick={() => setBulkOpen(true)}
        >
          批量打标
        </Button>
        <span className="hint" data-testid="applied-tags">
          已启用筛选：{selectedTags.length === 0 ? "无" : selectedTags.length + " 个标签"}
        </span>
      </section>

      <table className="crm-table" data-testid="company-table">
        <thead>
          <tr>
            <th className="col-check" />
            <th>编号</th>
            <th>企业</th>
            <th>城市</th>
            <th>行业</th>
            <th>人数</th>
            <th>标签</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          {page.items.map((c) => (
            <tr key={c.id} data-testid={"company-row-" + c.code}>
              <td className="col-check">
                <Checkbox
                  data-testid={"select-" + c.code}
                  checked={selected.includes(c.id)}
                  onChange={(checked) => toggleRow(c.id, Boolean(checked))}
                />
              </td>
              <td className="mono">{c.code}</td>
              <td className="name-cell">{c.name}</td>
              <td>{c.city}</td>
              <td>{c.industry}</td>
              <td>{c.headcount}</td>
              <td>
                <div className="tag-cell">
                  {c.tags.length === 0 && <span className="muted">未打标</span>}
                  {c.tags.map((t, idx) => (
                    <TTag
                      key={t.id + "-" + idx}
                      data-testid={"tag-chip-" + t.name}
                      variant="light"
                      closable
                      onClose={() => removeTag(c, t)}
                      title={GROUP_LABEL[t.group_key]}
                    >
                      {t.name}
                    </TTag>
                  ))}
                </div>
              </td>
              <td>
                <Button
                  data-testid={"timeline-" + c.code}
                  variant="text"
                  size="small"
                  onClick={() => openTimeline(c)}
                >
                  时间线
                </Button>
              </td>
            </tr>
          ))}
          {page.items.length === 0 && (
            <tr>
              <td colSpan={8} className="empty" data-testid="empty-state">
                没有符合当前筛选条件的企业
              </td>
            </tr>
          )}
        </tbody>
      </table>

      <section className="dictionary" data-testid="tag-dictionary">
        <h2>标签字典 v1</h2>
        {/* The dictionary lists every tag, including deactivated ones, so history stays auditable. */}
        <div className="dict-groups">
          {groups.map((g) => (
            <div className="dict-group" key={g.group_key}>
              <h3>{g.label}</h3>
              <ul>
                {g.tags.map((t) => (
                  <li key={t.id} data-testid={"dict-tag-" + t.name}>
                    <span className={t.active ? "tag-name" : "tag-name off"}>{t.name}</span>
                    <span
                      className={t.active ? "status on" : "status off"}
                      data-testid={"tag-status-" + t.name}
                    >
                      {t.active ? "启用中" : "已停用"}
                    </span>
                    {/* Historical assignments stay countable after deactivation: the tag is retired, not deleted. */}
                    <span className="usage" data-testid={"tag-usage-" + t.name}>
                      已打 {t.usage_count ?? 0} 家
                    </span>
                    <Button
                      data-testid={"deactivate-" + t.name}
                      size="small"
                      variant="text"
                      disabled={!t.active || busy}
                      onClick={() => deactivate(t)}
                    >
                      停用
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <Dialog
        visible={bulkOpen}
        header="批量打标"
        onClose={() => setBulkOpen(false)}
        footer={
          <div className="dialog-footer">
            <Button onClick={() => setBulkOpen(false)}>取消</Button>
            <Button
              data-testid="confirm-bulk"
              theme="primary"
              loading={busy}
              disabled={!bulkTagId}
              onClick={submitBulk}
            >
              确认打标
            </Button>
          </div>
        }
      >
        <p className="dialog-text">
          将对已选的 {selected.length} 家企业写入同一标签。停用的标签不会出现在下面的选项中。
        </p>
        <div className="select-wrap" data-testid="bulk-tag-select">
          <Select
            placeholder="选择标签"
            options={activeTags.map((t) => ({
              label: GROUP_LABEL[t.group_key] + " / " + t.name,
              value: t.id,
            }))}
            value={bulkTagId}
            onChange={(v) => setBulkTagId((v as string) ?? "")}
          />
        </div>
      </Dialog>

      <Drawer
        visible={timelineFor !== null}
        header={(timelineFor?.name ?? "") + " · 时间线"}
        size="480px"
        onClose={() => setTimelineFor(null)}
        footer={null}
      >
        <ul className="timeline" data-testid="timeline-list">
          {events.length === 0 && <li className="muted">暂无事件</li>}
          {events.map((e) => (
            <li key={e.id} className="timeline-item" data-testid="timeline-event">
              <div className="timeline-head">
                <span className="badge">{e.event_type === "tag_change" ? "标签变更" : e.event_type}</span>
                <span className="actor" data-testid="timeline-actor">
                  操作人：{e.actor}
                </span>
                <time>{new Date(e.occurred_at).toLocaleString("zh-CN")}</time>
              </div>
              <div className="timeline-body">
                <div>
                  变更前：<code data-testid="timeline-before">{e.before_text ?? ((e.before_value ?? []).join("、") || "空")}</code>
                </div>
                <div>
                  变更后：<code data-testid="timeline-after">{e.after_text ?? ((e.after_value ?? []).join("、") || "空")}</code>
                </div>
              </div>
            </li>
          ))}
        </ul>
      </Drawer>
    </div>
  );
}

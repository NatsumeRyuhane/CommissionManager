import { useEffect, useId, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { Copy, Eye, EyeOff, Plus, X } from "lucide-react";

import { api } from "../api/client";
import { DEFAULT_FILTER_ORDER } from "../api/types";
import type {
  ApiKey,
  FilterGroup,
  SiteSettings,
  StorageSettings,
  Visibility,
  VisibilityFieldKey,
  VisibilitySettings,
  VisibilitySettingsUpdate,
} from "../api/types";
import { ArtistsPanel } from "../components/ArtistsPanel";
import { Chip } from "../components/Chip";
import { ExportsPanel } from "../components/ExportsPanel";
import { TaxonomyManagementPanel } from "../components/TaxonomyManagementPanel";
import { StageReorder } from "../components/StageReorder";
import { ToggleSwitch } from "../components/ToggleSwitch";
import { Crumb, TopBar } from "../components/TopBar";
import { useAuth } from "../hooks/useAuth";

type Tab =
  | "site"
  | "categories"
  | "tags"
  | "characters"
  | "artists"
  | "sources"
  | "api"
  | "visibility"
  | "storage"
  | "exports";

const FIELD_ROWS: { key: VisibilityFieldKey; label: string; note?: string }[] = [
  { key: "title", label: "Title" },
  { key: "description", label: "Description" },
  { key: "labels", label: "Categories & tags" },
  { key: "rating", label: "Rating" },
  { key: "characters", label: "Characters" },
  { key: "artists", label: "Artists" },
  { key: "source", label: "Source", note: "usually private" },
  { key: "confirmed_at", label: "Confirmed at", note: "usually private" },
  { key: "price", label: "Price", note: "usually private" },
];

/**
 * Render the admin settings page with tabbed controls for site, API keys, visibility, storage, taxonomy, artists, and exports.
 *
 * Displays an admin-only UI that loads settings (site, API keys, visibility, storage) from the server, provides per-tab panels for editing and saving, and shows a brief message when the current user is not an admin.
 *
 * @returns The settings page UI as a React element.
 */
export function SettingsPage() {
  const { me, loading: authLoading } = useAuth();
  const { hash } = useLocation();
  const artistTarget = /^#artist-\d+$/.test(hash) ? hash.slice(1) : null;
  const [tab, setTab] = useState<Tab>(artistTarget ? "artists" : "site");
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [site, setSite] = useState<SiteSettings | null>(null);
  const [savedVisibility, setSavedVisibility] = useState<VisibilitySettings | null>(null);
  const [visibilityDraft, setVisibilityDraft] = useState<VisibilitySettings | null>(null);
  const visibility = visibilityDraft ?? savedVisibility;
  const [visibilityError, setVisibilityError] = useState<string | null>(null);
  const [showSaved, setShowSaved] = useState(false);
  const [stageDraft, setStageDraft] = useState<StageRow[] | null>(null);
  const [storage, setStorage] = useState<StorageSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdKey, setCreatedKey] = useState<string | null>(null);

  const isAdmin = me?.kind === "admin";

  async function reload() {
    if (!isAdmin) return;
    setLoading(true);
    setError(null);
    try {
      const [nextKeys, nextSite, nextVisibility, nextStorage] = await Promise.all([
        api.listApiKeys(),
        api.getSiteSettings(),
        api.getVisibilitySettings(),
        api.getStorageSettings(),
      ]);
      setKeys(nextKeys);
      setSite(nextSite);
      setSavedVisibility(nextVisibility);
      setVisibilityDraft(null);
      setVisibilityError(null);
      setShowSaved(false);
      setStageDraft(null);
      setStorage(nextStorage);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!authLoading) void reload();
    // reload is intentionally not a dependency; it closes over the current auth state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authLoading, isAdmin]);

  useEffect(() => {
    if (!showSaved) return;
    const timer = window.setTimeout(() => setShowSaved(false), 3000);
    return () => window.clearTimeout(timer);
  }, [showSaved]);

  const visibilityPatch = useMemo(
    () => savedVisibility && visibility
      ? visibilityChanges(savedVisibility, visibility, stageDraft)
      : {},
    [savedVisibility, visibility, stageDraft],
  );

  function clearVisibilityFeedback() {
    setVisibilityError(null);
    setShowSaved(false);
  }

  if (!authLoading && !isAdmin) {
    return (
      <div className="app">
        <TopBar />
        <div style={{ padding: 48, textAlign: "center" }} className="muted">
          Settings require admin sign-in.
        </div>
      </div>
    );
  }

  return (
    <div className="app">
      <TopBar siteTitle={site?.site_title ?? "Commissions"} crumbs={<Crumb>Settings</Crumb>} />
      <div className="settings-shell">
        <aside className="settings-sidebar">
          <div className="settings-section-label">General</div>
          <button className={`settings-tab ${tab === "site" ? "active" : ""}`} onClick={() => setTab("site")}>
            Site
          </button>
          <button
            className={`settings-tab ${tab === "visibility" ? "active" : ""}`}
            onClick={() => setTab("visibility")}
          >
            Visibility
          </button>

          <div className="settings-section-label">Taxonomy</div>
          <button
            className={`settings-tab ${tab === "categories" ? "active" : ""}`}
            onClick={() => setTab("categories")}
          >
            Categories
          </button>
          <button
            className={`settings-tab ${tab === "tags" ? "active" : ""}`}
            onClick={() => setTab("tags")}
          >
            Tags
          </button>
          <button
            className={`settings-tab ${tab === "characters" ? "active" : ""}`}
            onClick={() => setTab("characters")}
          >
            Characters
          </button>
          <button
            className={`settings-tab ${tab === "artists" ? "active" : ""}`}
            onClick={() => setTab("artists")}
          >
            Artists
          </button>
          <button
            className={`settings-tab ${tab === "sources" ? "active" : ""}`}
            onClick={() => setTab("sources")}
          >
            Sources
          </button>

          <div className="settings-section-label">System</div>
          <button className={`settings-tab ${tab === "api" ? "active" : ""}`} onClick={() => setTab("api")}>
            API keys
          </button>
          <button
            className={`settings-tab ${tab === "storage" ? "active" : ""}`}
            onClick={() => setTab("storage")}
          >
            Storage
          </button>
          <button
            className={`settings-tab ${tab === "exports" ? "active" : ""}`}
            onClick={() => setTab("exports")}
          >
            Exports
          </button>
        </aside>

        <main className="settings-content">
          {loading && <div className="mono-sm muted">Loading settings…</div>}
          {error && <div className="error-text">{error}</div>}
          {!loading && !error && tab === "site" && site && (
            <SitePanel
              site={site}
              busy={saving}
              onChange={setSite}
              onSave={async () => {
                setSaving(true);
                setError(null);
                try {
                  setSite(await api.updateSiteSettings({
                    site_title: site.site_title,
                    filter_order: site.filter_order,
                  }));
                } catch (e) {
                  setError(String(e));
                } finally {
                  setSaving(false);
                }
              }}
            />
          )}
          {!loading && !error && tab === "api" && (
            <ApiKeysPanel
              keys={keys}
              createdKey={createdKey}
              busy={saving}
              onCreated={(fullKey, nextKeys) => {
                setCreatedKey(fullKey);
                setKeys(nextKeys);
              }}
              onCopyCreated={() => {
                if (createdKey) void navigator.clipboard?.writeText(createdKey);
              }}
              onRevoke={async (key) => {
                if (!confirm(`Revoke API key “${key.name}”? This cannot be undone.`)) return;
                setSaving(true);
                setError(null);
                try {
                  const revoked = await api.revokeApiKey(key.id);
                  setKeys((rows) => rows.map((row) => (row.id === revoked.id ? revoked : row)));
                } catch (e) {
                  setError(String(e));
                } finally {
                  setSaving(false);
                }
              }}
            />
          )}
          {!loading && !error && tab === "visibility" && visibility && savedVisibility && (
            <VisibilityPanel
              value={visibility}
              busy={saving}
              dirty={Object.keys(visibilityPatch).length > 0}
              saved={showSaved}
              saveError={visibilityError}
              onChange={(next) => {
                clearVisibilityFeedback();
                setVisibilityDraft(next);
              }}
              stageDraft={stageDraft}
              setStageDraft={(next) => {
                clearVisibilityFeedback();
                setStageDraft(next);
              }}
              onDiscard={() => {
                clearVisibilityFeedback();
                setStageDraft(null);
                setVisibilityDraft(null);
              }}
              onSave={async () => {
                setSaving(true);
                clearVisibilityFeedback();
                try {
                  setSavedVisibility(await api.updateVisibilitySettings(visibilityPatch));
                  setVisibilityDraft(null);
                  setStageDraft(null);
                  setShowSaved(true);
                } catch (e) {
                  setVisibilityError(String(e));
                } finally {
                  setSaving(false);
                }
              }}
            />
          )}
          {!loading && !error && tab === "storage" && storage && site && (
            <StoragePanel
              storage={storage}
              site={site}
              busy={saving}
              onToggleDirectUpload={async (next) => {
                setSaving(true);
                setError(null);
                try {
                  const updated = await api.updateSiteSettings({
                    allow_direct_upload: next,
                  });
                  setSite(updated);
                } catch (e) {
                  setError(String(e));
                } finally {
                  setSaving(false);
                }
              }}
            />
          )}
          {tab === "categories" && (
            <TaxonomyManagementPanel
              kind="category"
              title="Categories"
              description="Top-level buckets for commissions. Categories use the green chip and cannot be reused as tags."
            />
          )}
          {tab === "tags" && (
            <TaxonomyManagementPanel
              kind="tag"
              title="Tags"
              description="Free-form tags applied to commissions. Aliases resolve to the canonical tag when typed in the picker."
            />
          )}
          {tab === "characters" && (
            <TaxonomyManagementPanel
              kind="character"
              title="Characters"
              description="Named characters that appear in commissions. Aliases let alternative names (i18n, nicknames) resolve to the same row."
            />
          )}
          {tab === "artists" && <ArtistsPanel target={artistTarget} />}
          {tab === "sources" && (
            <TaxonomyManagementPanel
              kind="source"
              title="Sources"
              description="Where you arranged a commission, such as Bluesky, QQ or 米画师. Add aliases to find the same source by other names."
            />
          )}
          {tab === "exports" && <ExportsPanel />}
        </main>
      </div>
    </div>
  );
}

const STAGE_ROW_DRAG_TYPE = "application/x-cmgr-stage-row";

interface StageRow {
  /** Client-side identity so list keys survive reorders and removals. */
  id: string;
  stage_name: string;
  /** Name the current visibility and note were chosen for, before any rename. */
  ruleName: string;
  visibility: Visibility;
  note: string | null;
}

const newRowId = () =>
  typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2);

function templateRows(value: VisibilitySettings): StageRow[] {
  const byName = new Map(value.stage_defaults.map((row) => [row.stage_name.toLowerCase(), row]));
  return value.default_stage_names.map((name) => {
    const match = byName.get(name.toLowerCase());
    return {
      id: newRowId(),
      stage_name: name,
      ruleName: name,
      visibility: match?.visibility ?? value.default_stage_visibility,
      note: match?.note ?? null,
    };
  });
}

// Resolve a rename for display and saving without copying a partial match into
// the draft while the user is still typing (e.g. "Review" in "Review 2").
function stageRule(value: VisibilitySettings, row: StageRow) {
  const name = row.stage_name.trim().toLowerCase();
  if (name === row.ruleName.toLowerCase()) return row;
  return value.stage_defaults.find((rule) => rule.stage_name.toLowerCase() === name) ?? row;
}

function visibilityChanges(
  saved: VisibilitySettings,
  value: VisibilitySettings,
  rows: StageRow[] | null,
): VisibilitySettingsUpdate {
  const patch: VisibilitySettingsUpdate = {};
  if (value.default_commission_visibility !== saved.default_commission_visibility) {
    patch.default_commission_visibility = value.default_commission_visibility;
  }
  if (value.default_stage_visibility !== saved.default_stage_visibility) {
    patch.default_stage_visibility = value.default_stage_visibility;
  }
  if (value.allow_public_original_download !== saved.allow_public_original_download) {
    patch.allow_public_original_download = value.allow_public_original_download;
  }
  for (const { key } of FIELD_ROWS) {
    if (value.fields[key] !== saved.fields[key]) {
      patch.fields ??= {};
      patch.fields[key] = value.fields[key];
    }
  }
  if (!rows) return patch;
  const original = templateRows(value);
  if (rows.length === original.length && rows.every((row, i) =>
    row.stage_name === original[i].stage_name &&
    stageRule(value, row).visibility === original[i].visibility
  )) return patch;

  const stages = rows
    .map((row) => {
      const { visibility, note } = stageRule(value, row);
      return { stage_name: row.stage_name.trim(), visibility, note };
    })
    .filter((row) => row.stage_name);
  const names = stages.map((row) => row.stage_name);
  // The API also returns named rules outside the creation template. Preserve
  // those rules without adding their stages to every new commission.
  const template = new Set(names.map((name) => name.toLowerCase()));
  const otherRules = value.stage_defaults.filter(
    (row) => !template.has(row.stage_name.toLowerCase()),
  );
  return {
    ...patch,
    default_stage_names: names,
    stage_defaults: [...stages, ...otherRules].map(({ stage_name, visibility, note }, position) => ({
      stage_name, visibility, note, position,
    })),
  };
}

function SitePanel({
  site,
  busy,
  onChange,
  onSave,
}: {
  site: SiteSettings;
  busy: boolean;
  onChange: (next: SiteSettings) => void;
  onSave: () => void;
}) {
  const [dragged, setDragged] = useState<FilterGroup | null>(null);
  const [target, setTarget] = useState<FilterGroup | null>(null);
  const order = site.filter_order ?? DEFAULT_FILTER_ORDER;

  function move(name: FilterGroup, to: number) {
    if (busy || order[to] === name) return;
    const next = [...order];
    next.splice(order.indexOf(name), 1);
    next.splice(to, 0, name);
    onChange({ ...site, filter_order: next });
  }

  return (
    <section>
      <div className="settings-heading">
        <div>
          <h1>Site</h1>
          <div className="mono-sm muted">
            {site.updated_at ? `Updated ${site.updated_at.slice(0, 10)}` : "Default settings"}
          </div>
        </div>
        <button className="btn primary" disabled={busy || !site.site_title.trim()} onClick={onSave}>
          {busy ? "Saving…" : "Save site"}
        </button>
      </div>

      <div className="settings-panel">
        <div className="settings-panel-title">General</div>
        <label style={{ display: "block", maxWidth: 360 }}>
          <span className="label">Site title</span>
          <input
            className="field"
            value={site.site_title}
            onChange={(e) => onChange({ ...site, site_title: e.target.value })}
            placeholder="Commissions"
            maxLength={120}
          />
        </label>
      </div>

      <div className="settings-panel">
        <div className="settings-panel-title">Gallery filter order</div>
        <p className="settings-help">
          Use the arrows or drag groups to change the order everyone sees in Search &amp; filter.
        </p>
        <div className="settings-list">
          {order.map((key, index) => {
            const name = key.charAt(0).toUpperCase() + key.slice(1);
            return (
              <div
                key={key}
                className={target === key ? "settings-list-row reorder-target" : "settings-list-row"}
                onDragOver={(e) => {
                  if (busy || !dragged) return;
                  e.preventDefault();
                  e.dataTransfer.dropEffect = "move";
                  setTarget(key);
                }}
                onDragLeave={() => setTarget((current) => current === key ? null : current)}
                onDrop={(e) => {
                  e.preventDefault();
                  if (dragged) move(dragged, index);
                  setTarget(null);
                  setDragged(null);
                }}
              >
                <span>{name}</span>
                <StageReorder
                  name={name}
                  index={index}
                  count={order.length}
                  busy={busy}
                  onMove={(to) => move(key, to)}
                  onDragStart={(e) => {
                    e.dataTransfer.setData("application/x-gallery-filter", key);
                    e.dataTransfer.effectAllowed = "move";
                    setDragged(key);
                  }}
                  onDragEnd={() => {
                    setDragged(null);
                    setTarget(null);
                  }}
                />
              </div>
            );
          })}
        </div>
        <button
          type="button"
          className="btn sm ghost"
          style={{ marginTop: 10 }}
          disabled={busy || order.every((key, i) => key === DEFAULT_FILTER_ORDER[i])}
          onClick={() => onChange({ ...site, filter_order: [...DEFAULT_FILTER_ORDER] })}
        >
          Restore default order
        </button>
      </div>
    </section>
  );
}

function ApiKeysPanel({
  keys,
  createdKey,
  busy,
  onCreated,
  onCopyCreated,
  onRevoke,
}: {
  keys: ApiKey[];
  createdKey: string | null;
  busy: boolean;
  onCreated: (fullKey: string, keys: ApiKey[]) => void;
  onCopyCreated: () => void;
  onRevoke: (key: ApiKey) => void;
}) {
  const [name, setName] = useState("");
  const [read, setRead] = useState(true);
  const [write, setWrite] = useState(false);
  const activeKeys = useMemo(() => keys.filter((key) => !key.revoked_at).length, [keys]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    const scopes = [read && "read", write && "write"].filter(Boolean) as string[];
    if (!name.trim() || scopes.length === 0) return;
    const created = await api.createApiKey({ name: name.trim(), scopes });
    onCreated(created.full_key, [created, ...keys]);
    setName("");
    setRead(true);
    setWrite(false);
  }

  return (
    <section>
      <div className="settings-heading">
        <div>
          <h1>API keys</h1>
          <div className="mono-sm muted">{activeKeys} active keys</div>
        </div>
      </div>

      <form className="settings-panel" onSubmit={(e) => void create(e)}>
        <div className="settings-panel-title">Generate key</div>
        <div className="settings-form-grid">
          <label>
            <span className="label">Name</span>
            <input
              className="field"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="n8n automation"
            />
          </label>
          <div>
            <span className="label">Scopes</span>
            <label className="check-row">
              <input type="checkbox" checked={read} onChange={(e) => setRead(e.target.checked)} />
              read
            </label>
            <label className="check-row">
              <input type="checkbox" checked={write} onChange={(e) => setWrite(e.target.checked)} />
              write
            </label>
          </div>
          <div className="settings-form-actions">
            <button className="btn primary" disabled={busy || !name.trim() || (!read && !write)}>
              Generate
            </button>
          </div>
        </div>
      </form>

      {createdKey && (
        <div className="settings-notice">
          <strong>New key</strong>
          <code>{createdKey}</code>
          <button className="btn sm" onClick={onCopyCreated}>
            <Copy />
            Copy
          </button>
        </div>
      )}

      <div className="settings-table-wrap">
        <table className="settings-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Key</th>
              <th>Scopes</th>
              <th>Created</th>
              <th>Last used</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {keys.length === 0 && (
              <tr>
                <td colSpan={6} className="muted">
                  No API keys yet.
                </td>
              </tr>
            )}
            {keys.map((key) => {
              const revoked = Boolean(key.revoked_at);
              return (
                <tr key={key.id} className={revoked ? "is-muted" : ""}>
                  <td>{key.name}</td>
                  <td className="mono-sm">{key.prefix}••••</td>
                  <td>
                    <div className="row gap-4 wrap">
                      {key.scopes.split(/\s+/).map((scope) => (
                        <Chip key={scope} kind="tag">
                          {scope}
                        </Chip>
                      ))}
                      {revoked && <Chip kind="rating">revoked</Chip>}
                    </div>
                  </td>
                  <td className="mono-sm">{key.created_at.slice(0, 10)}</td>
                  <td className="mono-sm">{key.last_used_at ? key.last_used_at.slice(0, 10) : "never"}</td>
                  <td style={{ textAlign: "right" }}>
                    <button
                      className="btn sm danger"
                      disabled={busy || revoked}
                      onClick={() => onRevoke(key)}
                    >
                      Revoke
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function VisibilityPanel({
  value,
  stageDraft,
  setStageDraft: setRows,
  dirty,
  saved,
  saveError,
  onDiscard,
  busy,
  onChange,
  onSave,
}: {
  value: VisibilitySettings;
  stageDraft: StageRow[] | null;
  setStageDraft: (rows: StageRow[]) => void;
  dirty: boolean;
  saved: boolean;
  saveError: string | null;
  onDiscard: () => void;
  busy: boolean;
  onChange: (next: VisibilitySettings) => void;
  onSave: () => void;
}) {
  const initialRows = useMemo(
    () => templateRows(value),
    [value.default_stage_names, value.stage_defaults, value.default_stage_visibility],
  );
  const rows = stageDraft ?? initialRows;
  const [newStage, setNewStage] = useState("");
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [dropIndex, setDropIndex] = useState<number | null>(null);

  const names = rows.map((row) => row.stage_name.trim());
  const stageError = names.includes("")
    ? "Name the empty stage or remove it."
    : new Set(names.map((name) => name.toLowerCase())).size !== names.length
      ? "Stage names must be unique."
      : Array.from(names.join(", ")).length > 500
        ? "Stage names together must fit in 500 characters."
        : null;

  function setRow(index: number, patch: Partial<StageRow>) {
    setRows(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  function addRow() {
    const name = newStage.trim();
    if (!name || busy) return;
    const existing = value.stage_defaults.find(
      (row) => row.stage_name.toLowerCase() === name.toLowerCase(),
    );
    setRows([
      ...rows,
      {
        id: newRowId(),
        stage_name: name,
        ruleName: name,
        visibility: existing?.visibility ?? value.default_stage_visibility,
        note: existing?.note ?? null,
      },
    ]);
    setNewStage("");
  }

  function reorder(from: number, to: number) {
    if (from === to) return;
    const next = [...rows];
    const [moved] = next.splice(from, 1);
    next.splice(to, 0, moved);
    setRows(next);
  }

  function setField(field: VisibilityFieldKey, next: boolean) {
    onChange({ ...value, fields: { ...value.fields, [field]: next } });
  }

  return (
    <section className="visibility-settings">
      <fieldset disabled={busy}>
        <div className="settings-heading">
          <h1>Visibility</h1>
        </div>

        <div className="settings-panel">
          <div className="settings-panel-title">Default visibility</div>
          <p className="settings-help">
            These defaults also apply to existing work without an override. Private commissions stay
            hidden even when a stage is public.
          </p>
          <div className="settings-list">
            <VisibilityChoice
              showLabel
              label="Commissions"
              value={value.default_commission_visibility}
              onChange={(next) => onChange({ ...value, default_commission_visibility: next })}
            />
            <VisibilityChoice
              showLabel
              label="Stages without a named rule"
              value={value.default_stage_visibility}
              onChange={(next) => onChange({ ...value, default_stage_visibility: next })}
            />
          </div>
        </div>

        <div className="settings-panel">
          <div className="settings-panel-title">Default lifecycle stages</div>
          <p className="settings-help">
            New commissions start with these stages in this order. Visibility applies to all stages
            with the same name unless overridden.
          </p>
          <div className="row gap-8" style={{ marginBottom: 12 }}>
            <input
              className="field"
              style={{ maxWidth: 280, minWidth: 0 }}
              aria-label="New stage name"
              placeholder="New stage name"
              value={newStage}
              onChange={(e) => setNewStage(e.target.value.replace(/,/g, ""))}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addRow();
                }
              }}
            />
            <button
              type="button"
              className="btn sm"
              onClick={addRow}
              disabled={busy || !newStage.trim()}
            >
              <Plus />
              Add stage
            </button>
          </div>
          <div className="stage-default-list">
            {rows.length === 0 && (
              <div className="mono-sm muted">No stages — new commissions start empty.</div>
            )}
            {rows.map((row, index) => (
              <div
                key={row.id}
                className={`stage-default-row${dropIndex === index ? " reorder-target" : ""}`}
                onDragOver={(e) => {
                  if (!Array.from(e.dataTransfer.types).includes(STAGE_ROW_DRAG_TYPE)) return;
                  e.preventDefault();
                  e.dataTransfer.dropEffect = "move";
                  setDropIndex(index);
                }}
                onDragLeave={() => setDropIndex((current) => (current === index ? null : current))}
                onDrop={(e) => {
                  e.preventDefault();
                  setDropIndex(null);
                  if (!busy && dragIndex !== null) reorder(dragIndex, index);
                  setDragIndex(null);
                }}
              >
                <StageReorder
                  name={row.stage_name || `stage ${index + 1}`}
                  index={index}
                  count={rows.length}
                  busy={busy}
                  onMove={(to) => reorder(index, to)}
                  onDragStart={(e) => {
                    e.dataTransfer.setData(STAGE_ROW_DRAG_TYPE, String(index));
                    e.dataTransfer.effectAllowed = "move";
                    setDragIndex(index);
                  }}
                  onDragEnd={() => {
                    setDragIndex(null);
                    setDropIndex(null);
                  }}
                />
                <input
                  className="field"
                  aria-label={`Stage ${index + 1} name`}
                  value={row.stage_name}
                  placeholder="Stage name"
                  // commas would split the stored template back into stages
                  onChange={(e) => setRow(index, { stage_name: e.target.value.replace(/,/g, "") })}
                />
                <VisibilityChoice
                  label={`Visibility for ${row.stage_name || "stage " + (index + 1)}`}
                  value={stageRule(value, row).visibility}
                  onChange={(visibility) => setRow(index, {
                    ruleName: row.stage_name.trim(),
                    visibility,
                    note: stageRule(value, row).note ?? null,
                  })}
                />
                <button
                  className="btn sm danger"
                  disabled={busy}
                  onClick={() => setRows(rows.filter((_, i) => i !== index))}
                  title="Remove stage"
                  aria-label={`Remove ${row.stage_name || "stage " + (index + 1)}`}
                >
                  <X />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="settings-panel">
          <div className="settings-panel-title">Downloads</div>
          <div className="settings-list">
            <div className="settings-list-row">
              <div>
                <strong>Allow original downloads</strong>
                <div className="settings-help">
                  When off, visitors get compressed images. GIFs stay in their original format.
                </div>
              </div>
              <ToggleSwitch
                checked={value.allow_public_original_download}
                onChange={(next) => onChange({ ...value, allow_public_original_download: next })}
                label="Allow visitors to download original files"
              />
            </div>
          </div>
        </div>

        <div className="settings-panel">
          <div className="settings-panel-title">Public fields</div>
          <div className="settings-list">
            {FIELD_ROWS.map((row) => (
              <div className="settings-list-row" key={row.key}>
                <div>
                  <strong>{row.label}</strong>
                  {row.note && <span className="mono-sm muted"> · {row.note}</span>}
                </div>
                <ToggleSwitch
                  checked={value.fields[row.key]}
                  onChange={(next) => setField(row.key, next)}
                  label={`${row.label} public`}
                />
              </div>
            ))}
          </div>
        </div>
      </fieldset>
      {(dirty || saved || saveError) && (
        <div className="settings-save-bar">
          {stageError || saveError ? (
            <span className="error-text" role="alert">{stageError || saveError}</span>
          ) : (
            <span role="status">{saved ? "Visibility saved" : busy ? "Saving…" : "Unsaved changes"}</span>
          )}
          {dirty && (
            <div className="row gap-8">
              <button className="btn" disabled={busy} onClick={onDiscard}>Discard</button>
              <button className="btn primary" disabled={busy || !!stageError} onClick={onSave}>
                {busy ? "Saving…" : saveError ? "Retry save" : "Save visibility"}
              </button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function VisibilityChoice({
  label,
  showLabel = false,
  value,
  onChange,
}: {
  label: string;
  showLabel?: boolean;
  value: Visibility;
  onChange: (value: Visibility) => void;
}) {
  const name = useId();
  const choices = (
    <div className="visibility-choice" role="radiogroup" aria-label={label}>
      {(["public", "private"] as const).map((option) => {
        const Icon = option === "public" ? Eye : EyeOff;
        return (
          <label key={option}>
            <input
              type="radio"
              name={name}
              value={option}
              checked={value === option}
              onChange={() => onChange(option)}
            />
            <span>
              <Icon size={14} aria-hidden="true" />
              {option === "public" ? "Public" : "Private"}
            </span>
          </label>
        );
      })}
    </div>
  );
  return showLabel ? (
    <div className="settings-list-row">
      <strong>{label}</strong>
      {choices}
    </div>
  ) : choices;
}

function StoragePanel({
  storage,
  site,
  busy,
  onToggleDirectUpload,
}: {
  storage: StorageSettings;
  site: SiteSettings;
  busy: boolean;
  onToggleDirectUpload: (next: boolean) => Promise<void>;
}) {
  // Only S3-backed deployments can route bytes around the app server. Local
  // storage has no presigned-PUT analog and stays on the proxied path.
  const directUploadSupported = storage.backend === "s3";
  return (
    <section>
      <div className="settings-heading">
        <div>
          <h1>Storage</h1>
          <div className="mono-sm muted">
            Backend, bucket, and credentials come from environment configuration.
            Direct uploads can be toggled live.
          </div>
        </div>
      </div>
      <div className="settings-panel storage-summary">
        <div>
          <span className="label">Backend</span>
          <strong>{storage.backend}</strong>
        </div>
        <div>
          <span className="label">Configurable via</span>
          <strong>{storage.configurable_via}</strong>
        </div>
        {storage.local_root && (
          <div>
            <span className="label">Local root</span>
            <code>{storage.local_root}</code>
          </div>
        )}
        {storage.s3_bucket && (
          <div>
            <span className="label">Bucket</span>
            <code>{storage.s3_bucket}</code>
          </div>
        )}
        {storage.s3_endpoint && (
          <div>
            <span className="label">Endpoint</span>
            <code>{storage.s3_endpoint}</code>
          </div>
        )}
        {storage.cdn_base_url && (
          <div>
            <span className="label">CDN base URL</span>
            <code>{storage.cdn_base_url}</code>
          </div>
        )}
      </div>

      {directUploadSupported && (
        <div className="settings-panel" style={{ marginTop: 16 }}>
          <div className="row gap-12" style={{ alignItems: "flex-start" }}>
            <ToggleSwitch
              checked={site.allow_direct_upload}
              disabled={busy}
              onChange={(next) => void onToggleDirectUpload(next)}
              label="Direct uploads"
            />
            <div className="mono-sm muted" style={{ flex: 1 }}>
              When enabled, browsers PUT file bytes straight to the configured
              S3 bucket instead of routing them through this app. Requires
              bucket CORS to allow <code>PUT</code> from the app origin and to
              expose the <code>ETag</code> header. See
              {" "}
              <code>docs/direct-upload-cors.md</code> for provider-specific
              examples.
            </div>
          </div>
        </div>
      )}
      {!directUploadSupported && (
        <div className="mono-sm muted" style={{ marginTop: 16 }}>
          Direct uploads are available only with the S3 storage backend.
        </div>
      )}
    </section>
  );
}

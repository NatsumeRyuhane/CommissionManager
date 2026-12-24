import { DEFAULT_FILTER_ORDER, type FilterGroup } from "../api/types";
import { Chip } from "./Chip";

// Mirrors the backend multi-select filter for records without a value.
export const NONE_SENTINEL = "__none__";
const KINDS = {
  rating: "rating",
  status: "status",
  sources: "source",
  categories: "cat",
  characters: "char",
  tags: "tag",
  artists: "artist",
} as const;

interface Choices {
  options: string[];
  selected: string[];
  toggle: (value: string) => void;
}

function FilterChips({ name, choices }: { name: FilterGroup; choices: Choices }) {
  const { options, selected, toggle } = choices;
  const required = name === "rating" || name === "status";
  const heading = name.charAt(0).toUpperCase() + name.slice(1);
  const values = required ? options : [NONE_SENTINEL, ...options];
  return (
    <div role="group" aria-label={heading}>
      <div className="label">{heading}</div>
      <div className="row wrap gap-4" style={{ marginBottom: 12 }}>
        {values.map((value) => {
          const active = selected.includes(value);
          const none = value === NONE_SENTINEL;
          const label = required ? value.charAt(0).toUpperCase() + value.slice(1) : value;
          return (
            <button
              key={value}
              type="button"
              className="chip-button"
              aria-pressed={active}
              onClick={() => toggle(value)}
              title={none ? `Show commissions with no ${name}` : undefined}
            >
              <Chip kind={KINDS[name]} ghost={!active}>
                {active ? "✓ " : ""}
                {none ? "(none)" : label}
              </Chip>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function GalleryFilterMenu({
  groups, order = DEFAULT_FILTER_ORDER, search, onSearch, onReset, total,
}: {
  groups: Record<FilterGroup, Choices | null>;
  order?: readonly FilterGroup[];
  search: string;
  onSearch: (value: string) => void;
  onReset: () => void;
  total: number;
}) {
  return (
    <div className="popover">
      <div className="popover-body">
        <input
          className="field"
          style={{ marginBottom: 12 }}
          placeholder="Search title, description…"
          aria-label="Search title and description"
          value={search}
          onChange={(e) => onSearch(e.target.value)}
          autoFocus
        />
        {order.map((name) => {
          const choices = groups[name];
          return choices && <FilterChips key={name} name={name} choices={choices} />;
        })}
        <div className="row" style={{ justifyContent: "space-between" }}>
          <button className="btn sm ghost" onClick={onReset}>Reset all</button>
          <span className="mono-sm">{total} results</span>
        </div>
      </div>
    </div>
  );
}

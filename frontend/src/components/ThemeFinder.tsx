import { type KeyboardEvent, useEffect, useId, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  type BuildResult,
  type MatchResult,
  type Suggestion,
  type Tag,
  ApiError,
  getJson,
  sendJson,
} from "../api";
import DeckVariants from "./DeckVariants";

const COLORS = ["W", "U", "B", "R", "G"] as const;
const MAX_TAGS = 5;
const MIN_QUERY = 2;

function sameTag(a: Tag, b: Tag) {
  return a.kind === b.kind && a.value === b.value;
}

function useTagLabel() {
  const { t } = useTranslation();
  return (tag: Tag & { label?: string }) =>
    tag.kind === "theme"
      ? t(`themes.names.${tag.value}`, { defaultValue: tag.label ?? tag.value })
      : (tag.label ?? tag.value);
}

interface TagInputProps {
  tags: Suggestion[];
  onAdd: (tag: Suggestion) => void;
}

function TagInput({ tags, onAdd }: TagInputProps) {
  const { t } = useTranslation();
  const label = useTagLabel();
  const listId = useId();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<{
    query: string;
    items: Suggestion[];
  }>({
    query: "",
    items: [],
  });
  const [active, setActive] = useState(0);

  const term = query.trim();
  useEffect(() => {
    if (term.length < MIN_QUERY) return;
    const timer = window.setTimeout(() => {
      getJson<Suggestion[]>(
        `/api/themes/suggest?q=${encodeURIComponent(term)}&limit=8`,
      )
        .then((items) => setResults({ query: term, items }))
        .catch(() => setResults({ query: term, items: [] }));
    }, 200);
    return () => window.clearTimeout(timer);
  }, [term]);

  const open = term.length >= MIN_QUERY && results.query === term;
  const options = open
    ? results.items.filter((s) => !tags.some((tag) => sameTag(tag, s)))
    : [];
  const full = tags.length >= MAX_TAGS;

  function choose(suggestion: Suggestion) {
    onAdd(suggestion);
    setQuery("");
    setActive(0);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (options.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((active + 1) % options.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((active - 1 + options.length) % options.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(options[Math.min(active, options.length - 1)]);
    } else if (event.key === "Escape") {
      setQuery("");
    }
  }

  return (
    <div className="tag-input">
      <input
        type="search"
        role="combobox"
        aria-label={t("themes.inputLabel")}
        aria-expanded={options.length > 0}
        aria-controls={listId}
        aria-activedescendant={
          options.length > 0 ? `${listId}-${active}` : undefined
        }
        placeholder={
          full
            ? t("themes.maxTags", { count: MAX_TAGS })
            : t("themes.placeholder")
        }
        disabled={full}
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(0);
        }}
        onKeyDown={onKeyDown}
      />
      {options.length > 0 && (
        <ul className="suggestions" role="listbox" id={listId}>
          {options.map((s, i) => (
            <li
              key={`${s.kind}:${s.value}`}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(event) => {
                event.preventDefault();
                choose(s);
              }}
            >
              <span>{label(s)}</span>{" "}
              <span className="hint">
                {t(`themes.kinds.${s.kind}`)}
                {s.card_count !== null &&
                  ` · ${t("themes.cardCount", { count: s.card_count })}`}
              </span>
            </li>
          ))}
        </ul>
      )}
      {open && results.items.length === 0 && (
        <p className="hint">{t("themes.noSuggestions")}</p>
      )}
    </div>
  );
}

interface Props {
  format: string | null;
}

export default function ThemeFinder({ format }: Props) {
  const { t } = useTranslation();
  const label = useTagLabel();
  const [tags, setTags] = useState<Suggestion[]>([]);
  const [colors, setColors] = useState<string[]>([]);
  const [result, setResult] = useState<{
    key: string;
    data: MatchResult | null;
  } | null>(null);

  const request = {
    tags: tags.map(({ kind, value }) => ({ kind, value })),
    format,
    colors: colors.length > 0 ? colors : null,
    limit: 60,
  };
  const key = JSON.stringify(request);

  useEffect(() => {
    if (tags.length === 0) return;
    let current = true;
    sendJson<MatchResult>("/api/themes/match", "POST", JSON.parse(key))
      .then((data) => current && setResult({ key, data }))
      .catch(() => current && setResult({ key, data: null }));
    return () => {
      current = false;
    };
  }, [key, tags.length]);

  const shown = tags.length > 0 && result?.key === key ? result : null;
  const [build, setBuild] = useState<{
    key: string;
    data: BuildResult | null;
    error?: string;
  }>();
  const [building, setBuilding] = useState(false);
  const builtShown = build?.key === key ? build : null;
  const tagLabel = tags.map((tag) => label(tag)).join(", ");

  async function buildDecks() {
    setBuilding(true);
    try {
      const data = await sendJson<BuildResult>("/api/builder/decks", "POST", {
        tags: request.tags,
        format,
        colors: request.colors,
      });
      setBuild({ key, data });
    } catch (error) {
      const code =
        error instanceof ApiError &&
        error.detail &&
        typeof error.detail === "object"
          ? String((error.detail as { code?: string }).code ?? "generic")
          : "generic";
      setBuild({ key, data: null, error: code });
    } finally {
      setBuilding(false);
    }
  }

  function toggleColor(color: string) {
    setColors(
      colors.includes(color)
        ? colors.filter((c) => c !== color)
        : [...colors, color],
    );
  }

  return (
    <section className="theme-finder" aria-labelledby="themes-heading">
      <h2 id="themes-heading">{t("themes.heading")}</h2>
      <p className="hint">{t("themes.intro")}</p>
      <TagInput tags={tags} onAdd={(tag) => setTags([...tags, tag])} />
      {tags.length > 0 && (
        <ul className="chips" aria-label={t("themes.selected")}>
          {tags.map((tag) => (
            <li key={`${tag.kind}:${tag.value}`}>
              {label(tag)}
              <button
                type="button"
                aria-label={t("themes.remove", { tag: label(tag) })}
                onClick={() =>
                  setTags(tags.filter((other) => !sameTag(other, tag)))
                }
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <fieldset className="colors">
        <legend>{t("themes.colors")}</legend>
        {COLORS.map((color) => (
          <label key={color} className={`color color-${color}`}>
            <input
              type="checkbox"
              checked={colors.includes(color)}
              onChange={() => toggleColor(color)}
            />
            {t(`themes.colorNames.${color}`)}
          </label>
        ))}
        <span className="hint">{t("themes.colorsHint")}</span>
      </fieldset>
      {!format && tags.length > 0 && (
        <p className="hint">{t("themes.noFormat")}</p>
      )}
      {tags.length > 0 && (
        <p>
          <button
            type="button"
            className="button"
            disabled={!format || building}
            onClick={() => void buildDecks()}
          >
            {building ? t("builder.building") : t("builder.build")}
          </button>
        </p>
      )}
      {builtShown?.error && (
        <p role="alert">
          {t(`builder.errors.${builtShown.error}`, {
            defaultValue: t("decks.errors.generic"),
          })}
        </p>
      )}
      {builtShown?.data && format && (
        <DeckVariants
          result={builtShown.data}
          tagLabel={tagLabel}
          format={format}
        />
      )}
      {shown?.data === null && <p role="alert">{t("decks.errors.generic")}</p>}
      {shown?.data && (
        <>
          <p>
            {t("themes.resultCount", {
              count: shown.data.total,
              shown: shown.data.cards.length,
            })}
          </p>
          <table className="matches">
            <thead>
              <tr>
                <th>{t("themes.card")}</th>
                <th>{t("themes.cost")}</th>
                <th>{t("themes.type")}</th>
                <th>{t("themes.fit")}</th>
              </tr>
            </thead>
            <tbody>
              {shown.data.cards.map((card) => (
                <tr key={card.name}>
                  <td>{card.name}</td>
                  <td>{card.mana_cost}</td>
                  <td>{card.type_line}</td>
                  <td>
                    {card.matches.map((m) => (
                      <span key={`${m.kind}:${m.value}`} className="fit">
                        {label(tags.find((tag) => sameTag(tag, m)) ?? m)}:{" "}
                        {m.roles
                          .map((role) => t(`themes.roles.${role}`))
                          .join(", ")}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
